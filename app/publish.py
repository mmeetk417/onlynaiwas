import sys, hashlib
from .quota import *

if __name__ == "__main__":
    dst = ROOT / "release" / "OnlyNaiwas-1.0.0-x64.exe"
    dst.parent.mkdir(exist_ok=True)
    p = TMP / uuid.uuid4().hex
    with quota.reserve(180000000):
        try:
            quota.stream(p, iter(lambda: sys.stdin.buffer.read(131072), b""), 180000000)
            if hashlib.sha256(p.read_bytes()).hexdigest() != sys.argv[1]:
                raise ValueError("installer checksum")
            p.replace(dst)
            print("published", dst.stat().st_size)
        finally:
            p.unlink(missing_ok=True)
