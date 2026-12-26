"""Retire excluded public sources without breaking established private work documents."""

from collections import Counter
from copy import deepcopy
from pathlib import Path
import argparse, json, os, re
from sqlalchemy import select
from .db import engine, Session, Row, add, hid
from .sync import Exclusions, lock, quota, read, receipts, sha, META, DATA, SRC, kind


class Retirement:
    def __init__(self, source=SRC):
        self.source = source

    def file_for_work(self, db, owner, source):
        digest = source["sha256"]
        key = "file-" + hid(owner + digest)
        target = DATA / "private" / key
        existing = db.get(Row, key)
        if existing is not None and (
            existing.kind != "file"
            or existing.owner != owner
            or existing.data["sha"] != digest
        ):
            raise ValueError("Private file collision")
        if target.exists():
            if target.is_symlink() or sha(target.read_bytes()) != digest:
                raise ValueError("Unexpected private file content")
        else:
            os.link(self.source / digest, target)
        if existing is None:
            info = {
                k: source[k]
                for k in ("width", "height", "format", "ms", "frames", "bytes", "alpha")
            }
            add(db, "file", owner, dict(**info, sha=digest, origin="saved-layer"), key)
            db.flush()
        return key

    def migrate(self, db, removed, execute):
        works = 0
        linked = set()
        for row in db.scalars(select(Row).where(Row.kind == "work").with_for_update()):
            doc = deepcopy(row.data["doc"])
            old_refs = set(row.data["refs"])
            ids = old_refs & removed.keys()
            if not ids:
                continue
            works += 1
            linked.update(ids)
            if not execute:
                continue
            replace = {key: self.file_for_work(db, row.owner, removed[key]) for key in ids}
            for frame in doc["frames"]:
                if frame["id"] in replace:
                    frame["id"] = replace[frame["id"]]
            for layer in doc["layers"]:
                if layer.get("src") in replace:
                    layer["src"] = replace[layer["src"]]
            # Preserve title, ownership, output file, edit history and timestamps.
            row.data = {
                **row.data,
                "doc": doc,
                "refs": sorted(replace.get(x, x) for x in old_refs),
            }
        return works, len(linked)

    def run(self, execute=False):
        with lock(META / "sync.lock", False):
            rows = {}
            for p in receipts.glob("*.json"):
                x = read(p)
                if (
                    p.is_symlink()
                    or p.stem != x["stableID"]
                    or not re.fullmatch(r"[\w-]{1,120}", p.stem)
                    or not re.fullmatch("[0-9a-f]{64}", x["sha256"])
                ):
                    raise ValueError("Unsafe receipt")
                rows[p.stem] = x
            policy = Exclusions(rows.values())
            removed = {k: r for k, r in rows.items() if policy.blocks(r)}
            retained = {r["sha256"] for k, r in rows.items() if k not in removed}
            digests = {r["sha256"] for r in removed.values()} - retained
            for digest in digests:
                p = self.source / digest
                if p.is_symlink() or (p.exists() and sha(p.read_bytes()) != digest):
                    raise ValueError("Unexpected public file content")
            with quota.reserve(32000000), Session(engine) as db:
                works, linked = self.migrate(db, removed, execute)
                report = dict(
                    execute=execute,
                    excluded=len(removed),
                    types=Counter(kind(x) for x in removed.values()),
                    bytes=sum(x["bytes"] for x in removed.values()),
                    works=works,
                    uniqueWorkLayers=linked,
                    retained=len(retained),
                )
                print(json.dumps(report), flush=True)
                if not execute:
                    return
                policy.persist()
                db.commit()
                for digest in digests:
                    for path in (self.source / digest, DATA / "thumb" / (digest + ".webp")):
                        path.unlink(missing_ok=True)
                for key in removed:
                    (receipts / (key + ".json")).unlink()


retirement = Retirement()
file_for_work = retirement.file_for_work
migrate = retirement.migrate
run = retirement.run


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    run(parser.parse_args().apply)
