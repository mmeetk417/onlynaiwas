"""Publish the checked installer atomically within the server quota."""

import hashlib
import sys
import uuid

from .quota import ROOT, TMP, quota


class InstallerPublisher:
    limit = 180_000_000

    def __init__(self, root=ROOT, temp=TMP, budget=quota):
        self.destination = root / "release" / "OnlyNaiwas-1.1.0-x64.exe"
        self.temp = temp
        self.budget = budget

    def publish(self, stream, expected):
        self.destination.parent.mkdir(exist_ok=True)
        staged = self.temp / uuid.uuid4().hex
        with self.budget.reserve(self.limit):
            try:
                self.budget.stream(staged, iter(lambda: stream.read(131072), b""), self.limit)
                if hashlib.sha256(staged.read_bytes()).hexdigest() != expected:
                    raise ValueError("installer checksum")
                staged.replace(self.destination)
                return self.destination.stat().st_size
            finally:
                staged.unlink(missing_ok=True)


if __name__ == "__main__":
    print("published", InstallerPublisher().publish(sys.stdin.buffer, sys.argv[1]))
