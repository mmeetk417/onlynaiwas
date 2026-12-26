"""Offline integration check. Run as a standalone process for a fresh application root."""
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import av
from imageio_ffmpeg import get_ffmpeg_exe
from PIL import Image
from fastapi.testclient import TestClient


def exercise(root):
    os.environ.update(NAI_ROOT=str(root), NAI_CONFIG=str(root), NAI_DB="sqlite:///" + str(root / "test.db"))
    for key in ("JEEKMIND", "IMAGE", "AGDR", "DEEPSEEK"):
        for suffix in ("_API_KEY", "_API_KEY_FILE"):
            os.environ.pop(key + suffix, None)
    from app import main, retire
    from app.db import Session, Row, add, migrate, engine, DATA
    from app.sync import accept, receipts

    migrate()
    clip = root / "source.mp4"
    subprocess.run([
        get_ffmpeg_exe(), "-nostdin", "-loglevel", "error", "-f", "lavfi",
        "-i", "testsrc2=size=480x320:rate=24:duration=3", "-threads", "1",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", str(clip)
    ], check=True, timeout=25)
    # Avoid starting the production worker. Advance only this test's two tasks.
    client = TestClient(main.app, headers={"X-Only": "1"})
    assert client.get("/api/me").status_code == 200
    def post(path, **kw):
        res = client.post("/api/" + path, **kw)
        assert res.is_success, (res.status_code, res.text[:100])
        return res.json()

    source = post("upload?video=true", content=clip.read_bytes())
    assert source["width"] == 480
    for mode in ("gif", "mp4"):
        request = dict(mode=mode, video=source["id"], start=0.5, end=2.5,
                       crop=[.25, .2, .5, .6], edge=360, fps=12, nonce="test-local-crop-" + mode)
        job = post("jobs", json=request)
        assert job["state"] == "排队"
        assert post("jobs", json=request)["id"] == job["id"]
        with Session(engine, expire_on_commit=False) as db:
            main.jobs.step(db, db.get(Row, job["id"]))
        result = client.get("/api/jobs/" + job["id"]).json()
        assert result["state"] == "完成", result["state"]
        file_url = "/api/file/" + result["result"]
        body = client.get(file_url).content
        part = client.get(file_url, headers={"Range": "bytes=0-15"})
        assert part.status_code == 206 and part.content == body[:16]
        if mode == "gif":
            with Image.open(io.BytesIO(body)) as image:
                assert image.size == (240, 192) and image.n_frames == 24 and image.info["loop"] == 0
                count = image.n_frames
        else:
            with av.open(io.BytesIO(body)) as movie:
                frames = list(movie.decode(video=0))
                assert len(frames) == 48
                assert all((f.width, f.height) == (240, 192) for f in frames)
                count = len(frames)
        print(mode, "240 x 192", count, "frames, 206, sha256", hashlib.sha256(body).hexdigest())
    client.close()

    raw = io.BytesIO()
    Image.new("RGB", (87, 66), "green").save(raw, "PNG")
    accept(dict(stableID="old-layer", title={"zh": "旧图层"}, series={"label": {"zh": "测试"}}),
           raw.getvalue(), "test")
    receipt = receipts / "old-layer.json"
    entry = json.loads(receipt.read_text())
    # Simulate an existing receipt that has just been marked excluded.
    entry["sourceURLs"] = ["https://qiubiaoqing.com/fixture"]
    receipt.write_text(json.dumps(entry))
    doc = dict(frames=[{"id": "old-layer"}], layers=[{"src": "old-layer"}], log=["旧版 动图"])
    with Session(engine) as db:
        work = add(db, "work", "owner", dict(doc=doc, refs=["old-layer"], title="旧作品", out=""), "old-work")
        db.commit()
        stamp = work.ts
    retire.run(False)
    with Session(engine) as db:
        assert db.get(Row, "old-work").data["doc"] == doc and receipt.is_file()
    retire.run(True)
    with Session(engine) as db:
        work = db.get(Row, "old-work")
        key = work.data["refs"][0]
        assert work.owner == "owner" and stamp == work.ts and work.data["title"] == "旧作品"
        saved = work.data["doc"]
        assert saved["frames"][0]["id"] == saved["layers"][0]["src"] == key
        assert saved["log"] == doc["log"] and not receipt.exists()
        assert db.get(Row, key).owner == "owner"
        assert (DATA / "private" / key).read_bytes() == raw.getvalue()
    print("dry run, apply, frame/layer references, timestamp, ownership and file bytes OK")
    engine.dispose()


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    with tempfile.TemporaryDirectory() as tmp:
        exercise(Path(tmp))
