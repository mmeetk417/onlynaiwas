import os, tempfile, unittest, threading, time, pathlib, json, contextlib
from unittest.mock import patch, Mock
from concurrent.futures import ThreadPoolExecutor

tmp = tempfile.TemporaryDirectory()
root = pathlib.Path(tmp.name)
os.environ.update(
    NAI_ROOT=tmp.name, NAI_DB="sqlite:///" + str(root / "test.db"), NAI_CONFIG=tmp.name
)
for env in ("VIGGLE_API_KEY", "DEEPSEEK_API_KEY", "IMAGE_API_KEY"):
    os.environ.pop(env, None)
    os.environ.pop(env + "_FILE", None)
from app.video import *
from app.agent import *
from app.quota import Quota, Full
from app.sync import accept, receipts, stats, blocked_source, Exclusions
import io, subprocess
from PIL import Image


def png(color="red"):
    b = io.BytesIO()
    Image.new("RGB", (128, 96), color).save(b, format="png")
    return b.getvalue()


def setup():
    migrate()
    for id, mood in [("sleep", "困了躺在床上"), ("angry", "生气委屈忍住")]:
        accept(
            dict(stableID=id, title={"zh": mood}, series={"label": {"zh": "奶蛙"}}),
            png("blue" if id == "sleep" else "yellow"),
            "test",
        )
    catalog.reload()


class SourceTests(unittest.TestCase):
    def test_origin_policy(self):
        self.assertTrue(
            blocked_source({"sourceURLs": ["https://imgs.qiubiaoqing.com/p.png"]})
        )
        self.assertTrue(
            blocked_source(
                {"rights": {"attributionURL": "https://WWW.QiuBiaoQing.com./a"}}
            )
        )
        self.assertFalse(
            blocked_source(
                {
                    "sourceURLs": [
                        "https://notqiubiaoqing.com/a",
                        "https://example.test/qiubiaoqing.com",
                    ]
                }
            )
        )
        with tempfile.TemporaryDirectory() as folder:
            file = pathlib.Path(folder) / "deny.json"
            row = {
                "stableID": "source-1",
                "sourceURLs": ["//qiubiaoqing.com/p"],
                "sha256": "a" * 64,
            }
            Exclusions([row], file).persist()
            policy = Exclusions([], file)
            self.assertTrue(policy.blocks({"stableID": "new", "sha256": row["sha256"]}))
            self.assertTrue(policy.blocks({"stableID": "source-1", "sha256": "b" * 64}))
            self.assertFalse(policy.blocks({"stableID": "new", "sha256": "b" * 64}))


class TestQuota(unittest.TestCase):
    def test_limit(self):
        with tempfile.TemporaryDirectory() as f:
            path = pathlib.Path(f)
            src = path / "source"
            src.mkdir()
            budget = Quota(path, src, 2000000, 10, 0)
            with budget.reserve(7, 7):
                budget.stream(src / "old", [b"123", b"4567"], 7)
            with self.assertRaises(Full), budget.reserve(4, 4):
                pass
            with self.assertRaises(Full), budget.reserve(3, 3):
                budget.stream(src / "part", [b"12", b"34"], 3)
            self.assertFalse((src / "part").exists())
            self.assertEqual(
                Quota(path, src, 2000000, 10, 0).status()["source_left"], 3
            )

            def write():
                try:
                    with budget.reserve(3, 3):
                        time.sleep(0.1)
                        budget.stream(src / "end", [b"123"], 3)
                    return True
                except Full:
                    return False

            with ThreadPoolExecutor(max_workers=3) as pool:
                self.assertEqual(sum(pool.map(lambda x: write(), range(3))), 1)
            self.assertEqual(budget.status()["source_left"], 0)


