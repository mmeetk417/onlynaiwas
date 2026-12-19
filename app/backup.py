"""Run on the private systemd deployment after stopping this project's API and synchronizer."""

import subprocess, time, os, shutil, tarfile
from .db import CONFIG, ROOT, DATA
from .quota import usage, quota, lock


def backup():
    backups = ROOT / "backups"
    backups.mkdir(mode=0o700, exist_ok=True)
    if (
        subprocess.run(
            ["systemctl", "--user", "is-active", "--quiet", "onlynaiwas-api"]
        ).returncode
        == 0
    ):
        raise RuntimeError("Stop onlynaiwas-api before taking a consistent backup")
    with lock(ROOT / "meta" / "sync.lock", False):
        if next(backups.glob("*.tar")):
            raise RuntimeError(
                "An existing backup is present. Move it to an approved location before making another."
            )
        inputs = [
            DATA / "receipts",
            DATA / "private",
            DATA / "thumb",
            DATA / "originals",
            ROOT / "meta",
        ]
        sqlsize = max(100_000_000, usage(DATA / "mysql")[0] * 2)
        assets = sum(usage(*inputs))
        need = assets + sqlsize * 2 + 64_000_000
        with quota.reserve(need, need):
            import resource

            resource.setrlimit(resource.RLIMIT_FSIZE, (need, need))
            env = {
                **os.environ,
                "LD_LIBRARY_PATH": str(ROOT / "bin/usr/lib/x86_64-linux-gnu"),
            }
            out = backups / time.strftime("%Y-%m-%d-%H%M%S.part")
            sql = backups / "naiwa.sql.part"
            try:
                with subprocess.Popen(
                    [
                        ROOT / "bin/usr/bin/mysqldump",
                        "--defaults-file=" + str(CONFIG / "admin.cnf"),
                        "-S",
                        str(ROOT / "run/mysql.sock"),
                        "--single-transaction",
                        "--no-tablespaces",
                        "naiwa",
                    ],
                    env=env,
                    stdout=subprocess.PIPE,
                ) as child:
                    quota.stream(
                        sql, iter(lambda: child.stdout.read(65536), b""), sqlsize
                    )
                    if child.wait():
                        raise RuntimeError("database export failed")
                with tarfile.open(out, "w") as archive:
                    archive.add(sql, "naiwa.sql")
                    for path in inputs:
                        archive.add(path, str(path.relative_to(ROOT)))
                out.replace(out.with_suffix(".tar"))
                print(out.with_suffix(".tar"))
            finally:
                out.unlink(missing_ok=True)
                sql.unlink(missing_ok=True)


if __name__ == "__main__":
    os.umask(0o077)
    backup()
