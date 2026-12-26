import os, tempfile, unittest, threading, time, pathlib, json, contextlib
from unittest.mock import patch, Mock
from concurrent.futures import ThreadPoolExecutor

tmp = tempfile.TemporaryDirectory()
root = pathlib.Path(tmp.name)
os.environ.update(
    NAI_ROOT=tmp.name, NAI_DB="sqlite:///" + str(root / "test.db"), NAI_CONFIG=tmp.name
)
for env in ("JEEKMIND_API_KEY", "DEEPSEEK_API_KEY", "IMAGE_API_KEY", "AGDR_API_KEY"):
    os.environ.pop(env, None)
    os.environ.pop(env + "_FILE", None)
from app.video import *
from app import agdr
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
    def test_gallery_curation(self):
        policy = Exclusions()
        for row in (
            {"stableID": "ui-poo-side"},
            {"stableID": "dot-naiwa-0132"},
            {"series": {"id": "nai-shi"}},
            {"series": {"label": {"zh": "奶屎"}}},
        ):
            self.assertTrue(policy.blocks(row))
        self.assertFalse(policy.blocks({"stableID": "ui-little-front"}))
        c = Catalog()
        c.rows = {
            role: dict(id=role, role=role, ui=False, _search=role)
            for role in ("小奶蛙", "奶蛙")
        }
        self.assertEqual(c.find("小奶娃"), [c.rows["小奶蛙"]])
        self.assertEqual(c.find(role="小奶娃"), c.find("小奶蛙表情包"))

    def test_legacy_job_messages(self):
        from app.main import public_job

        for reason in (
            "技灵算力不足",
            "余额不足",
            "Viggle 请求失败",
            "可免费重试转 GIF",
        ):
            row = Row(kind="job", data={"state": "失败", "error": reason})
            msg = public_job(row)["error"]
            self.assertTrue(msg)
            self.assertNotRegex(msg, "技灵|余额|算力|Viggle|免费")
            self.assertEqual(row.data["error"], reason)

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


