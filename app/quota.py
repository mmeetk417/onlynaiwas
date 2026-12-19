"""Private service disk guards. Durable allocations are counted on every reservation."""

import os, shutil, time, uuid, json, contextlib, subprocess
from pathlib import Path

ROOT = Path(os.environ.get("NAI_ROOT", Path(__file__).resolve().parents[1])).resolve()
DATA = ROOT / "data"
SRC = DATA / "originals"
TMP = DATA / "tmp"
for d in (DATA, SRC, TMP, DATA / "thumb", DATA / "private", DATA / "receipts"):
    d.mkdir(exist_ok=True, parents=True)


class Full(Exception):
    pass


def usage(*paths):
    if os.name == "posix":
        rows = subprocess.check_output(
            ["du", "-s", "-B1", "--count-links", "--", *paths], text=True
        )
        return [int(row.split()[0]) for row in rows.splitlines()]
    return [
        sum(
            (p.stat().st_size + 4095) // 4096 * 4096
            for p in folder.rglob("*")
            if p.is_file()
        )
        for folder in paths
    ]


def logical(folder):
    return sum(p.stat().st_size for p in folder.rglob("*") if p.is_file())


@contextlib.contextmanager
def lock(path, wait=True):
    with open(path, "a+b") as f:
        if os.name == "posix":
            import fcntl

            fcntl.flock(f, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
        else:
            import msvcrt

            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_LOCK if wait else msvcrt.LK_NBLCK, 1)
        yield


class Quota:
    def __init__(
        self,
        root=ROOT,
        source=SRC,
        limit=70_000_000_000,
        media=30_000_000_000,
        floor=5_000_000_000,
    ):
        self.root, self.source, self.floor = root, source, floor
        self.limit = min(limit, 70_000_000_000, int(os.getenv("SERVER_BUDGET", limit)))
        self.media = min(media, 30_000_000_000, int(os.getenv("SOURCE_BUDGET", media)))
        self.ledger = root / "reservations"
        self.ledger.mkdir(exist_ok=True)

    def status(self):
        for i in range(8):
            try:
                total = usage(self.root)[0]
                src = logical(self.source)
                if (self.root / "backups").is_dir():
                    src += logical(self.root / "backups")
                break
            except (FileNotFoundError, subprocess.CalledProcessError):
                time.sleep(0.075)
        else:
            raise Full("磁盘统计暂不可用，请稍后再试")
        held = assets = 0
        for file in self.ledger.glob("*.hold"):
            if (
                os.name == "posix"
                and not Path("/proc", file.stem.split("-")[0]).exists()
            ):
                file.unlink(missing_ok=True)
                continue
            n, m = json.loads(file.read_text())
            held += n
            assets += m
        return dict(
            used=total,
            source=src,
            reserved=held,
            available=min(
                self.limit - total, shutil.disk_usage(self.root).free - self.floor
            )
            - held,
            source_left=self.media - src - assets,
        )

    @contextlib.contextmanager
    def reserve(self, n, asset=0):
        path = self.ledger / f"{os.getpid()}-{uuid.uuid4().hex}.hold"
        with lock(self.ledger / "guard"):
            status = self.status()
            if (
                n < 0
                or asset < 0
                or n > status["available"]
                or asset > status["source_left"]
            ):
                raise Full("存储额度不足，已暂停写入")
            path.write_text(json.dumps([n, asset]))
        try:
            yield
        finally:
            with lock(self.ledger / "guard"):
                path.unlink(missing_ok=True)

    @staticmethod
    def stream(path, chunks, limit, append=False):
        size = path.stat().st_size if append else 0
        try:
            with path.open("ab" if append else "wb") as f:
                for chunk in chunks:
                    size += len(chunk)
                    if size > limit:
                        raise Full("超过预留大小")
                    f.write(chunk)
            return size
        except Full:
            path.unlink(missing_ok=True)
            raise


quota = Quota()
if __name__ == "__main__":
    with lock(quota.ledger / "guard"):
        print(json.dumps(quota.status()))
        print({p.name: usage(p)[0] for p in ROOT.iterdir() if p.is_dir()})
        print({p.name: usage(p)[0] for p in DATA.iterdir() if p.is_dir()})
