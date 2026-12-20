import threading, json, re, math, time, os
from urllib.parse import urlparse, parse_qs, unquote
from pydantic import BaseModel, Field, ConfigDict
from typing import Literal
import httpx
from .media import *

MODES = {
    "remix": (0.5, 600, 1, "Remix · 跟着动作跳"),
    "lite": (4, 16, 2, "Remake Lite · 保留场景"),
    "planner": (4, 16, 5, "Remake Planner · 关键帧规划"),
    "agent": (5, 60, 10, "Remake Agent · 复杂指令"),
}

# Viggle H3 first-frame mode, https://docs.viggle.ai/v1/video/first-frame-to-video
# Keep this separate from the driving-video models and their tariff.
MOTION = dict(
    provider="Viggle H3",
    seconds=[5, 8, 10, 15],
    resolution="768p",
    quality="high",
    enhance=False,
    rate=1,
    edge=480,
    fps=12,
    maxBytes=20 * 1048576,
)


class MotionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    image: str = Field(pattern=r"^file-[\w-]{1,90}$")
    prompt: str = Field(min_length=1, max_length=500)
    seconds: int = Field(strict=True)
    nonce: str = Field(pattern=r"^[a-zA-Z0-9_-]{16,80}$")


def motion_cost(seconds):
    check(seconds in MOTION["seconds"], "请选择支持的动画时长")
    credits = seconds * MOTION["rate"]
    return dict(
        credits=credits,
        usd=round(credits * 0.01, 2),
        seconds=seconds,
        provider=MOTION["provider"],
        rate=MOTION["rate"],
        resolution=MOTION["resolution"],
        enhance=MOTION["enhance"],
        quality=MOTION["quality"],
        label="首帧动画",
        actual=None,
    )


def aspect_ratio(info):
    ratio = info["width"] / info["height"]
    ratios = [(1, 1), (4, 3), (3, 4), (16, 9), (9, 16), (21, 9)]
    w, h = min(ratios, key=lambda r: abs(math.log(ratio * r[1] / r[0])))
    return f"{w}:{h}"


