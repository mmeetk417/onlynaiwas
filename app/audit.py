"""Recheck on-disk primary files, thumbs and actual format counts, without upstream access."""

from .agent import catalog, read, META
from .sync import DATA, sha, kind, probe, Exclusions
import json, collections


class ArchiveAudit:
    def __init__(self, library=catalog, meta=META, data=DATA):
        self.catalog = library
        self.meta = meta
        self.receipts = data / "receipts"
        self.source = data / "originals"
        self.thumbs = data / "thumb"

    def report(self):
        self.catalog.reload()
        records = [read(p) for p in self.receipts.glob("*.json")]
        src = read(self.meta / "metadata.json")["assets"]
        policy = Exclusions(src)
        groups = collections.defaultdict(lambda: dict(count=0, bytes=0))
        files = set()
        failures = []
        for r in records:
            key = r["sha256"]
            if key in files:
                continue
            try:
                f = self.source / key
                if f.stat().st_size != r["bytes"] or sha(f.read_bytes()) != key:
                    raise ValueError("wrong digest")
                info = probe(f)
                if (
                    info["frames"] != r["frames"]
                    or info["format"] != r["format"]
                    or info["ms"] != r["ms"]
                ):
                    raise ValueError("decode")
                probe(self.thumbs / (key + ".webp"))
                if r.get("ui") and not info["alpha"]:
                    raise ValueError("missing alpha")
                files.add(key)
                for name in (kind(r), "all"):
                    groups[name]["count"] += 1
                    groups[name]["bytes"] += r["bytes"]
            except Exception as e:
                failures.append([r["stableID"], str(e)])
        web = read(self.meta / "topics.json", {})
        slugs = {x["slug"] for x in src}
        absent = {k: sorted(set(v) - slugs) for k, v in web.get("observed", {}).items()}
        return dict(
            commit=next(
                (x["revision"] for x in records if len(x["revision"]) == 40), None
            ),
            verified=groups,
            unverifiedRights=sum(x.get("rightsUnknown", True) for x in records),
            duplicates=len(records) - len({x["sha256"] for x in records}),
            notices=len(list((self.meta / "LICENSES").rglob("*.txt"))),
            skipped=dict(
                excludedSource=sum(policy.blocks(x) for x in src),
                video=sum(x["type"] == "video" for x in src),
                preview=sum(x["fileRole"] != "original" for x in src),
            ),
            staticGIF=sum(
                r["format"] == "gif" and r["frames"] == 1 for r in records
            ),
            failures=failures,
            downloadErrors=read(self.meta / "failures.json", {}),
            pending=len(read(self.meta / "pending.json", [])),
            facets=self.catalog.filters()["facets"],
            pageOnly=absent,
            pageCounts={k: len(v) for k, v in web.get("observed", {}).items()},
            noTopic=sum(
                not x["topic"] for x in self.catalog.rows.values() if not x["ui"]
            ),
        )


def audit():
    print(json.dumps(ArchiveAudit().report(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    audit()
