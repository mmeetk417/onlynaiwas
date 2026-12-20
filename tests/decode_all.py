"""Exercise the browser image decoder on a private loopback-only fixture of the retained files."""

import http.server, json, os, pathlib, secrets, shutil, subprocess, tempfile, time
from app.sync import read, receipts, SRC, TMP, quota


def check():
    rows = [read(p) for p in receipts.glob("*.json")]
    rows = [
        r
        for r in rows
        if "qiubiaoqing.com" not in json.dumps(r).lower() and not r.get("disabled")
    ]
    prefix = "/" + secrets.token_hex(20) + "/"
    metrics = {}
    body = """<!doctype html><meta charset="UTF-8"><script>
    (async()=>{
      const errors=[];
      for(let i=0;i<TOTAL;i++){
        let img = new Image();
        img.src='./'+i;
        try {await img.decode(); if(!img.naturalWidth)throw Error('width');}
        catch(e){errors.push([i,e.name]);}
        img.removeAttribute('src');
      }
      await fetch('./done',{method:'POST',body:JSON.stringify(errors)})
    })()
    </script>""".replace("TOTAL", str(len(rows))).encode()

    class Fixture(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):
            pass

        def reply(self, mime, data):
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path == prefix:
                return self.reply("text/html", body)
            tail = self.path[len(prefix) :]
            if (
                not self.path.startswith(prefix)
                or not tail.isdigit()
                or int(tail) >= len(rows)
            ):
                return self.send_error(404)
            row = rows[int(tail)]
            self.reply("image/" + row["format"], (SRC / row["sha256"]).read_bytes())

        def do_POST(self):
            if self.path != prefix + "done":
                return self.send_error(404)
            errors = json.loads(
                self.rfile.read(min(160000, int(self.headers["Content-Length"])))
            )
            self.reply("text/plain", b"ok")
            metrics["errors"] = [(rows[idx]["stableID"], msg) for idx, msg in errors]

    with (
        quota.reserve(450000000),
        tempfile.TemporaryDirectory(dir=TMP, ignore_cleanup_errors=True) as profile,
        http.server.ThreadingHTTPServer(("127.0.0.1", 0), Fixture) as server,
    ):
        server.timeout = 0.25
        browser = subprocess.Popen(
            [
                "google-chrome",
                "--headless",
                "--disable-gpu",
                "--no-first-run",
                "--disable-background-networking",
                "--disable-extensions",
                "--disable-sync",
                "--disk-cache-size=1048576",
                "--user-data-dir=" + profile,
                f"http://127.0.0.1:{server.server_port}" + prefix,
            ],
            env={**os.environ, "HOME": profile, "TMPDIR": profile},
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            until = time.monotonic() + 360
            while not metrics and time.monotonic() < until and browser.poll() is None:
                server.handle_request()
            if not metrics:
                raise RuntimeError("Browser did not report its results")
            print(
                "decoded",
                len(rows),
                "failures",
                len(metrics["errors"]),
                metrics["errors"][:40],
                flush=True,
            )
            if metrics["errors"]:
                raise SystemExit(1)
        finally:
            browser.terminate()
            try:
                browser.wait(5)
            except subprocess.TimeoutExpired:
                browser.kill()
                browser.wait()


if __name__ == "__main__":
    check()