class Params(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    mode: Literal["remix", "lite", "planner", "agent", "gif", "mp4"]
    video: str = Field(max_length=96)
    character: str = ""
    overlay: str = ""
    prompt: str = Field(max_length=800, default="")
    start: float
    end: float
    crop: tuple[float, float, float, float] = (0, 0, 1, 1)
    edge: int = 360
    fps: int = 12
    loop: bool = True
    target: float = Field(ge=0, le=100, default=0)
    nonce: str = Field(pattern=r"^[a-zA-Z0-9_-]{16,80}$")


def cost(mode, seconds):
    check(mode in MODES, "无可核实价格")
    low, high, price, label = MODES[mode]
    check(low <= seconds <= high, f"{label} 需要 {low} 到 {high} 秒")
    credits = (
        round(max(0.5, seconds), 3) if mode == "remix" else math.ceil(seconds) * price
    )
    return dict(
        credits=credits,
        usd=round(credits * 0.01, 6),
        label=label,
        seconds=seconds,
        rate=price,
        provider="Viggle",
        actual=None,
    )


class Viggle:
    root = "https://apis.viggle.ai/v1"
    # Verified on a ready /videos response. Other R2 tenants are not trusted.
    outputs_host = "a7d13804b8441958c1e2c5d2dad9b649.r2.cloudflarestorage.com"

    def headers(self):
        try:
            key = secret("VIGGLE_API_KEY")
        except PermissionError:
            raise HTTPException(503, "Viggle 私密配置权限不符")
        check(key, "未配置 Viggle 密钥", 503)
        return {"Authorization": "Bearer " + key}

    def submit(self, id, p):
        if p["mode"] == "h3":
            with (PRIVATE / p["image"]).open("rb") as frame:
                r = httpx.post(
                    self.root + "/videos",
                    data={
                        "prompt": p["prompt"],
                        "quality": p["quality"],
                        "duration_s": str(p["seconds"]),
                        "resolution": p["resolution"],
                        "enhance": "false",
                        "aspect_ratio": p["aspect_ratio"],
                    },
                    files={
                        "first_frame_image": (
                            "first." + p["ext"],
                            frame,
                            "image/" + p["ext"],
                        )
                    },
                    headers={**self.headers(), "X-Request-Id": id},
                    timeout=120,
                )
                key = r.raise_for_status().json()["id"]
                if not re.fullmatch(r"vid_[\w-]{1,116}", key):
                    raise ValueError()
                return key
        remix = p["mode"] == "remix"
        data = {"background_mode": "original"} if remix else {"enhance_mode": p["mode"]}
        if p["mode"] == "agent" and p["prompt"]:
            data["prompt"] = p["prompt"]
        with (
            (PRIVATE / p["clip"]).open("rb") as v,
            (PRIVATE / p["character"]).open("rb") as c,
        ):
            files = {
                "image" if remix else "character_image": (
                    "character." + p["ext"],
                    c,
                    "image/" + p["ext"],
                ),
                "motion_video" if remix else "driving_video": (
                    "clip.mp4",
                    v,
                    "video/mp4",
                ),
            }
            r = httpx.post(
                self.root + ("/renders" if remix else "/videos"),
                data=data,
                files=files,
                headers={**self.headers(), "X-Request-Id": id},
                timeout=120,
            )
            r.raise_for_status()
            key = r.json()["id"]
            if not re.fullmatch(r"[\w-]{3,120}", key):
                raise ValueError()
            return key

    def query(self, key):
        return (
            httpx.get(self.root + "/videos/" + key, headers=self.headers(), timeout=18)
            .raise_for_status()
            .json()
        )

    @classmethod
    def trusted_result(cls, url):
        if not isinstance(url, str) or "\\" in url or any(c.isspace() for c in url):
            return False
        try:
            u = urlparse(url)
            if (
                u.scheme != "https"
                or u.port not in (None, 443)
                or u.username is not None
                or u.fragment
            ):
                return False
        except ValueError:
            return False
        host = u.hostname or ""
        if re.fullmatch(r"[a-z0-9.-]+\.viggle\.ai", host):
            return True
        if host != cls.outputs_host:
            return False
        path = unquote(u.path)
        query = parse_qs(u.query)
        return (
            path.startswith("/outputs/")
            and path.lower().endswith(".mp4")
            and ".." not in path.split("/")
            and "\\" not in path
            and bool(query.get("X-Amz-Signature"))
        )

    def take(self, url, db, owner):
        check(self.trusted_result(url), "结果域名或文件路径待核验")
        path = TMP / ident()
        with quota.reserve(106000000):
            try:
                with httpx.stream("GET", url, timeout=60, follow_redirects=False) as r:
                    r.raise_for_status()
                    quota.stream(path, r.iter_bytes(65536), 104857600)
                row = put(db, owner, path, True, "viggle")
                check(row.data["format"] == "mp4", "服务商返回格式异常")
                return row
            finally:
                path.unlink(missing_ok=True)


class Jobs:
    def __init__(self, provider=None):
        self.provider = provider or Viggle()

    def motion(self, db, user, request):
        check(
            account(db, user).data.get("daily", 0) > 0,
            "该账号尚未开通 AI 动作，请联系机主授权，或使用免费特效",
            403,
        )
        self.provider.headers()
        key = "quote-" + hid("h3:" + user + request.nonce)
        image = locate(db, user, request.image)
        check(
            image.get("origin") == "upload"
            and image["format"] in ("jpeg", "png", "webp")
            and image.get("frames") == 1
            and image["bytes"] <= MOTION["maxBytes"],
            "请使用单张 PNG、JPG 或 WebP 静态图片，最大 20 MiB",
        )
        price = motion_cost(request.seconds)
        check(bool(request.prompt.strip()), "请先描述动作")
        params = dict(
            **request.model_dump(),
            mode="h3",
            ext=image["format"],
            aspect_ratio=aspect_ratio(image),
            quality=price["quality"],
            resolution=price["resolution"],
            edge=MOTION["edge"],
            fps=MOTION["fps"],
        )
        old = db.get(Row, key)
        if old:
            check(
                old.owner == user and old.data["params"] == params,
                "请求号已被使用",
                409,
            )
            return old.public()
        data = dict(
            params=params,
            price=price,
            refs=[request.image],
            hashes=[image["sha"]],
            state="待确认",
            created=now(),
            next=0,
        )
        row = add(db, "quote", user, data, key)
        db.commit()
        return row.public()

    def prepare(self, db, user, p):
        mode = p["mode"]
        paid = mode in MODES
        key = ("quote-" if paid else "job-") + hid(user + p["nonce"])
        old = db.get(Row, key)
        if old:
            return old.public()
        info = Encode().validate(db, user, p)
        refs = [p["video"]]
        price = {}
        if p["overlay"]:
            locate(db, user, p["overlay"])
            refs.append(p["overlay"])
        if paid:
            check(
                account(db, user).data.get("daily", 0) > 0,
                "无共享额度，请先由服务器所有者授权",
                403,
            )
            self.provider.headers()
            check(not p["overlay"] and (mode == "agent" or not p["prompt"]))
            cost(mode, round(p["end"] - p["start"], 3))
            char = locate(db, user, p["character"])
            check(
                char["origin"] == "upload"
                and char["format"] in ("webp", "png", "jpeg")
                and char["bytes"] <= 20971520
                and char["frames"] == 1,
                "请上传有使用权的单张角色图，最大 20 MiB",
            )
            check(info["origin"] == "upload", "请使用您自行上传的原片")
            clip = Encode().run(db, user, p, True)
            check(
                min(clip.data["width"], clip.data["height"]) >= 64
                and clip.data["format"] == "mp4",
                "片段过小",
            )
            price = cost(mode, clip.data["ms"] / 1000)
            p.update(clip=clip.id, ext=char["format"])
            refs.extend([p["character"], clip.id])
        data = dict(
            params=p,
            refs=refs,
            hashes=[locate(db, user, i)["sha"] for i in refs],
            price=price,
            state="待确认" if paid else "排队",
            created=now(),
            next=0,
        )
        row = add(db, "quote" if paid else "job", user, data, key)
        db.commit()
        return row.public()

    def confirm(self, db, user, key, credits, rights=False):
        q = db.get(Row, key, with_for_update=True)
        check(q and q.kind == "quote" and q.owner == user, "预估不存在或无权访问", 404)
        job = "job-" + key[6:]
        r = db.get(Row, job)
        if r:
            return own(db, job, user, "job").public()
        check(not q.data.get("confirmed"), "这次生成已确认过，请查看创作历史", 409)
        check(q.ts >= now() - 900, "确认已过期，请重新预估")
        price = q.data["price"]
        params = q.data["params"]
        if params["mode"] == "h3":
            check(rights is True, "请先确认图片使用权及向 Viggle 上传的许可")
            check(
                locate(db, user, params["image"])["sha"] == q.data["hashes"][0],
                "首帧已变更，请重新选择",
            )
            expected = motion_cost(params["seconds"])
        else:
            expected = cost(params["mode"], price["seconds"])
        check(
            price == expected and credits == price["credits"],
            "费率已变更，请重新确认",
        )
        spend(db, user, credits)
        q.update(confirmed=now())
        r = add(
            db,
            "job",
            user,
            {**q.data, "state": "等待上传", "created": now(), "rights": rights is True},
            job,
        )
        db.commit()
        return r.public()

    def step(self, db, r):
        d = r.data
        p = d["params"]

        def save(state, **kw):
            r.update(state=state, **kw)
            db.commit()

        def done(row):
            save(
                "完成",
                result=row.id,
                resultInfo=row.data,
                refs=[*d["refs"], row.id],
                error="",
            )

        state = d["state"]
        if state in ["完成", "失败", "待恢复", "提交状态未知", "转码待重试"]:
            return
        if p["mode"] == "h3" and d.get("mp4"):
            # MP4 and refs are committed before entering the local codec. No POST on restart.
            try:
                convert = dict(
                    mode="gif",
                    video=d["mp4"],
                    start=0,
                    end=d["mp4Info"]["ms"] / 1000,
                    crop=(0, 0, 1, 1),
                    fps=p["fps"],
                    edge=p["edge"],
                    loop=True,
                )
                return done(Encode().run(db, r.owner, convert))
            except Exception:
                db.rollback()
                return save(
                    "转码待重试", error="原视频已保留，可免费重试转 GIF 或下载 MP4"
                )
        if state == "等待上传":
            save("上传中")
            try:
                key = self.provider.submit(r.id, p)
            except Exception as e:
                code = (
                    e.response.status_code
                    if isinstance(e, httpx.HTTPStatusError)
                    else 0
                )
                if code in (400, 401, 402, 403, 413, 422, 429):
                    return save(
                        "失败",
                        error={
                            402: "余额不足",
                            401: "密钥被拒绝",
                            429: "服务商限流",
                        }.get(code, "请求被拒绝 " + str(code)),
                    )
                return save(
                    "提交状态未知", error="请联系服务商核实请求号，系统不会重发"
                )
            return save("已受理", remote=key, next=now() + 5)
        if state == "上传中":
            return save("提交状态未知", error="提交中断，禁止自动重发")
        if not d.get("remote"):
            save("正在转码")
            try:
                return done(Encode().run(db, r.owner, p))
            except Exception as e:
                db.rollback()
                return save(
                    "失败",
                    error=e.detail
                    if isinstance(e, HTTPException)
                    else "转码中断，请缩短片段重试",
                )
        tries = d.get("tries", 0)

        def retry(reason):
            wait = min(300, 5 * 2 ** min(tries, 6))
            save(
                "待恢复" if tries >= 6 else state,
                tries=tries + 1,
                next=now() + wait,
                error=reason,
            )

        if now() - d.get("resumed", d["created"]) > 7200:
            return save("待恢复", error="查询已超时，可继续查询")
        try:
            m = self.provider.query(d["remote"])
        except Exception:
            return retry("查询失败或限流，稍后再查")
        if not isinstance(m, dict):
            return retry("服务商响应暂不可用")
        status = m.get("status")
        details = {
            k: v
            for k, v in m.items()
            if k in ["queue_position", "estimated_wait_seconds", "progress", "stage"]
            and isinstance(v, (str, int, float))
        }
        if status in ("failed", "cancelled"):
            error = m.get("error")
            low = (
                isinstance(error, dict) and error.get("code") == "INSUFFICIENT_CREDITS"
            )
            return save(
                "失败",
                error="Viggle 积分不足" if low else "服务商已取消或生成失败",
                last=now(),
            )
        if status == "ready":
            price = dict(d.get("price", {}))
            used = m.get("credits_used")
            if type(used) in (int, float) and 0 <= used < 1000000:
                price["actual"] = used
            save(
                "取回视频",
                last=now(),
                details={},
                price=price,
                error="",
                readyAt=d.get("readyAt", now()),
            )
            try:
                row = self.provider.take(m["video_url"], db, r.owner)
                if p["mode"] == "h3":
                    return save(
                        "正在转码",
                        mp4=row.id,
                        mp4Info=row.data,
                        error="",
                        refs=[*d["refs"], row.id],
                        next=0,
                    )
                return done(row)
            except Exception as exc:
                db.rollback()
                state = "取回视频"
                if (
                    isinstance(exc, HTTPException)
                    and exc.detail == "结果域名或文件路径待核验"
                ):
                    return save(
                        "待恢复",
                        error="视频已生成，但下载地址待机主核验。请勿重新付费。",
                    )
                return retry("视频已生成，下载中断，仅重试取回，不会再次计费")
        save(
            "排队" if status in ("queued", "pending") else "生成中",
            last=now(),
            next=now() + 5,
            tries=0,
            details=details,
            error="",
        )

    def work(self):
        with lock(DATA / "worker.lock"):
            last = 0
            while True:
                try:
                    if now() - last > 3600:
                        clean()
                        last = now()
                    with Session(engine, expire_on_commit=False) as db:
                        pending = [
                            r
                            for r in items(db, "job")
                            if r.data["state"]
                            not in (
                                "完成",
                                "失败",
                                "待恢复",
                                "提交状态未知",
                                "转码待重试",
                            )
                            and r.data["next"] <= now()
                        ]
                        if pending:
                            self.step(db, min(pending, key=lambda r: r.ts))
                except Exception as e:
                    print("worker", type(e).__name__, flush=True)
                time.sleep(1)


jobs = Jobs()
