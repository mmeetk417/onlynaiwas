"""Test the production build with a loopback-only disposable DB and in-process provider."""

import io, os, pathlib, shutil, socket, subprocess, sys, tempfile, threading, time

base = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(base))
temp = tempfile.TemporaryDirectory(dir=base / "tests" / "out")
root = pathlib.Path(temp.name)
os.environ.update(
    NAI_ROOT=str(root),
    NAI_CONFIG=str(root),
    NAI_DB="sqlite:///" + str(root / "test.db"),
)
for name in ["VIGGLE_API_KEY", "IMAGE_API_KEY", "DEEPSEEK_API_KEY"]:
    os.environ.pop(name, None)
    os.environ.pop(name + "_FILE", None)

import uvicorn
from fastapi.staticfiles import StaticFiles
from PIL import Image
from app import main
from app.db import Session, engine, items, migrate
from app.media import put
from app.sync import accept


class Isolated:
    count = 0

    def headers(self):
        return {}

    def submit(self, key, params):
        assert params["mode"] == "h3"
        assert params["prompt"] == "色块从左向右移动"
        self.count += 1
        return "vid_test_local"

    def query(self, key):
        assert key == "vid_test_local"
        return dict(status="ready", video_url="fixture", credits_used=5)

    def take(self, url, db, owner):
        assert url == "fixture"
        file = root / "clip.mp4"
        shutil.copyfile(base / "tests/out/shapes.mp4", file)
        return put(db, owner, file, True, "viggle")


main.jobs.provider = Isolated()
main.configured = lambda name: name == "VIGGLE_API_KEY"
main.app.mount("/", StaticFiles(directory=base / "dist", html=True))
migrate()
for i, name in enumerate(
    ["fixture", "ui-frog-front", "ui-little-front", "ui-egg-front"]
):
    b = io.BytesIO()
    Image.new("RGB", (360, 270), (100 + i, 145, 220)).save(b, "PNG")
    accept(
        dict(
            stableID=name,
            title={"zh": "色块"},
            ui=bool(i),
            series={"label": {"zh": "测试"}},
        ),
        b.getvalue(),
        "test",
    )
main.catalog.reload()
stop = threading.Event()


def worker():
    while not stop.wait(0.25):
        with Session(engine, expire_on_commit=False) as db:
            for r in items(db, "user"):
                if not r.data["daily"]:
                    r.update(daily=20)
                    db.commit()
            for r in items(db, "job"):
                if r.data["next"] <= time.time():
                    main.jobs.step(db, r)


with socket.socket() as sock:
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    config = uvicorn.Config(main.app, log_level="error", lifespan="off")
    server = uvicorn.Server(config)
    service = threading.Thread(
        target=server.run, kwargs={"sockets": [sock]}, daemon=True
    )
    task = threading.Thread(target=worker, daemon=True)
    service.start()
    task.start()
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.05)
        assert server.started
        subprocess.run(
            ["node", "tests/motion_flow.cjs", str(port)],
            check=True,
            cwd=base,
            timeout=75,
        )
        assert main.jobs.provider.count == 1
    finally:
        server.should_exit = True
        stop.set()
        task.join(5)
        service.join(5)
        engine.dispose()
        temp.cleanup()
