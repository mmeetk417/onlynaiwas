"""OnlyNaiwas archive synchronizer. Git smart transport fetches only selected blobs."""

import io, sys, json, time, os, hashlib, random, tempfile, subprocess, re, collections, itertools, shutil, argparse
from pathlib import Path
from urllib.parse import urlsplit
import httpx
from PIL import Image, ImageOps
from .quota import quota, lock, Full, ROOT, DATA, TMP, SRC

META = ROOT / "meta"
META.mkdir(exist_ok=True)
REPO = "https://github.com/fisher-byte/NaiwaHub.git"
SITE = "https://naiwahub.com"
receipts = DATA / "receipts"


def retired_character(row):
    series = row.get("series") or {}
    key = row.get("stableID", "")
    return (
        key.startswith("ui-poo-")
        or key == "dot-naiwa-0132"
        or series.get("id") == "nai-shi"
        or series.get("label", {}).get("zh") in ("奶屎", "奶史")
    )


def blocked_source(row):
    urls = [
        *(row.get("sourceURLs") or []),
        (row.get("rights") or {}).get("attributionURL"),
        (row.get("archivePublication") or {}).get("url"),
    ]
    for value in urls:
        if not isinstance(value, str) or not value.strip():
            continue
        value = value.strip()
        try:
            host = (
                (
                    urlsplit(
                        value
                        if "://" in value or value.startswith("//")
                        else "//" + value
                    ).hostname
                    or ""
                )
                .lower()
                .rstrip(".")
            )
        except ValueError:
            continue
        if host == "qiubiaoqing.com" or host.endswith(".qiubiaoqing.com"):
            return True
    return False


class Exclusions:
    """Remember the exact source and content across archive revisions."""

    def __init__(self, rows=(), path=None):
        self.path = path or META / "excluded-qiubiaoqing.json"
        saved = read(self.path, {})
        self.ids = set(saved.get("ids", []))
        self.digests = set(saved.get("digests", []))
        for row in rows:
            if blocked_source(row):
                self.ids.add(row["stableID"])
                self.digests.add(row["sha256"])

    def blocks(self, row):
        return (
            retired_character(row)
            or row.get("stableID") in self.ids
            or row.get("sha256") in self.digests
            or blocked_source(row)
        )

    def persist(self):
        write(self.path, {"ids": sorted(self.ids), "digests": sorted(self.digests)})


def write(path, data):
    tmp = path.with_suffix(".new")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf8")
    tmp.replace(path)


def read(path, default=None):
    return json.loads(path.read_text("utf8")) if path.exists() else default


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def safe(file):
    return (
        file
        and re.fullmatch(r"[\w./+ -]+", file)
        and ".." not in file
        and not file.startswith("/")
    )


def probe(file, thumb=None):
    with Image.open(file, formats=["PNG", "JPEG", "GIF", "WEBP"]) as im:
        w, h = im.size
        if w * h > 20_000_000 or max(w, h) > 11000:
            raise ValueError("dimensions")
        fmt = im.format.lower()
        frames = getattr(im, "n_frames", 1)
        if frames > 900 or w * h * frames > 165000000:
            raise ValueError("frame_limit")
        if thumb:
            pic = ImageOps.exif_transpose(im).convert("RGBA")
            pic.thumbnail((384, 400), Image.Resampling.LANCZOS)
            pic.save(thumb, "WEBP", quality=83, method=3)
        ms = 0
        for i in range(frames):
            im.seek(i)
            im.load()
            if frames > 1:
                ms += im.info.get("duration", 0) or 100
        return dict(
            width=w,
            height=h,
            format=fmt,
            frames=frames,
            ms=ms,
            alpha="A" in im.mode or "transparency" in im.info,
        )


