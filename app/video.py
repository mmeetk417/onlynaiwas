from abc import ABC, abstractmethod
import threading, re, math, time
from pydantic import BaseModel, Field, ConfigDict
from typing import Annotated, Literal, Protocol
import httpx
from .media import *
from .jeekmind import JeekMind, Rejected, MODEL, MODES, MOTION, cost, instruction


FileId = Annotated[str, Field(pattern=r"^file-[\w-]{1,90}$")]


class ReferenceInput(BaseModel):
    reference_images: list[FileId] = Field(
        default_factory=list, max_length=MOTION["maxReferences"]
    )


def character_images(db, user, primary, extra):
    images = [locate(db, user, key) for key in [primary, *extra]]
    for image in images:
        check(
            image.get("origin") == "upload"
            and image["format"] in ("jpeg", "png", "webp")
            and image.get("frames") == 1
            and image["bytes"] <= MOTION["maxBytes"],
            "主图和参考图都需要使用 PNG、JPG 或 WebP 静态图，每张最大 20 MiB",
        )
    check(
        len({img["sha"] for img in images}) == len(images), "请移除重复的主图或参考图"
    )
    return images


class MotionRequest(ReferenceInput):
    model_config = ConfigDict(extra="forbid")
    image: FileId
    prompt: str = Field(min_length=1, max_length=500)
    seconds: int = Field(strict=True)
    nonce: str = Field(pattern=r"^[a-zA-Z0-9_-]{16,80}$")


def motion_cost(seconds):
    return cost("h3", seconds)


def aspect_ratio(info):
    ratio = info["width"] / info["height"]
    ratios = [(1, 1), (4, 3), (3, 4), (16, 9), (9, 16), (21, 9)]
    w, h = min(ratios, key=lambda r: abs(math.log(ratio * r[1] / r[0])))
    return f"{w}:{h}"


class Params(ReferenceInput):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    mode: Literal["replace", "transfer", "gif", "mp4"]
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


class GenerationProvider(Protocol):
    """Structural contract shared by the remote client and isolated test providers."""

    def headers(self) -> dict: ...
    def submit(self, id: str, p: dict) -> str: ...
    def query(self, key: str) -> dict: ...
    def take(self, url: str, db: Session, owner: str) -> Row: ...


class JobStep(ABC):
    """One transition per worker tick. Never retain a database row between ticks."""

    def __init__(self, db, row, provider, encoder):
        self.db = db
        self.row = row
        self.provider = provider
        self.encoder = encoder

    def save(self, state, **kw):
        self.row.update(state=state, **kw)
        self.db.commit()

    def done(self, row):
        self.save(
            "完成",
            result=row.id,
            resultInfo=row.data,
            refs=[*self.row.data["refs"], row.id],
            error="",
        )

    @abstractmethod
    def execute(self):
        """Advance the selected job without repeating a previous submission."""


class GifStep(JobStep):
    def execute(self):
        db, r = self.db, self.row
        d = r.data
        p = d["params"]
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
            return self.done(self.encoder.run(db, r.owner, convert))
        except Exception:
            db.rollback()
            return self.save(
                "转码待重试", error="原视频已保留，可免费重试转 GIF 或下载 MP4"
            )


class SubmitStep(JobStep):
    def execute(self):
        r = self.row
        d = r.data
        p = d["params"]
        self.save("上传中")
        try:
            payload = (
                {**p, "instruction": d["instruction"]} if "instruction" in d else p
            )
            key = self.provider.submit(r.id, payload)
        except Rejected as e:
            return self.save("失败", error=str(e))
        except Exception as e:
            code = (
                e.response.status_code
                if isinstance(e, httpx.HTTPStatusError)
                else 0
            )
            if code in (400, 401, 402, 403, 413, 422, 429):
                return self.save(
                    "失败",
                    error={
                        402: "余额不足",
                        401: "密钥被拒绝",
                        429: "服务商限流",
                    }.get(code, "请求被拒绝 " + str(code)),
                )
            return self.save(
                "提交状态未知", error="请联系服务商核实请求号，系统不会重发"
            )
        return self.save("已受理", remote=key, next=now() + 5)