class TimelineTests(unittest.TestCase):
    def test_brief_local_change(self):
        # The patch exists for 0.2s between the three legacy sample positions.
        path = root / "flash.mp4"
        subprocess.run(
            [
                FF,
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                "color=black:s=320x240:r=30:d=5",
                "-vf",
                "drawbox=x=100:y=110:w=30:h=12:color=white:t=fill:enable='between(t,0.63,0.83)'",
                "-threads",
                "1",
                "-c:v",
                "libx264",
                "-y",
                str(path),
            ],
            check=True,
        )
        frames = agdr.timeline.sample_clip(
            path, 5, lambda im: im.getpixel((111, 115))[0]
        )
        self.assertTrue(any(0.63 <= t <= 0.83 and v > 200 for t, v in frames))
        self.assertTrue(all(v < 20 for t, v in frames if t < 0.6 or t > 0.9))
        self.assertEqual(frames[0][0], 0)
        self.assertGreater(frames[-1][0], 4.8)
        self.assertLessEqual(len(frames), 18)
        samples = [(i / 10, i, i % 23) for i in range(150)]
        selected = agdr.timeline._choose(samples, 15)
        self.assertEqual(len(selected), 18)
        self.assertLess(max(b[0] - a[0] for a, b in zip(selected, selected[1:])), 1.4)

    def test_original_motion_and_expression_cues(self):
        pic = dict(type="input_image", image_url="fixture")
        frames = [(0, pic), (0.63, pic), (1.4, pic), (4.1, pic)]
        for mode in ["replace", "transfer"]:
            p = dict(
                mode=mode,
                seconds=5,
                clipSeconds=4.2,
                reference_images=["side"],
                prompt="看向左边",
            )
            body = agdr.request_body(p, [pic, pic], frames)
            content = body["input"][0]["content"]
            self.assertEqual(content[1:3], [pic, pic])
            self.assertEqual(content[4:], [pic] * 4)
            self.assertNotIn("0.63", str(content))
            self.assertIn("连续画面", content[0]["text"])
            self.assertEqual(body["instructions"], agdr.timeline.RULES)
            self.assertEqual(len(agdr.request_body(p, [])["input"][0]["content"]), 1)

        def describe(face="", text="", subject=""):
            answer = json.dumps(dict(subject=subject, expression=face))
            return agdr.timeline.describe(answer, text, len(frames))["prompt"]

        original = "只换左边的人，别动右边的小狗"
        out = describe("笑时眼睛随嘴角上扬微微眯起", original)
        self.assertTrue(out.startswith(original))
        self.assertIn("嘴角上扬", out)
        self.assertNotIn("秒", out)
        self.assertIn("左边的人", describe(subject="左边的人"))
        self.assertEqual(describe(), "")
        self.assertEqual(describe("抬眉", "字" * 800), "字" * 800)
        for extra in (
            "0–1.4 秒低头", "1.4s 笑", "第2帧转身", "00:03 抬眉", "两秒眨眼",
            "1.4s微笑", "每秒点头", "先抬头再闭眼", "停顿一下", "加快节奏", "笑。转身。", "低头\n跳起",
        ):
            self.assertEqual(describe(extra, original), original)
        explicit = "第2秒加快节奏"
        self.assertEqual(describe("0–2 秒停住", explicit), explicit)
        with self.assertRaises(ValueError):
            agdr.timeline.describe('{"focus":"","beats":[]}', original, 4)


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
            return {"status": "ready", "video_url": "https://oss.jeekmind.com/demo.mp4"}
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
            # Legacy user with a smaller allowance than any single generation.
            add(db, "user", "u", dict(daily=1), "u")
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

    def test_only_site_budget_is_enforced(self):
        from app.main import profile

        with Session(engine) as db:
            user = add(db, "user", "legacy", dict(daily=20), "legacy")
            day = time.strftime("%Y%m%d", time.gmtime(now() + 28800))
            personal = add(db, "spent", user.id, dict(total=17), "spent-" + day + user.id)
            db.flush()
            gate = db.get(Row, "schema")
            shared = db.get(Row, "spent-" + day + "system")
            gate.update(globalLimit=(shared.data["total"] if shared else 0) + 25)
            self.assertIs(profile(db, user.id)["daily"], True)
            for _ in range(5):
                spend(db, user.id, 5)
            self.assertEqual(personal.data["total"], 17)
            with self.assertRaises(HTTPException) as full:
                spend(db, user.id, 1)
            self.assertEqual(full.exception.status_code, 429)
            user.update(aiEnabled=False)
            self.assertIs(profile(db, user.id)["daily"], False)
            with self.assertRaises(HTTPException) as denied:
                spend(db, user.id, 1)
            self.assertEqual(denied.exception.status_code, 403)
            user.update(aiEnabled=True)
            require_ai(db, user.id)

    def test_limits(self):
        for mode in ("replace", "transfer"):
            for secs in (4, 10.47, 15):
                q = cost(mode, secs)
                self.assertEqual(q["credits"], math.ceil(secs))
                self.assertEqual(q["feeFen"], 16 * math.ceil(secs))
            for sec in (3.99, 15.01):
                with self.assertRaises(HTTPException):
                    cost(mode, sec)
        with self.assertRaises(HTTPException):
            cost("lite", 5)

    def test_template_files(self):
        from app.main import character_templates, template_files

        originals = {}
        for role in ("frog", "egg", "dragon", "incomplete"):
            for angle, color in zip(
                ("front", "side", "back"), ("red", "green", "purple")
            ):
                if role == "incomplete" and angle == "back":
                    continue
                key = f"ui-{role}-{angle}"
                originals[key] = png(color)
                accept(
                    dict(
                        stableID=key,
                        ui=True,
                        title={"zh": role},
                        series={"label": {"zh": role}},
                    ),
                    originals[key],
                    "test",
                )
        catalog.reload()
        templates = character_templates()
        self.assertEqual([t["name"] for t in templates], ["frog", "egg"])
        keys = ["ui-frog-front", "ui-frog-side", "ui-frog-back"]
        self.assertEqual(templates[0]["views"], keys)
        with Session(engine, expire_on_commit=False) as db:
            user = Mock(owner="u")
            for invalid in (
                [],
                keys[:1] * 2,
                ["angry"],
                ["ui-dragon-front"],
                ["ui-incomplete-front"],
                ["ui-frog-side", "ui-egg-back"],
            ):
                with self.assertRaises(HTTPException):
                    template_files(invalid, db, user)
            files = template_files(keys, db, user)
            self.assertEqual(files, template_files(keys, db, user))
            for key in keys:
                self.assertEqual((PRIVATE / files[key]).read_bytes(), originals[key])
                self.assertEqual(locate(db, "u", files[key])["format"], "png")

    def test_multiple_views(self):
        with Session(engine, expire_on_commit=False) as db:
            service = JeekMind()
            j = Jobs(service)
            views = [
                put_bytes(db, "u", png(color), "upload").id
                for color in ("green", "purple")
            ]
            db.commit()
            with patch.object(service, "headers", return_value={}):
                for mode in ("h3", "replace", "transfer"):
                    if mode == "h3":
                        req = MotionRequest(
                            image="file-char",
                            reference_images=views,
                            prompt="点头",
                            seconds=5,
                            nonce=ident(),
                        )
                        q = j.motion(db, "u", req)
                        self.assertEqual(q, j.motion(db, "u", req))
                        with self.assertRaises(HTTPException):
                            j.motion(
                                db,
                                "u",
                                req.model_copy(
                                    update={"reference_images": views[::-1]}
                                ),
                            )
                    else:
                        q = j.prepare(
                            db, "u", {**self.params(mode), "reference_images": views}
                        )
                    self.assertTrue(set(views).issubset(q["refs"]))
                    self.assertEqual(len(q["hashes"]), len(q["refs"]))
                    self.assertEqual(
                        len(agdr.references(q["params"])), 3 if mode == "h3" else 6
                    )
                    with (
                        patch.object(
                            service,
                            "upload",
                            side_effect=lambda key, ext: "https://example.test/" + key,
                        ),
                        patch.object(
                            service, "request", return_value={"id": 42}
                        ) as send,
                    ):
                        service.submit(q["id"], q["params"])
                        payload = send.call_args.kwargs["json"]
                        self.assertEqual(
                            payload["image_urls"],
                            [
                                "https://example.test/" + k
                                for k in ["file-char", *views]
                            ],
                        )
                        self.assertEqual(payload["prompt"], q["instruction"])
                        self.assertIn("图片2至图片3", q["instruction"])
                        self.assertEqual(len(payload["video_urls"]), int(mode != "h3"))

    def test_invalid_views(self):
        with Session(engine, expire_on_commit=False) as db:
            other = put_bytes(db, "another", png("pink"), "upload")
            own_view = put_bytes(db, "u", png("orange"), "upload")
            db.commit()
            j = Jobs(Fake())
            args = dict(image="file-char", prompt="点头", seconds=5, nonce=ident())
            for invalid in [
                [other.id],
                ["file-char"],
                [own_view.id] * 2,
                ["file-clip"],
                ["file-missing"],
            ]:
                with self.assertRaises(HTTPException):
                    j.motion(db, "u", MotionRequest(**args, reference_images=invalid))
            with self.assertRaises(ValueError):
                MotionRequest(
                    **args, reference_images=["file-" + str(i) for i in range(9)]
                )
            with self.assertRaises(HTTPException):
                j.prepare(
                    db, "u", {**self.params("gif"), "reference_images": [own_view.id]}
                )
            q = j.motion(db, "u", MotionRequest(**args, reference_images=[own_view.id]))
            own_view.update(sha="changed")
            db.commit()
            with self.assertRaises(HTTPException):
                j.confirm(db, "u", q["id"], 5, True)

    def test_wire(self):
        service = JeekMind()
        j = Jobs(service)
        payloads = []

        def post(url, **kw):
            self.assertFalse(kw["follow_redirects"])
            if url.endswith("/upload"):
                self.assertTrue(kw["files"]["file"][1].read(1))
                data = {
                    "full_url": "https://oss.jeekmind.com/" + kw["files"]["file"][0]
                }
            elif url.endswith("/v1/videos"):
                payloads.append(kw["json"])
                data = {"id": 123}
            else:
                self.assertTrue(url.endswith("/workflow/getResult"))
                self.assertEqual(kw["json"], {"id": 123})
                data = result
            return httpx.Response(
                200,
                json={"status": 100, "data": data},
                request=httpx.Request("POST", url),
            )

        with (
            Session(engine, expire_on_commit=False) as db,
            patch.object(service, "headers", return_value={}),
            patch.object(httpx, "post", side_effect=post),
        ):
            for mode, word in [
                ("h3", "首帧"),
                ("replace", "替换"),
                ("transfer", "模仿"),
            ]:
                if mode == "h3":
                    q = j.motion(
                        db,
                        "u",
                        MotionRequest(
                            image="file-char", prompt="滚动", seconds=5, nonce=ident()
                        ),
                    )
                else:
                    params = self.params(mode)
                    if mode == "transfer":
                        params["prompt"] = "加快节奏"
                    q = j.prepare(db, "u", params)
                self.assertEqual(service.submit(q["id"], q["params"]), "123")
                payload = payloads[-1]
                self.assertEqual(payload["model"], "me-MiniMax-H3")
                self.assertEqual(payload["resolution"], "768p")
                self.assertEqual(payload["duration"], q["price"]["credits"])
                self.assertEqual(payload["prompt"], q["instruction"])
                self.assertIn(word, payload["prompt"])
                if mode == "transfer":
                    self.assertIn("加快节奏", payload["prompt"])
                self.assertEqual(len(payload["image_urls"]), 1)
                self.assertEqual(len(payload["video_urls"]), int(mode != "h3"))
            self.assertEqual(len(payloads), 3)
            for status, expected in [
                ("Running", "processing"),
                ("Fail", "failed"),
                ("Success", "ready"),
            ]:
                result = dict(
                    id=123,
                    status=status,
                    response_json='["https://oss.jeekmind.com/demo.mp4"]',
                    amount=-8,
                )
                response = service.query("123")
                self.assertEqual(response["status"], expected)
            self.assertTrue(service.trusted_result(response["video_url"]))
            result.update(id=999)
            with self.assertRaises(ValueError):
                service.query("123")
        with patch.object(
            service, "request", return_value={"full_url": "file:///invalid"}
        ):
            with self.assertRaises(Rejected):
                service.submit(q["id"], q["params"])

    def test_download_policy(self):
        valid = "https://oss.jeekmind.com/demo.mp4"
        self.assertTrue(JeekMind.trusted_result(valid))
        for url in (
            "http://oss.jeekmind.com/x",
            "https://oss.jeekmind.com.invalid/x",
            "https://test@oss.jeekmind.com/x",
            "https://127.0.0.1/test",
            "https://oss.jeekmind.com:123/x",
            None,
        ):
            self.assertFalse(JeekMind.trusted_result(url))
        with patch.object(httpx, "stream", side_effect=TimeoutError) as stream:
            with self.assertRaises(TimeoutError):
                JeekMind().take(valid, None, "u")
            self.assertNotIn("headers", stream.call_args.kwargs)
            self.assertFalse(stream.call_args.kwargs["follow_redirects"])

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
            self.assertEqual((q["price"]["credits"], q["price"]["feeFen"]), (5, 80))
            self.assertEqual(motion_cost(15)["credits"], 15)
            self.assertEqual(fake.posts, 0)
            with self.assertRaises(HTTPException):
                j.confirm(db, "u", q["id"], 5)
            with self.assertRaises(HTTPException):
                j.confirm(db, "u", q["id"], 6, True)
            with self.assertRaises(HTTPException):
                j.confirm(db, "restricted", q["id"], 5, True)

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
                    "amount": -5,
                    "video_url": "https://oss.jeekmind.com/test.mp4",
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
            q = j.prepare(db, "u", self.params("replace"))
            with self.assertRaises(HTTPException):
                j.confirm(db, "u", q["id"], 0)
            args = db, "u", q["id"], q["price"]["credits"], True
            key = j.confirm(*args)["id"]
            self.assertEqual(j.confirm(*args)["id"], key)
            with self.assertRaises(HTTPException):
                own(db, key, "another", "job")
            j.step(db, db.get(Row, key))
        with Session(engine, expire_on_commit=False) as db:
            r = db.get(Row, key)
            j = Jobs(fake)
            j.step(db, r)
            self.assertEqual(r.data["state"], "排队")
            self.assertEqual(r.data["details"], {})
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

    def test_guide(self):
        from app import guide

        q = guide.Question(page="gallery", question="怎样让图片动起来？", useAI=False)
        with (
            Session(engine) as db,
            patch.object(guide, "configured", return_value=True),
            patch.object(agdr, "complete") as complete,
        ):
            self.assertEqual(guide.reply(db, "guest-1", q)["actions"][0]["target"], "motion")
            q.useAI = True
            with self.assertRaises(HTTPException):
                guide.reply(db, "guest-1", q)
            add(db, "user", "no-guide", dict(aiEnabled=False), "no-guide")
            db.commit()
            with self.assertRaises(HTTPException) as denied:
                guide.reply(db, "no-guide", q)
            self.assertEqual(denied.exception.status_code, 403)
            complete.assert_not_called()
            complete.return_value = json.dumps(dict(answer="试试这些", actions=[
                dict(target="search", value="开心"), dict(target="confirm", value="bad")
            ]))
            result = guide.reply(db, "u", q)
            self.assertEqual(result["actions"], [dict(target="search", value="开心")])
            body = complete.call_args.args[0]
            self.assertEqual(body["model"], "gpt-6.3-astra")
            self.assertEqual(body["reasoning"], {"effort": "low"})
            self.assertFalse(body["store"])
            self.assertNotIn("input_image", json.dumps(body))
            complete.side_effect = TimeoutError("secret")
            with self.assertRaises(HTTPException) as failure:
                guide.reply(db, "u", q)
            self.assertNotIn("secret", failure.exception.detail)
            self.assertEqual(complete.call_count, 2)

    def test_polish(self):
        with (
            Session(engine, expire_on_commit=False) as db,
            patch.object(agdr, "configured", return_value=True),
            patch.object(agdr, "request", return_value="向右跳两次") as rewrite,
        ):
            j = Jobs(Fake())
            req = MotionRequest(
                image="file-char", seconds=5, prompt="跳两下", nonce=ident()
            )
            q = j.motion(db, "u", req)
            key = q["id"]
            with self.assertRaises(HTTPException):
                agdr.polish(db, "stranger", key, "visual")
            with self.assertRaises(HTTPException):
                agdr.polish(db, "u", key, "other")
            rewrite.assert_not_called()
            out = agdr.polish(db, "u", key, "visual")
            self.assertEqual(agdr.polish(db, "u", key, "visual"), out)
            self.assertEqual(rewrite.call_count, 1)
            self.assertEqual(len(rewrite.call_args.args[1]), 1)
            with self.assertRaises(HTTPException):
                j.confirm(db, "u", key, 5, True, "篡改文本")
            job = j.confirm(db, "u", key, 5, True, out["prompt"])
            self.assertEqual(job["params"]["prompt"], req.prompt)
            self.assertEqual(job["instruction"], out["instruction"])
            with self.assertRaises(HTTPException):
                agdr.polish(db, "u", key, "visual")
            rewrite.side_effect = TimeoutError()
            key2 = j.motion(db, "u", req.model_copy(update=dict(nonce=ident())))["id"]
            self.assertIsNone(agdr.polish(db, "u", key2, "text"))
            self.assertFalse(rewrite.call_args.args[1])
            with self.assertRaises(HTTPException):
                agdr.polish(db, "u", key2, "text")
            self.assertEqual(rewrite.call_count, 2)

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
                data = dict(params=self.params("transfer"), state="等待上传")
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