class AssetImporter:
    def __init__(self, source=SRC, budget=quota):
        self.source = source
        self.budget = budget

    def accept(self, x, raw, rev):
        if not re.fullmatch(r"[\w-]{1,120}", x["stableID"]):
            raise ValueError("bad_id")
        if len(raw) > 32_000_000:
            raise ValueError("oversize")
        if raw[:100].strip().lower().startswith(b"<"):
            raise ValueError("html")
        key = sha(raw)
        if Exclusions().blocks({**x, "sha256": key}):
            raise ValueError("excluded_source")
        if x.get("sha256", key) != key or x.get("bytes", len(raw)) != len(raw):
            raise ValueError("checksum")
        pic = self.source / key
        tmp = DATA / "thumb" / (key + ".tmp")
        try:
            inf = probe(io.BytesIO(raw), tmp)
            if x.get("type") == "gif" and inf["frames"] == 1:
                raise ValueError("single_frame")
            if (
                not pic.exists()
                or pic.stat().st_size != len(raw)
                or sha(pic.read_bytes()) != key
            ):
                partial = self.source / (key + ".part")
                self.budget.stream(partial, [raw], len(raw))
                partial.replace(pic)
            tmp.replace(DATA / "thumb" / (key + ".webp"))
            old = read(receipts / (x["stableID"] + ".json"), {})
            row = {
                **x,
                **inf,
                "sha256": key,
                "bytes": len(raw),
                "revision": rev,
                "imported": int(time.time()),
                "usage": "private-review"
                if x.get("rightsUnknown", True)
                else "check-notice",
                "disabled": old.get("disabled", False),
            }
            write(receipts / (x["stableID"] + ".json"), row)
        finally:
            tmp.unlink(missing_ok=True)

    def ingest(self, x, b):
        with self.budget.reserve(len(b) + 2000000, len(b)):
            self.accept(x, b, "public-site" if x.get("ui") else "local")


importer = AssetImporter()
accept = importer.accept
ingest = importer.ingest


class Fetcher:
    def __init__(self):
        self.http = httpx.Client(
            timeout=90,
            headers={"User-Agent": "OnlyNaiwas/1.0 public-archive"},
            follow_redirects=False,
        )
        self.last = {}

    def load(self, url, cap, body=None):
        host = httpx.URL(url).host
        if host not in (
            "github.com",
            "raw.githubusercontent.com",
            "naiwahub.com",
        ) or not url.startswith("https://"):
            raise ValueError("host")
        for i in range(4):
            time.sleep(max(0, 1.1 + self.last.get(host, 0) - time.monotonic()))
            self.last[host] = time.monotonic()
            try:
                headers = (
                    {
                        "Content-Type": "application/x-git-upload-pack-request",
                        "Accept": "application/x-git-upload-pack-result",
                    }
                    if body
                    else {}
                )
                with self.http.stream(
                    "POST" if body else "GET", url, content=body, headers=headers
                ) as r:
                    if r.status_code in [401, 403] or r.is_redirect:
                        raise PermissionError("blocked")
                    if r.status_code == 429 or r.status_code >= 500:
                        from email.utils import parsedate_to_datetime

                        delay = r.headers.get("retry-after", "0")
                        delay = (
                            int(delay)
                            if delay.isdigit()
                            else parsedate_to_datetime(delay).timestamp() - time.time()
                        )
                        if delay > 600:
                            raise PermissionError("paused by host")
                        time.sleep(max(delay, 2 ** (i + 1)))
                        continue
                    r.raise_for_status()
                    buf = bytearray()
                    for block in r.iter_bytes(65536):
                        if len(buf) + len(block) > cap:
                            raise Full("response limit")
                        buf.extend(block)
                    return bytes(buf)
            except httpx.TransportError:
                time.sleep(2 ** (i + 1))
        raise OSError("retry exhausted")


def packet(s):
    raw = s.encode()
    return f"{len(raw) + 4:04x}".encode() + raw


