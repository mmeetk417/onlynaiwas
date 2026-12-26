"""JeekMind OpenAPI. Only the fixed MiniMax-H3 route can create paid jobs."""

import json
import math
from urllib.parse import urlsplit
import httpx
from .media import PRIVATE, TMP, quota, ident, put, check, secret, HTTPException

MODEL = "me-MiniMax-H3"
LABELS = {"h3": "图片动起来", "replace": "视频换人", "transfer": "动作跟拍"}
# https://www.jeekmind.com/price/ MiniMax-H3 768P, CNY fen per output second.
MOTION = dict(
    provider="技灵",
    model=MODEL,
    seconds=[5, 8, 10, 15],
    resolution="768p",
    rateFen=16,
    edge=480,
    fps=12,
    maxBytes=20 * 1048576,
    maxReferences=8,  # Nine image_urls including the main image.
)
MODES = {
    k: dict(label=LABELS[k], minimum=4, maximum=15) for k in ("replace", "transfer")
}


def cost(mode, seconds):
    check(mode in LABELS and MOTION["rateFen"] > 0, "生成服务暂不可用")
    if mode == "h3":
        check(seconds in MOTION["seconds"], "请选择支持的动画时长")
    else:
        check(
            MODES[mode]["minimum"] <= seconds <= MODES[mode]["maximum"],
            "请选择 4 到 15 秒的参考片段",
        )
    duration = math.ceil(seconds)
    return dict(
        provider=MOTION["provider"],
        model=MODEL,
        label=LABELS[mode],
        seconds=duration,
        resolution=MOTION["resolution"],
        rateFen=MOTION["rateFen"],
        feeFen=duration * MOTION["rateFen"],
        credits=duration,
        actual=None,
    )


def instruction(mode, prompt, references=()):
    base = {
        "h3": "以图片1作为首帧，保持角色外形、画风和场景一致，按下述描述自然运动，适合循环播放。",
        "replace": "只把视频1中的目标人物替换成图片1中的角色。未指定时替换画面中最主要的一人。保留原片的背景、运镜、光影、遮挡和其他人，保持角色外形一致。",
        "transfer": "让图片1中的角色模仿视频1中主角的动作和表情。保留图片角色的身份、比例、画风与环境，不复制视频人物的脸、衣着和背景。",
    }[mode]
    if mode in MODES:
        base += (
            "除用户明确要求的改动外，动作和表情以视频1的连续画面为准。"
            "沿用原片的运动轨迹、重心转移、快慢变化和自然停顿，保留动作之间的过渡。"
        )
    if references:
        views = "图片2" if len(references) == 1 else f"图片2至图片{len(references) + 1}"
        base += (
            f"{views}仅补充图片1中同一角色的外形细节，不是新角色、分镜或尾帧。"
            "全程保持脸型、五官相对位置、轮廓、头身比例、配色和材质一致，转身或遮挡后仍保持同一形象。"
            "忽略补充图的背景、动作和文字，外观有冲突时以图片1为准。"
        )
    return base + (("\n" + prompt.strip()) if prompt.strip() else "")


class Rejected(Exception):
    """Known failure before acceptance, never expose raw provider messages."""


def media_url(url):
    if not isinstance(url, str) or "\\" in url or any(c.isspace() for c in url):
        return False
    try:
        u = urlsplit(url)
        return (
            u.scheme == "https"
            and u.port in (None, 443)
            and u.username is None
            and bool(u.hostname)
            and not u.fragment
        )
    except ValueError:
        return False


def result_url(data):
    x = data.get("temporary_url") or data.get("response_json")
    if isinstance(x, str) and not x.startswith("https://"):
        try:
            x = json.loads(x)
        except ValueError:
            return None
    if isinstance(x, list):
        x = x[0] if x else None
    if isinstance(x, dict):
        x = x.get("url") or x.get("video_url") or x.get("temporary_url")
    return x if media_url(x) else None