class TestAgent(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        setup()

    def test_routes(self):
        with Session(engine, expire_on_commit=False) as db:

            def make(q, base="", method="local", fresh=False):
                return Assistant().create(
                    db, "guest-test", q, base, 1, method, fresh, ident(), None
                )

            self.assertEqual(catalog.find("明明很生气但是又不敢说话")[0]["id"], "angry")
            r = make("帮我做一张奶娃躺在床上不想上早八的表情包，配一句抽象文案")
            self.assertEqual(r["target"], "sleep")
            r = make("加字“保留我的原文”", "angry")
            self.assertEqual(r["lines"][0], "保留我的原文")
            self.assertTrue(make("加字“保留我的原文”", "angry")["cached"])
            self.assertEqual(make("只要文案", "sleep")["target"], "sleep")
            self.assertIn("再加一帧", make("动图", "sleep")["log"][-1])
            self.assertIn("本地", make("AI生图", "", method="image")["mode"])
            self.assertFalse(
                make("再生成", "", method="deepseek", fresh=True)["cached"]
            )
            with self.assertRaises(Exception):
                Plan.model_validate({"tool": "shell", "lines": ["x"], "words": []})


class Fake:
    def __init__(self):
        self.posts = 0
        self.calls = 0
        self.failed = False
        self.ready = False
        self.limited = False

    def headers(self):
        return {}

    def submit(self, id, p):
        self.posts += 1
        return "vid_demo"

    def query(self, id):
        self.calls += 1
        if self.limited:
            raise httpx.TimeoutException("simulated")
        if self.ready:
            return {"status": "ready", "video_url": "https://cdn.viggle.ai/demo.mp4"}
        return {"status": "queued", "queue_position": 8, "estimated_wait_seconds": 60}

    def take(self, url, db, owner):
        if self.failed:
            raise ValueError()
        return own(db, "file-clip", owner, "file")


class VideoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        migrate()
        with Session(engine) as db:
            add(db, "user", "u", dict(daily=250), "u")
            add(
                db,
                "file",
                "u",
                dict(
                    sha="A",
                    origin="upload",
                    ms=6000,
                    width=480,
                    height=320,
                    format="mp4",
                    fps=24,
                ),
                "file-clip",
            )
            add(
                db,
                "file",
                "u",
                dict(
                    sha="B",
                    origin="upload",
                    bytes=640,
                    format="png",
                    frames=1,
                    width=128,
                    height=96,
                ),
                "file-char",
            )
            db.commit()
        (PRIVATE / "file-char").write_bytes(png())
        subprocess.run(
            [
                FF,
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                "testsrc2=size=480x320:rate=24:duration=6",
                "-threads",
                "1",
                "-c:v",
                "libx264",
                "-f",
                "mp4",
                str(PRIVATE / "file-clip"),
            ],
            check=True,
        )

    def params(self, mode):
        return Params(
            mode=mode,
            video="file-clip",
            character="file-char",
            start=0,
            end=5.5,
            nonce=ident(),
        ).model_dump()

    def test_limits(self):
        self.assertEqual(
            [cost(m, 10.47)["credits"] for m in ["lite", "planner", "agent"]],
            [22, 55, 110],
        )
        self.assertEqual(cost("remix", 10.47)["credits"], 10.47)
        for k, (lo, hi, *_) in MODES.items():
            cost(k, lo)
            cost(k, hi)
            for bad in [lo - 0.01, hi + 0.01]:
                with self.assertRaises(HTTPException):
                    cost(k, bad)

    def test_wire(self):
        for m in MODES:
            p = {
                **self.params(m),
                "clip": "file-clip",
                "ext": "png",
                "prompt": "test" if m == "agent" else "",
            }

            def post(url, files, data, **kw):
                if m == "remix":
                    self.assertTrue(url.endswith("/renders"))
                    self.assertEqual(set(files), {"image", "motion_video"})
                else:
                    self.assertTrue(url.endswith("/videos"))
                    self.assertEqual(set(files), {"driving_video", "character_image"})
                    self.assertEqual(data["enhance_mode"], m)
                    self.assertEqual("prompt" in data, m == "agent")
                self.assertTrue(
                    set(data) <= set(["prompt", "background_mode", "enhance_mode"])
                )
                return httpx.Response(
                    200,
                    json={"id": "vid_mock"},
                    request=httpx.Request("POST", "https://mock.invalid"),
                )

            with (
                patch.object(Viggle, "headers", return_value={}),
                patch.object(httpx, "post", post),
            ):
                self.assertEqual(Viggle().submit("req", p), "vid_mock")
        with self.assertRaises(HTTPException):
            Viggle().take("https://viggle.ai.invalid/demo", None, "u")

    def test_download_policy(self):
        url = (
            "https://"
            + Viggle.outputs_host
            + "/outputs/video.mp4?X-Amz-Signature=fixture"
        )
        self.assertTrue(Viggle.trusted_result(url))
        self.assertTrue(Viggle.trusted_result("https://cdn.viggle.ai/test.mp4"))
        for bad in [
            url.replace("https:", "http:"),
            url.replace(Viggle.outputs_host, "other.r2.cloudflarestorage.com"),
            url.replace("/outputs/", "/other/"),
            url.replace("/outputs/", "/outputs/%2e%2e/"),
            url.replace("https://", "https://user@"),
            url.split("?")[0],
            None,
        ]:
            with self.assertRaises(HTTPException):
                Viggle().take(bad, None, "u")
        with patch.object(httpx, "stream", side_effect=TimeoutError) as request:
            with self.assertRaises(TimeoutError):
                Viggle().take(url, None, "u")
            request.assert_called_once_with(
                "GET", url, timeout=60, follow_redirects=False
            )

    def test_motion_contract(self):
        fake = Fake()
        j = Jobs(fake)
        with Session(engine, expire_on_commit=False) as db:
            req = MotionRequest(
                image="file-char", prompt="圆点从左向右滚动", seconds=5, nonce=ident()
            )
            for bad in [4, 16, 0]:
                with self.assertRaises(HTTPException):
                    j.motion(db, "u", req.model_copy(update=dict(seconds=bad)))
            with self.assertRaises(HTTPException):
                j.motion(db, "u", req.model_copy(update=dict(image="file-clip")))
            with self.assertRaises(HTTPException):
                j.motion(db, "u", req.model_copy(update=dict(prompt="  ")))
            with self.assertRaises(HTTPException):
                j.motion(db, "guest-1", req)
            add(db, "user", "restricted", dict(daily=0), "restricted")
            db.flush()
            with self.assertRaises(HTTPException):
                j.motion(db, "restricted", req)
            q = j.motion(db, "u", req)
            self.assertEqual(q, j.motion(db, "u", req))
            self.assertEqual((q["price"]["credits"], q["price"]["usd"]), (5, 0.05))
            self.assertEqual(motion_cost(15)["credits"], 15)
            self.assertEqual(fake.posts, 0)
            with self.assertRaises(HTTPException):
                j.confirm(db, "u", q["id"], 5)
            with self.assertRaises(HTTPException):
                j.confirm(db, "u", q["id"], 6, True)
            with self.assertRaises(HTTPException):
                j.confirm(db, "restricted", q["id"], 5, True)

            def post(url, files, data, **kw):
                self.assertEqual(url, "https://apis.viggle.ai/v1/videos")
                self.assertEqual(list(files), ["first_frame_image"])
                self.assertEqual(files["first_frame_image"][1].read(), png())
                self.assertEqual(
                    data,
                    dict(
                        prompt=req.prompt,
                        quality="high",
                        duration_s="5",
                        resolution="768p",
                        enhance="false",
                        aspect_ratio="4:3",
                    ),
                )
                return httpx.Response(
                    200,
                    json=dict(id="vid_test"),
                    request=httpx.Request("POST", "https://mock.invalid"),
                )

            with (
                patch.object(Viggle, "headers", return_value={}),
                patch.object(httpx, "post", post),
            ):
                self.assertEqual(Viggle().submit("req", q["params"]), "vid_test")

    def test_motion_recovery(self):
        fake = Fake()
        j = Jobs(fake)
        with Session(engine, expire_on_commit=False) as db:
            req = MotionRequest(
                image="file-char", prompt="蓝色圆点滚动", seconds=5, nonce=ident()
            )
            q = j.motion(db, "u", req)
            args = db, "u", q["id"], 5, True
            key = j.confirm(*args)["id"]
            self.assertEqual(j.confirm(*args)["id"], key)
            r = db.get(Row, key)
            j.step(db, r)
            j.step(db, r)
            self.assertEqual(r.data["state"], "排队")
            fake.ready = True
            fake.query = Mock(
                return_value={
                    "status": "ready",
                    "credits_used": 5,
                    "video_url": "https://cdn.viggle.ai/test.mp4",
                }
            )
            j.step(db, r)
            self.assertEqual(r.data["mp4"], "file-clip")
            self.assertEqual(r.data["details"], {})
            self.assertEqual(r.data["price"]["actual"], 5)
        with Session(engine, expire_on_commit=False) as db:
            j = Jobs(fake)
            r = db.get(Row, key)
            with patch.object(Encode, "run", side_effect=TimeoutError):
                j.step(db, r)
            self.assertEqual(r.data["state"], "转码待重试")
            from app.main import resume

            resume(key, db, Mock(owner="u"))
            j.step(db, r)
            self.assertEqual(r.data["state"], "完成")
            with Image.open(PRIVATE / r.data["result"]) as gif:
                self.assertGreater(gif.n_frames, 50)
                self.assertEqual(gif.info["loop"], 0)
            self.assertEqual(fake.posts, 1)
            self.assertEqual(fake.calls, 1)
            fake.query.assert_called_once()
            self.assertTrue(
                set(["file-clip", "file-char", r.data["result"]]) <= set(r.data["refs"])
            )

    def test_restart(self):
        fake = Fake()
        j = Jobs(fake)
        with Session(engine, expire_on_commit=False) as db:
            q = j.prepare(db, "u", self.params("lite"))
            with self.assertRaises(HTTPException):
                j.confirm(db, "u", q["id"], 0)
            args = db, "u", q["id"], q["price"]["credits"]
            key = j.confirm(*args)["id"]
            self.assertEqual(j.confirm(*args)["id"], key)
            with self.assertRaises(HTTPException):
                own(db, key, "another", "job")
            j.step(db, db.get(Row, key))
        with Session(engine, expire_on_commit=False) as db:
            r = db.get(Row, key)
            j = Jobs(fake)
            j.step(db, r)
            self.assertEqual(r.data["details"]["queue_position"], 8)
            fake.limited = True
            for _ in range(7):
                j.step(db, r)
            self.assertEqual(r.data["state"], "待恢复")
            r.update(tries=0, state="已受理", created=now() - 8000)
            j.step(db, r)
            self.assertEqual(r.data["state"], "待恢复")
            r.update(resumed=now(), state="已受理")
            fake.limited = False
            fake.ready = True
            fake.failed = True
            j.step(db, r)
            self.assertEqual(r.data["state"], "取回视频")
            fake.failed = False
            j.step(db, r)
            self.assertEqual(r.data["state"], "完成")
            self.assertEqual(fake.posts, 1)

    def test_disconnect(self):
        for code in [0, 402, 429]:
            fake = Fake()
            fake.submit = Mock(
                side_effect=httpx.HTTPStatusError(
                    "test", request=None, response=httpx.Response(code)
                )
                if code
                else httpx.ReadTimeout("test")
            )
            j = Jobs(fake)
            with Session(engine, expire_on_commit=False) as db:
                data = dict(params=self.params("planner"), state="等待上传")
                r = add(db, "job", "u", data)
                db.commit()
                j.step(db, r)
                self.assertEqual(r.data["state"], "失败" if code else "提交状态未知")
                self.assertEqual(fake.submit.call_count, 1)
                r.update(state="上传中")
                db.commit()
                Jobs(fake).step(db, r)
                self.assertEqual(fake.submit.call_count, 1)


def tearDownModule():
    engine.dispose()
    tmp.cleanup()


if __name__ == "__main__":
    unittest.main()
