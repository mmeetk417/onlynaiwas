"""Test the production build with a loopback-only disposable DB and in-process provider."""

import io, json, os, pathlib, socket, subprocess, sys, tempfile, threading, time

base = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(base))
temp = tempfile.TemporaryDirectory(dir=base / "tests" / "out")
root = pathlib.Path(temp.name)
os.environ.update(
    NAI_ROOT=str(root),
    NAI_CONFIG=str(root),
    NAI_DB="sqlite:///" + str(root / "test.db"),
)
for name in ["JEEKMIND_API_KEY", "IMAGE_API_KEY", "DEEPSEEK_API_KEY", "AGDR_API_KEY"]:
    os.environ.pop(name, None)
    os.environ.pop(name + "_FILE", None)

import asyncio
import uvicorn
from fastapi.staticfiles import StaticFiles
from PIL import Image
from app import main, agdr
from app.db import Session, engine, items, migrate
from app.media import put
from app.sync import accept


class Isolated:
    count = 0

    def headers(self):
        return {}

    def submit(self, key, params):
        assert params["model"] == "me-MiniMax-H3"
        assert (
            len(params["reference_images"])
            == {"h3": 2, "replace": 1, "transfer": 0}[params["mode"]]
        )
        if params["mode"] == "h3":
            assert params["instruction"].endswith("模拟润色：色块从左向右移动")
        elif params["mode"] == "replace":
            assert "嘴角上扬" in params["instruction"]
            assert "连续画面" in params["instruction"]
            assert "秒" not in params["instruction"] and "frame" not in params["instruction"]
        else:
            assert "模拟润色" not in params["instruction"]
        assert (
            params["prompt"]
            == {"h3": "色块从左向右移动", "replace": "", "transfer": "加快节奏"}[
                params["mode"]
            ]
        )
        self.count += 1
        return str(self.count)

    def query(self, key):
        assert key in ("1", "2", "3")
        return dict(status="ready", video_url="fixture", amount=-5)

    def take(self, url, db, owner):
        assert url == "fixture"
        file = root / f"clip-{self.count}.mp4"
        from imageio_ffmpeg import get_ffmpeg_exe

        subprocess.check_call(
            [
                get_ffmpeg_exe(),
                "-nostdin",
                "-y",
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                f"testsrc2=size=360x270:rate=24:duration={5 if self.count == 1 else 6.6}",
                "-threads",
                "1",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                str(file),
            ]
        )
        return put(db, owner, file, True, "jeekmind")


main.jobs.provider = Isolated()
main.configured = agdr.configured = lambda name: name in (
    "JEEKMIND_API_KEY",
    "AGDR_API_KEY",
)
scopes = []


def rewrite(params, pictures, frames=()):
    scopes.append((params["mode"], len(pictures)))
    if params["mode"] in ("replace", "transfer"):
        assert 3 < len(frames) <= 18 and frames[0][0] == 0
        assert frames[-1][0] < params["clipSeconds"]
    if params["mode"] == "transfer":
        raise TimeoutError()
    if params["mode"] == "replace":
        return json.dumps(
            dict(
                subject="画面中央的主角",
                expression="笑时眼睛随嘴角上扬微微眯起",
            )
        )
    return "模拟润色：" + (params["prompt"] or "只替换主角")


agdr.request = rewrite
main.app.mount("/", StaticFiles(directory=base / "dist", html=True))
migrate()
for i, name in enumerate(
    [
        "fixture",
        "ui-frog-front",
        "ui-frog-side",
        "ui-frog-back",
        "ui-little-front",
        "ui-egg-front",
        "ui-egg-side",
        "ui-egg-back",
        "ui-pink-crying-front",
        "ui-bean-front",
        "fixture-side",
    ]
):
    b = io.BytesIO()
    Image.new("RGB", (360, 270), (100 + i, 145, 220)).save(b, "PNG")
    accept(
        dict(
            stableID=name,
            title={
                "zh": "奶蛙"
                if "ui-frog" in name
                else "奶蛋"
                if "ui-egg" in name
                else "色块"
            },
            ui=name.startswith("ui-"),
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
                if not r.data["aiEnabled"]:
                    r.update(aiEnabled=True)
                    db.commit()
            for r in items(db, "job"):
                if r.data["next"] <= time.time():
                    main.jobs.step(db, r)


with socket.socket() as sock:
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    if os.name == "nt":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    config = uvicorn.Config(main.app, log_level="error", lifespan="off", loop="none")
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
            timeout=100,
        )
        assert main.jobs.provider.count == 3
        assert scopes == [("h3", 0), ("h3", 3), ("replace", 2), ("transfer", 1)], scopes
    finally:
        server.should_exit = True
        stop.set()
        task.join(5)
        service.join(5)
        engine.dispose()
        temp.cleanup()
