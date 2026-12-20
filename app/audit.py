"""Recheck on-disk primary files, thumbs and actual format counts, without upstream access."""

from .agent import catalog, read, receipts, META
from .sync import SRC, DATA, sha, kind, probe, Exclusions
import json, collections


def audit():
    catalog.reload()
    records = [read(p) for p in receipts.glob("*.json")]
    src = read(META / "metadata.json")["assets"]
    policy = Exclusions(src)
    groups = collections.defaultdict(lambda: dict(count=0, bytes=0))
    files = set()
    failures = []
    for r in records:
        key = r["sha256"]
        if key in files:
            continue
        try:
            f = SRC / key
            if f.stat().st_size != r["bytes"] or sha(f.read_bytes()) != key:
                raise ValueError("wrong digest")
            info = probe(f)
            if (
                info["frames"] != r["frames"]
                or info["format"] != r["format"]
                or info["ms"] != r["ms"]
            ):
                raise ValueError("decode")
            probe(DATA / "thumb" / (key + ".webp"))
            if r.get("ui") and not info["alpha"]:
                raise ValueError("missing alpha")
            files.add(key)
            for name in (kind(r), "all"):
                groups[name]["count"] += 1
                groups[name]["bytes"] += r["bytes"]
        except Exception as e:
            failures.append([r["stableID"], str(e)])
    web = read(META / "topics.json", {})
    slugs = {x["slug"] for x in src}
    absent = {k: sorted(set(v) - slugs) for k, v in web.get("observed", {}).items()}
    print(
        json.dumps(
            dict(
                commit=next(
                    (x["revision"] for x in records if len(x["revision"]) == 40), None
                ),
                verified=groups,
                unverifiedRights=sum(x.get("rightsUnknown", True) for x in records),
                duplicates=len(records) - len({x["sha256"] for x in records}),
                notices=len(list((META / "LICENSES").rglob("*.txt"))),
                skipped=dict(
                    excludedSource=sum(policy.blocks(x) for x in src),
                    video=sum(x["type"] == "video" for x in src),
                    preview=sum(x["fileRole"] != "original" for x in src),
                ),
                staticGIF=sum(
                    r["format"] == "gif" and r["frames"] == 1 for r in records
                ),
                failures=failures,
                downloadErrors=read(META / "failures.json", {}),
                pending=len(read(META / "pending.json", [])),
                facets=catalog.filters()["facets"],
                pageOnly=absent,
                pageCounts={k: len(v) for k, v in web.get("observed", {}).items()},
                noTopic=sum(
                    not x["topic"] for x in catalog.rows.values() if not x["ui"]
                ),
            ),
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    audit()