class EncodeStep(JobStep):
    def execute(self):
        db, r = self.db, self.row
        p = r.data["params"]
        self.save("正在转码")
        try:
            return self.done(self.encoder.run(db, r.owner, p))
        except Exception as e:
            db.rollback()
            return self.save(
                "失败",
                error=e.detail
                if isinstance(e, HTTPException)
                else "转码中断，请缩短片段重试",
            )


class PollStep(JobStep):
    def execute(self):
        db, r = self.db, self.row
        d = r.data
        p = d["params"]
        state = d["state"]
        tries = d.get("tries", 0)

        def retry(reason):
            wait = min(300, 5 * 2 ** min(tries, 6))
            self.save(
                "待恢复" if tries >= 6 else state,
                tries=tries + 1,
                next=now() + wait,
                error=reason,
            )

        if now() - d.get("resumed", d["created"]) > 7200:
            return self.save("待恢复", error="查询已超时，可继续查询")
        try:
            m = self.provider.query(d["remote"])
        except Exception:
            return retry("查询失败或限流，稍后再查")
        if not isinstance(m, dict):
            return retry("服务商响应暂不可用")
        status = m.get("status")
        if status in ("failed", "cancelled"):
            return self.save("失败", error="技灵未完成生成，请检查素材和描述", last=now())
        if status == "ready":
            price = dict(d.get("price", {}))
            used = m.get("amount")
            if type(used) in (int, float) and abs(used) < 1000000:
                price["actual"] = abs(used)
                price["amount"] = used
            self.save(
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
                    return self.save(
                        "正在转码",
                        mp4=row.id,
                        mp4Info=row.data,
                        error="",
                        refs=[*d["refs"], row.id],
                        next=0,
                    )
                return self.done(row)
            except Exception as exc:
                db.rollback()
                state = "取回视频"
                if (
                    isinstance(exc, HTTPException)
                    and exc.detail == "结果域名或文件路径待核验"
                ):
                    return self.save(
                        "待恢复",
                        error="视频已生成，但下载地址待机主核验。请勿重新付费。",
                    )
                return retry("视频已生成，下载中断，仅重试取回，不会再次计费")
        self.save(
            "排队" if status in ("queued", "pending") else "生成中",
            last=now(),
            next=now() + 5,
            tries=0,
            details={},
            error="",
        )


class Jobs:
    def __init__(self, provider: GenerationProvider | None = None, encoder: Encode | None = None):
        self.encoder = encoder or Encode()
        self.provider: GenerationProvider = provider or JeekMind()

    def motion(self, db, user, request):
        require_ai(db, user)
        self.provider.headers()
        key = "quote-" + hid(MODEL + ":h3:" + user + request.nonce)
        images = character_images(db, user, request.image, request.reference_images)
        image = images[0]
        price = motion_cost(request.seconds)
        check(bool(request.prompt.strip()), "请先描述动作")
        params = dict(
            **request.model_dump(),
            mode="h3",
            ext=image["format"],
            reference_exts=[i["format"] for i in images[1:]],
            aspect_ratio=aspect_ratio(image),
            model=MODEL,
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
            instruction=instruction("h3", request.prompt, request.reference_images),
            price=price,
            refs=[request.image, *request.reference_images],
            hashes=[i["sha"] for i in images],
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
        extra = p.get("reference_images", [])
        check(paid or not extra, "本地裁剪无需角色参考图")
        key = ("quote-" if paid else "job-") + hid(
            (MODEL + ":" + mode if paid else "") + user + p["nonce"]
        )
        old = db.get(Row, key)
        if old:
            check(
                old.owner == user
                and all(
                    old.data["params"].get(k) == v for k, v in p.items() if k != "crop"
                )
                and list(old.data["params"]["crop"]) == list(p["crop"]),
                "请求号已使用",
                409,
            )
            return old.public()
        info = self.encoder.validate(db, user, p)
        refs = [p["video"]]
        price = {}
        if p["overlay"]:
            locate(db, user, p["overlay"])
            refs.append(p["overlay"])
        if paid:
            require_ai(db, user)
            self.provider.headers()
            check(not p["overlay"])
            cost(mode, round(p["end"] - p["start"], 3))
            images = character_images(db, user, p["character"], extra)
            char = images[0]
            check(info["origin"] == "upload", "请使用您自行上传的原片")
            clip = self.encoder.run(db, user, p, True)
            check(
                min(clip.data["width"], clip.data["height"]) >= 64
                and clip.data["format"] == "mp4",
                "片段过小",
            )
            price = cost(mode, clip.data["ms"] / 1000)
            p.update(
                clip=clip.id,
                ext=char["format"],
                reference_exts=[i["format"] for i in images[1:]],
                model=MODEL,
                seconds=price["seconds"],
                clipSeconds=clip.data["ms"] / 1000,
                aspect_ratio=aspect_ratio(clip.data if mode == "replace" else char),
                resolution=price["resolution"],
            )
            refs.extend([p["character"], *extra, clip.id])
        data = dict(
            params=p,
            instruction=instruction(mode, p["prompt"], extra) if paid else "",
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

    def confirm(self, db, user, key, credits, rights=False, polished=None):
        q = db.get(Row, key, with_for_update=True, populate_existing=True)
        check(
            q and q.kind == "quote" and q.owner == user, "生成请求不存在或无权访问", 404
        )
        job = "job-" + key[6:]
        r = db.get(Row, job)
        if r:
            return own(db, job, user, "job").public()
        check(not q.data.get("confirmed"), "这次生成已确认过，请查看创作历史", 409)
        check(q.data["created"] >= now() - 900, "确认已过期，请重新提交")
        price = q.data["price"]
        params = q.data["params"]
        check(
            params.get("model") == MODEL and price.get("model") == MODEL,
            "生成设置已更新，请刷新后重新提交",
            409,
        )
        check(rights is True, "请先确认有权使用素材并同意上传")
        check(
            q.data["hashes"] == [locate(db, user, k)["sha"] for k in q.data["refs"]],
            "素材已变更，请重新选择",
        )
        extra = params.get("reference_images", [])
        check(
            instruction(params["mode"], params["prompt"], extra)
            == q.data["instruction"],
            "生成指令已变化，请重新确认",
        )
        chosen = q.data["instruction"]
        if polished is not None:
            suggestion = q.data.get("suggestion")
            check(
                suggestion
                and polished == suggestion["prompt"]
                and instruction(params["mode"], polished, extra)
                == suggestion["instruction"],
                "润色内容已变化，请重新确认",
                409,
            )
            chosen = suggestion["instruction"]
        expected = cost(params["mode"], params["seconds"])
        check(
            price == expected and credits == price["credits"],
            "生成设置已变更，请重新确认",
        )
        spend(db, user, credits)
        q.update(confirmed=now())
        r = add(
            db,
            "job",
            user,
            {
                **q.data,
                "state": "等待上传",
                "created": now(),
                "rights": rights is True,
                "instruction": chosen,
                "usedPolish": polished is not None,
            },
            job,
        )
        db.commit()
        return r.public()

    stopped = frozenset(("完成", "失败", "待恢复", "提交状态未知", "转码待重试"))

    def step(self, db, r):
        data = r.data
        state = data["state"]
        params = data["params"]
        if state in self.stopped:
            return
        if params["mode"] == "h3" and data.get("mp4"):
            action = GifStep
        elif data.get("price", {}).get("provider") and params.get("model") != MODEL:
            r.update(state="待恢复", error="旧服务任务不会转交新服务商或重新提交")
            db.commit()
            return
        elif state == "等待上传":
            action = SubmitStep
        elif state == "上传中":
            r.update(state="提交状态未知", error="提交中断，禁止自动重发")
            db.commit()
            return
        else:
            action = PollStep if data.get("remote") else EncodeStep
        return action(db, r, self.provider, self.encoder).execute()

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
                            if r.data["state"] not in self.stopped
                            and r.data["next"] <= now()
                        ]
                        if pending:
                            self.step(db, min(pending, key=lambda r: r.ts))
                except Exception as e:
                    print("worker", type(e).__name__, flush=True)
                time.sleep(1)


jobs = Jobs()