class JeekMind:
    root = "https://open251124.ai.jko.cc"
    # Explicit trust list only. No credentials or redirects when downloading.
    result_hosts = frozenset(
        {
            "oss.jeekmind.com",
            "ark-acg-beijing.tos-cn-beijing.volces.com",
            "video-cdn.minimax.chat",
            "video-cdn.minimaxi.com",
            "video-cdn.minimax.io",
        }
    )

    def headers(self):
        try:
            key = secret("JEEKMIND_API_KEY")
        except PermissionError:
            raise HTTPException(503, "生成服务配置异常，请联系管理员")
        check(key, "生成服务暂未开通，请联系管理员", 503)
        return {"Authorization": "Bearer " + key}

    def request(self, path, **kw):
        r = httpx.post(
            self.root + path,
            headers=self.headers(),
            follow_redirects=False,
            timeout=20 if path == "/workflow/getResult" else 120,
            **kw,
        )
        r.raise_for_status()
        body = r.json()
        if body.get("status") != 100:
            if not isinstance(body.get("status"), int):
                raise ValueError("unknown response")
            msg = str(body.get("message", ""))
            for words, reason in [
                (("不足", "余额"), "技灵算力不足"),
                (("限流", "频繁"), "技灵限流"),
                (("密钥", "签名", "认证", "token"), "技灵鉴权失败"),
                (
                    ("时长", "尺寸", "格式", "分辨率"),
                    "技灵拒绝了媒体规格，请检查片段和图片",
                ),
                (("审核", "违规"), "素材或描述未通过技灵审核"),
            ]:
                if any(w in msg.lower() for w in words):
                    raise Rejected(reason)
            raise Rejected("技灵未接受请求，状态码 " + str(body["status"]))
        if not isinstance(body.get("data"), dict):
            raise ValueError("missing task")
        return body["data"]

    def upload(self, key, ext):
        mime = "video/mp4" if ext == "mp4" else "image/" + ext
        with (PRIVATE / key).open("rb") as f:
            link = self.request("/upload", files={"file": ("input." + ext, f, mime)})[
                "full_url"
            ]
        if not media_url(link):
            raise Rejected("技灵没有返回有效的临时素材地址")
        return link

    def submit(self, id, p):
        if p["model"] != MODEL or p["mode"] not in LABELS:
            raise Rejected("模型不匹配，请重新预估")
        try:
            primary = self.upload(
                p["image"] if p["mode"] == "h3" else p["character"], p["ext"]
            )
            refs = p.get("reference_images", [])
            images = [primary] + [
                self.upload(key, ext)
                for key, ext in zip(refs, p.get("reference_exts", []), strict=True)
            ]
            videos = [] if p["mode"] == "h3" else [self.upload(p["clip"], "mp4")]
        except Rejected:
            raise
        except Exception:
            raise Rejected("技灵素材上传失败，未提交生成")
        payload = dict(
            model=MODEL,
            duration=p["seconds"],
            ratio=p["aspect_ratio"],
            resolution=MOTION["resolution"],
            prompt=p["instruction"]
            if "instruction" in p
            else instruction(p["mode"], p["prompt"], refs),
            image_urls=images,
            video_urls=videos,
            context_ir_enabled=0,
        )
        data = self.request("/v1/videos", json=payload)
        key = data["id"]
        if type(key) is not int or key <= 0:
            raise ValueError("unknown task id")
        return str(key)

    def query(self, key):
        data = self.request("/workflow/getResult", json={"id": int(key)})
        if data.get("id") != int(key):
            raise ValueError("task id mismatch")
        if data.get("status") == "Fail":
            return {"status": "failed"}
        if data.get("status") != "Success":
            return {"status": "processing"}
        return dict(
            status="ready", video_url=result_url(data), amount=data.get("amount")
        )

    @classmethod
    def trusted_result(cls, url):
        return media_url(url) and urlsplit(url).hostname in cls.result_hosts

    def take(self, url, db, owner):
        check(self.trusted_result(url), "结果域名或文件路径待核验")
        path = TMP / ident()
        with quota.reserve(106000000):
            try:
                with httpx.stream("GET", url, timeout=60, follow_redirects=False) as r:
                    r.raise_for_status()
                    quota.stream(path, r.iter_bytes(65536), 104857600)
                row = put(db, owner, path, True, "jeekmind")
                check(row.data["format"] == "mp4", "技灵返回格式异常")
                return row
            finally:
                path.unlink(missing_ok=True)