class Archive(Fetcher):
    def __init__(self, refresh=False):
        super().__init__()
        index = META / "index"
        if not index.exists():
            subprocess.run(
                [
                    "git",
                    "-c",
                    "http.followRedirects=false",
                    "clone",
                    "-q",
                    "--no-checkout",
                    "--depth=1",
                    "--filter=blob:none",
                    "--single-branch",
                    REPO,
                    str(index),
                ],
                check=True,
            )

        def git(*args):
            return subprocess.check_output(
                ["git", "-C", str(index), *args], text=True
            ).strip()

        if refresh:
            git(
                "-c",
                "http.followRedirects=false",
                "fetch",
                "--no-tags",
                "--depth=1",
                "--filter=blob:none",
                "origin",
                "main",
            )
            git("update-ref", "HEAD", git("rev-parse", "FETCH_HEAD"))
        self.ref = git("rev-parse", "HEAD")
        self.ids = {
            r.split("\t", 1)[1]: r.split()[2]
            for r in git("ls-tree", "-r", self.ref).splitlines()
        }
        for file in [
            "RIGHTS.md",
            "EXPORT-RECEIPT.json",
            "SHA256SUMS",
            "metadata.json",
            "sources.json",
        ]:
            out = META / file
            if not out.exists() or sha1blob(out.read_bytes()) != self.ids[file]:
                raw = self.load(
                    "https://raw.githubusercontent.com/fisher-byte/NaiwaHub/"
                    + self.ref
                    + "/"
                    + file,
                    64_000_000,
                )
                if sha1blob(raw) != self.ids[file]:
                    raise ValueError(file)
                out.write_bytes(raw)
        self.checks = {
            line[66:]: line[:64]
            for line in (META / "SHA256SUMS").read_text().splitlines()
        }
        self.assets = read(META / "metadata.json")["assets"]
        policy = Exclusions(self.assets)
        policy.persist()
        self.items = [
            x
            for x in self.assets
            if x["fileRole"] == "original"
            and x["type"] in ["image", "gif"]
            and x["file"].startswith("originals/")
            and safe(x["file"])
            and not policy.blocks(x)
        ]
        if any(self.checks[x["file"]] != x["sha256"] for x in self.items):
            raise ValueError("manifest mismatch")

    def batch(self, paths, cap):
        ids = list(dict.fromkeys(self.ids[p] for p in paths))
        query = (
            b"".join(
                packet(
                    "want " + oid + (" ofs-delta no-progress" if i == 0 else "") + "\n"
                )
                for i, oid in enumerate(ids)
            )
            + b"0000"
            + packet("done\n")
        )
        raw = self.load(REPO + "/git-upload-pack", cap, query)
        if not raw.startswith(b"0008NAK\nPACK"):
            raise ValueError("pack response " + repr(raw[:75]))
        with tempfile.TemporaryDirectory(dir=TMP) as tmp:

            def run(*args, **kw):
                return subprocess.check_output(["git", *args], cwd=tmp, **kw)

            run("init", "--bare", "-q")
            run(
                "index-pack",
                "--stdin",
                "--threads=1",
                "--max-input-size=" + str(cap),
                input=raw[8:],
            )
            for file in paths:
                b = run("cat-file", "blob", self.ids[file])
                if sha(b) != self.checks[file]:
                    raise ValueError("checksum " + file)
                yield file, b

    def notices(self):
        paths = [
            p
            for p, k in self.checks.items()
            if p.startswith("LICENSES/")
            and safe(p)
            and (not (META / p).exists() or sha((META / p).read_bytes()) != k)
        ]
        for i in range(0, len(paths), 100):
            for p, b in self.batch(paths[i : i + 100], 32000000):
                dest = META / p
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(b)
        print("notices", len(paths), flush=True)

    def sync(self, mode):
        self.notices()
        log = META / "failures.json"
        allowed = {x["stableID"] for x in self.items}
        failed = {k: v for k, v in read(log, {}).items() if k in allowed}
        write(log, failed)
        pending = {}
        for x in self.items:
            key = x["stableID"]
            if mode == "retry" and key not in failed:
                continue
            old = read(receipts / (key + ".json"), {})
            if old.get("revision") == "local-replacement":
                continue
            f = SRC / x["sha256"]
            if (
                old.get("sha256") == x["sha256"]
                and f.exists()
                and f.stat().st_size == x["bytes"]
                and sha(f.read_bytes()) == x["sha256"]
                and (DATA / "thumb" / (x["sha256"] + ".webp")).exists()
            ):
                if old["revision"] != self.ref:
                    write(
                        receipts / (key + ".json"),
                        {**old, **x, "revision": self.ref, "format": old["format"]},
                    )
                failed.pop(key, None)
                continue
            pending[x["file"]] = x
        grouped = collections.defaultdict(list)
        for p, x in pending.items():
            grouped[(x["series"]["id"], x["mood"]["id"])].append(p)
        order = [
            p for row in itertools.zip_longest(*grouped.values()) for p in row if p
        ]
        order.sort(key=lambda p: pending[p]["type"] != "gif")
        if mode == "trial":
            examples = {}
            for p in order:
                examples.setdefault((pending[p]["format"], pending[p]["type"]), p)
            order = list(examples.values())
        todo = META / "pending.json"
        print("pending", len(order), flush=True)
        write(todo, order)
        while order and not (META / "pause").exists():
            paths = []
            total = 0
            for p in order[:90]:
                n = pending[p]["bytes"]
                if total + n > 24_000_000 and paths:
                    break
                total += n
                paths.append(p)
            with quota.reserve(3 * total + 32_000_000, 2 * total + 500000):
                try:
                    for file, b in self.batch(paths, total + 500000):
                        x = pending[file]
                        try:
                            accept(x, b, self.ref)
                            failed.pop(x["stableID"], None)
                        except (ValueError, OSError) as e:
                            failed[x["stableID"]] = str(e)[:95]
                except (httpx.HTTPError, OSError, ValueError) as e:
                    write(log, failed)
                    raise
            order = order[len(paths) :]
            write(log, failed)
            write(todo, order)
            print("remaining", len(order), "failed", len(failed), flush=True)


