"""Create the private systemd deployment archive while the API and sync are stopped."""

import os
import subprocess
import tarfile
import time

from .db import CONFIG, ROOT
from .quota import lock, quota, usage


class DeploymentBackup:
    def __init__(self, root=ROOT, config=CONFIG, budget=quota):
        self.root = root
        self.config = config
        self.budget = budget
        self.directory = root / "backups"

    def run(self):
        self.directory.mkdir(mode=0o700, exist_ok=True)
        status = subprocess.run(
            ["systemctl", "--user", "is-active", "--quiet", "onlynaiwas-api"]
        )
        if status.returncode == 0:
            raise RuntimeError("Stop onlynaiwas-api before taking a consistent backup")
        with lock(self.root / "meta" / "sync.lock", False):
            if any(self.directory.glob("*.tar")):
                raise RuntimeError(
                    "An existing backup is present. Move it to an approved location before making another."
                )
            data = self.root / "data"
            inputs = [data / name for name in ("receipts", "private", "thumb", "originals")]
            inputs.append(self.root / "meta")
            sqlsize = max(100_000_000, usage(data / "mysql")[0] * 2)
            need = sum(usage(*inputs)) + sqlsize * 2 + 64_000_000
            with self.budget.reserve(need, need):
                import resource

                resource.setrlimit(resource.RLIMIT_FSIZE, (need, need))
                self._archive(inputs, sqlsize)

    def _dump(self, sql, sqlsize):
        env = {
            **os.environ,
            "LD_LIBRARY_PATH": str(self.root / "bin/usr/lib/x86_64-linux-gnu"),
        }
        with subprocess.Popen(
            [
                self.root / "bin/usr/bin/mysqldump",
                "--defaults-file=" + str(self.config / "admin.cnf"),
                "-S",
                str(self.root / "run/mysql.sock"),
                "--single-transaction",
                "--no-tablespaces",
                "naiwa",
            ],
            env=env,
            stdout=subprocess.PIPE,
        ) as child:
            self.budget.stream(
                sql, iter(lambda: child.stdout.read(65536), b""), sqlsize
            )
            if child.wait():
                raise RuntimeError("database export failed")

    def _archive(self, inputs, sqlsize):
        out = self.directory / time.strftime("%Y-%m-%d-%H%M%S.part")
        sql = self.directory / "naiwa.sql.part"
        try:
            self._dump(sql, sqlsize)
            with tarfile.open(out, "w") as archive:
                archive.add(sql, "naiwa.sql")
                for path in inputs:
                    archive.add(path, str(path.relative_to(self.root)))
            out.replace(out.with_suffix(".tar"))
            print(out.with_suffix(".tar"))
        finally:
            out.unlink(missing_ok=True)
            sql.unlink(missing_ok=True)


def backup():
    DeploymentBackup().run()


if __name__ == "__main__":
    os.umask(0o077)
    backup()
