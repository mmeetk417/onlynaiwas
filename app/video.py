import threading, json, re, math, time, os
from urllib.parse import urlparse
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

    def headers(self):
        try:
            key = secret("VIGGLE_API_KEY")
        except PermissionError:
            raise HTTPException(503, "Viggle 私密配置权限不符")
        check(key, "未配置 Viggle 密钥", 503)
        return {"Authorization": "Bearer " + key}

    def submit(self, id, p):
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

    def take(self, url, db, owner):
        u = urlparse(url)
        check(
            u.scheme == "https"
            and u.port in (None, 443)
            and not u.username
            and (u.hostname or "").endswith(".viggle.ai"),
            "结果域名待核验",
        )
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

    def confirm(self, db, user, key, credits):
        q = own(db, key, user, "quote")
        job = "job-" + key[6:]
        r = db.get(Row, job)
        if r:
            return own(db, job, user, "job").public()
        check(q.ts >= now() - 900, "确认已过期，请重新预估")
        price = q.data["price"]
        check(
            price == cost(q.data["params"]["mode"], price["seconds"])
            and credits == price["credits"],
            "费率已变更，请重新确认",
        )
        spend(db, user, credits)
        r = add(db, "job", user, {**q.data, "state": "等待上传", "created": now()}, job)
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
        if state in ["完成", "失败", "待恢复", "提交状态未知"]:
            return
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
            return save("失败", error="服务商已取消或生成失败", last=now())
        if status == "ready":
            save("取回视频", last=now())
            try:
                return done(self.provider.take(m["video_url"], db, r.owner))
            except Exception:
                db.rollback()
                state = "取回视频"
                return retry("取回失败，仅重新查询结果并下载")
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
                            not in ("完成", "失败", "待恢复", "提交状态未知")
                            and r.data["next"] <= now()
                        ]
                        if pending:
                            self.step(db, min(pending, key=lambda r: r.ts))
                except Exception as e:
                    print("worker", type(e).__name__, flush=True)
                time.sleep(1)


jobs = Jobs()