def sha1blob(b):
    return hashlib.sha1(f"blob {len(b)}\0".encode() + b).hexdigest()


def stats():
    rows = [read(p) for p in receipts.glob("*.json")]
    uniq = {r["sha256"]: r for r in rows}
    print(
        "total",
        len(rows),
        "duplicate",
        len(rows) - len(uniq),
        "unknown",
        sum(r.get("rightsUnknown", True) for r in rows),
    )
    for name, ls in itertools.groupby(sorted(uniq.values(), key=kind), key=kind):
        a = list(ls)
        print(name, len(a), sum(x["bytes"] for x in a))
    print(
        collections.Counter(r["series"]["label"]["zh"] for r in rows if not r.get("ui"))
    )
    print(
        collections.Counter(
            r.get("mood", {}).get("zh") for r in rows if not r.get("ui")
        )
    )
    print(
        "failed",
        read(META / "failures.json", {}),
        "pending",
        len(read(META / "pending.json", [])),
    )


def kind(x):
    return (
        "ui"
        if x.get("ui")
        else "image"
        if x["frames"] == 1
        else "gif"
        if x["format"] == "gif"
        else "animated-other"
    )


if __name__ == "__main__":
    mode = sys.argv[1]
    flag = META / "pause"
    if mode == "stats":
        stats()
    elif mode == "pause":
        flag.touch()
    elif mode in ("off", "on"):
        key = sys.argv[2]
        assert re.fullmatch(r"[\w-]+", key)
        p = receipts / (key + ".json")
        write(p, {**read(p), "disabled": mode == "off"})
    elif mode == "pipe":
        while line := sys.stdin.buffer.readline(2000000):
            x = json.loads(line)
            if x.get("topics") is not None:
                write(META / "topics.json", x)
                continue
            assert 0 < x["bytes"] <= 32000000
            ingest(x, sys.stdin.buffer.read(x["bytes"]))
            print(x["stableID"], flush=True)
    elif mode == "replace":
        key = sys.argv[2]
        if not re.fullmatch(r"[\w-]{1,120}", key):
            raise ValueError("invalid stableID")
        old = read(receipts / (key + ".json"))
        p = Path(sys.argv[3])
        if not old or p.is_symlink() or not p.is_file() or p.stat().st_size > 32000000:
            raise ValueError("missing asset or invalid replacement")
        with quota.reserve(36000000, p.stat().st_size):
            replacement = dict(
                stableID=key,
                title=old["title"],
                series=old["series"],
                file=p.name,
                rightsUnknown=True,
                previous=old["sha256"],
                ui=old.get("ui", False),
                tags={"zh": sys.argv[4:]},
            )
            accept(replacement, p.read_bytes(), "local-replacement")
    elif mode == "import":
        for p in Path(sys.argv[2]).iterdir():
            if (
                p.suffix.lower() in (".png", ".gif", ".jpg", ".jpeg", ".webp")
                and p.stat().st_size <= 32000000
                and not p.is_symlink()
            ):
                b = p.read_bytes()
                ingest(
                    dict(
                        stableID="local-" + sha(b)[:32],
                        title={"zh": p.stem},
                        series={"label": {"zh": "本地"}},
                        tags={"zh": sys.argv[3:]},
                        rightsUnknown=True,
                        file=p.name,
                    ),
                    b,
                )
    elif mode in ("estimate", "trial", "run", "retry", "update", "resume", "notices"):
        with lock(META / "sync.lock", False):
            with quota.reserve(180000000):
                ar = Archive(mode == "update")
                print(
                    ar.ref,
                    len(ar.items),
                    sum(x["bytes"] for x in ar.items),
                    "skipped",
                    len(ar.assets) - len(ar.items),
                    flush=True,
                )
                if mode == "notices":
                    ar.notices()
            if mode not in ["estimate", "notices"]:
                flag.unlink(missing_ok=True)
                ar.sync(mode)
                stats()
