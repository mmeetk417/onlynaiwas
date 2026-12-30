"""Application services scoped to a request. The caller owns the SQLAlchemy session."""

import hashlib
import json
import mimetypes
import os
import re
import secrets

from argon2 import PasswordHasher
from fastapi import HTTPException, Request, Response
from fastapi.responses import FileResponse
from sqlalchemy import delete

from .agent import Assistant, catalog, read, receipts
from .agdr import polish
from .db import (
    DATA, SRC, TMP, Records, Row, account, add, ai_enabled, check, hid, ident, items,
    now, quota, rate,
)
from .media import PRIVATE, locate, put, put_bytes
from .video import MOTION, MotionRequest, Params, jobs


class UserService:
    def __init__(self, db, session):
        self.db = db
        self.owner = session.owner
        self.records = Records(db)


TEMPLATE_ANGLES = ("front", "side", "back")


class GalleryService:
    def __init__(self, catalog):
        self.catalog = catalog

    def notices(self, key: str):
        from .sync import META

        check(re.fullmatch("[a-f0-9]{64}", key), "未知记录", 404)
        for line in (META / "SHA256SUMS").read_text().splitlines():
            if line.startswith(key + "  LICENSES/"):
                path = (META / line[66:]).resolve()
                check(path.is_relative_to((META / "LICENSES").resolve()), "非法路径", 404)
                return FileResponse(path, media_type="text/plain")
        raise HTTPException(404, "记录不存在")

    def character_templates(self):
        rows = self.catalog.rows
        templates = []
        for key, item in rows.items():
            if not item["ui"] or not key.startswith("ui-") or not key.endswith("-front"):
                continue
            base = key.removesuffix("-front")
            if base == "ui-dragon":
                continue
            views = [base + "-" + angle for angle in TEMPLATE_ANGLES]
            if all(
                v in rows
                and rows[v]["ui"]
                and rows[v]["ext"] == "png"
                and rows[v]["fmt"] == "静态图"
                for v in views
            ):
                templates.append(dict(name=item["title"], views=views))
        popular = [
            "ui-" + k + "-front" for k in ("frog", "little", "egg", "mouse", "bean")
        ]
        return sorted(
            templates,
            key=lambda t: (
                popular.index(t["views"][0]) if t["views"][0] in popular else len(popular),
                t["views"][0],
            ),
        )

    def browse(
        self,
        q: str = "",
        role: str = "",
        topic: str = "",
        mood: str = "",
        fmt: str = "",
        tag: str = "",
        shuffle: int = 0,
        skip: int = 0,
    ):
        check(len(q) <= 180 and skip >= 0)
        self.catalog.reload()
        xs = self.catalog.find(q, role, topic, mood, fmt, tag, shuffle)
        return dict(
            list=[self.catalog.public(x) for x in xs[skip : skip + 30]],
            count=len(xs),
            intent=self.catalog.intent.parse(q)["moods"],
        )

    def source(self, key: str):
        asset = self.catalog.one(key)
        from .sync import META

        receipt = read(receipts / (key + ".json"))
        # Legacy clients still read dimensions and rights here. Keep provenance on disk.
        x = {
            k: receipt[k]
            for k in (
                "title",
                "frames",
                "ms",
                "width",
                "height",
                "bytes",
                "format",
                "rightsUnknown",
            )
            if k in receipt
        }
        x.update(creator=asset.get("author"), rights={"license": asset.get("license")})
        if not x.get("rightsUnknown", True):
            x["notices"] = [
                {"name": line[66:], "href": "/api/notice/" + line[:64]}
                for line in (META / "SHA256SUMS").read_text().splitlines()
                if "  LICENSES/" in line
                and any(
                    k in line.lower()
                    for k in (
                        "wallpaper",
                        "niulai",
                        "niu-lai",
                        receipt.get("collectionBatch", "!").lower(),
                    )
                )
            ]
        return x

    def thumb(self, key: str):
        x = self.catalog.one(key)
        return FileResponse(
            DATA / "thumb" / (x["_key"] + ".webp"),
            media_type="image/webp",
            headers={"Cache-Control": "private,no-store"},
        )

    def serve(self, path, fmt, download):
        ext = "jpg" if fmt == "jpeg" else fmt
        check(path.is_file(), "素材文件已失效", 404)
        return FileResponse(
            path,
            media_type={
                "jpg": "image/jpeg",
                "webp": "image/webp",
                "png": "image/png",
                "gif": "image/gif",
            }.get(ext)
            or mimetypes.guess_type("x." + ext)[0],
            filename="OnlyNaiwas." + ext if download else None,
        )

    def orig(self, key: str, download: bool = False):
        x = self.catalog.one(key)
        return self.serve(SRC / x["_key"], x["ext"], download)


def role(user):
    if user.data.get("admin") is True:
        return "admin"
    return "creator" if ai_enabled(user) else "member"


class AdminService(UserService):
    def __init__(self, db, session):
        super().__init__(db, session)
        check(role(self.records.account(self.owner)) == "admin", "仅管理员可操作", 403)

    def users(self):
        return [
            dict(name=u.data["name"], nick=u.data["nick"], enabled=ai_enabled(u))
            for u in self.records.items("user") if role(u) != "admin"
        ]

    def grant(self, name, enabled):
        key = "user-" + hid(name.strip().lower())
        u = self.db.get(Row, key, with_for_update=True)
        check(u and u.kind == "user" and role(u) != "admin", "账号不可操作", 404)
        u.update(aiEnabled=enabled)
        self.db.commit()
        return {"enabled": enabled}

    def assets(self, query, skip, hidden):
        assets = catalog.managed()
        off = catalog.hidden()
        q = query.strip().casefold()
        matches = [
            dict(id=k, title=x["title"], public=k not in off)
            for k, x in assets.items()
            if (not hidden or k in off)
            and (q in k.casefold() or q in x["title"].casefold() or q in x["_search"])
        ]
        matches.sort(key=lambda x: x["id"])
        return dict(count=len(matches), list=matches[skip:skip + 24])


class SessionService:
    def __init__(self, hasher):
        self.hasher = hasher

    def issue(self, db, res, user):
        token = secrets.token_urlsafe(36)
        s = add(db, "session", user, {}, "session-" + hid(token))
        res.set_cookie(
            "nw",
            token,
            max_age=2592000,
            httponly=True,
            samesite="strict",
            secure=os.getenv("HTTPS") == "1",
        )
        return s

    def profile(self, db, user):
        if user.startswith("guest-"):
            return None
        u = account(db, user)
        # Installed clients read "daily" as an access flag.
        data = {k: u.data.get(k) for k in ("name", "nick", "avatar")}
        return {**data, "daily": ai_enabled(u), "role": role(u)}

    def auth(self, action: str, req: Request, res: Response, d: dict, db, s):
        rate(db, "account" + req.headers.get("x-real-ip", "local"), 24, 60)
        db.commit()
        name = str(d.get("name", "")).strip().lower()
        password = str(d.get("password", ""))

        def verify(u, p):
            try:
                self.hasher.verify(u.data["password"], p)
            except Exception:
                raise HTTPException(400, "账号或密码错误")

        if action == "logout":
            db.delete(s)
            self.issue(db, res, ident("guest-"))
            db.commit()
            return None
        if action == "profile":
            u = account(db, s.owner)
            nick = str(d.get("nick", "")).strip()
            check(1 <= len(nick) <= 20, "昵称需要 1 到 20 字")
            check(catalog.one(d.get("avatar", ""))["ui"])
            u.update(nick=nick, avatar=d["avatar"])
        else:
            if action == "login" and name == "admin":
                check(1 <= len(password) <= 96, "账号或密码错误")
            else:
                check(8 <= len(password) <= 96, "密码需要 8 到 96 位")
            if action == "password":
                u = account(db, s.owner)
                verify(u, d.get("old", ""))
                u.update(password=self.hasher.hash(password))
                db.execute(delete(Row).where(Row.kind == "session", Row.owner == u.id))
            else:
                check(action in ("register", "login"))
                check(
                    re.fullmatch(r"[\w.@+-]{3,40}", name),
                    "账号需要 3 到 40 位字母、汉字、数字或 . @ _ + -",
                )
                key = "user-" + hid(name)
                u = db.get(Row, key)
                if action == "register":
                    check(name != "admin" and not u, "账号已存在", 409)
                    u = add(
                        db,
                        "user",
                        key,
                        dict(
                            name=name,
                            nick=name[:20],
                            avatar="ui-frog-front",
                            password=self.hasher.hash(password),
                            aiEnabled=False,
                        ),
                        key,
                    )
                else:
                    verify(u, password)
                if s.owner.startswith("guest-"):
                    for obj in items(db, "file", s.owner) + items(db, "job", s.owner):
                        obj.owner = u.id
                db.delete(s)
            self.issue(db, res, u.id)
        db.commit()
        return self.profile(db, u.id)


class FileService(UserService):
    def file(self, key: str, download: bool = False):
        return gallery.serve(PRIVATE / key, locate(self.db, self.owner, key)["format"], download)

    def info(self, key: str):
        return {**locate(self.db, self.owner, key), "id": key}

    def digest(self, digest: str):
        r = self.db.get(Row, "file-" + hid(self.owner + digest))
        return r.public() if r and r.owner == self.owner else None

    def template_files(self, keys: list[str]):
        # Import originals on the server, without a download/upload round trip.
        self.records.account(self.owner)
        catalog.reload()
        check(
            1 <= len(keys) <= 3
            and len(set(keys)) == len(keys)
            and any(set(keys) <= set(t["views"]) for t in gallery.character_templates()),
            "请选择同一角色的有效三视图",
        )
        self.records.rate("upload" + self.owner, 45, 60)
        files = {}
        for key in keys:
            digest = catalog.one(key)["_key"]
            path = SRC / digest
            check(
                path.is_file() and path.stat().st_size <= MOTION["maxBytes"],
                "模板原图不可用",
                404,
            )
            raw = path.read_bytes()
            check(hashlib.sha256(raw).hexdigest() == digest, "模板原图校验失败")
            files[key] = put_bytes(self.db, self.owner, raw, "upload").id
        self.db.commit()
        return files

    async def upload(self, req: Request, video: bool = False):
        from starlette.concurrency import run_in_threadpool

        self.records.rate("upload" + self.owner, 45, 60)
        self.db.commit()
        n = int(req.headers.get("content-length", 0))
        cap = 104857600 if video else 33554432
        check(0 <= n <= cap, "视频最大 100 MiB，图片最大 32 MiB", 413)
        path = TMP / ident()
        size = 0
        with quota.reserve((n or cap) + 200000):
            try:
                with path.open("wb") as f:
                    async for chunk in req.stream():
                        size += len(chunk)
                        check(size <= (n or cap), "传输超出预算", 413)
                        f.write(chunk)
                r = await run_in_threadpool(put, self.db, self.owner, path, video)
                self.db.commit()
                return r.public()
            finally:
                path.unlink(missing_ok=True)


class LibraryService(UserService):
    def library(self):
        self.records.account(self.owner)
        rows = catalog.rows
        return dict(
            favs=[
                catalog.public(rows[x.data["asset"]])
                for x in self.records.items("fav", self.owner)
                if x.data["asset"] in rows
            ],
            works=[x.public() for x in self.records.items("work", self.owner)],
        )

    def favorite(self, key: str):
        self.records.account(self.owner)
        catalog.one(key)
        k = "fav-" + hid(self.owner + key)
        old = self.db.get(Row, k)
        if old:
            self.db.delete(old)
        else:
            self.records.add("fav", self.owner, dict(asset=key), k)
        self.db.commit()
        return not old

    def save(self, d: dict):
        self.records.account(self.owner)
        doc = d["doc"]
        check(
            isinstance(doc, dict)
            and len(json.dumps(doc)) < 260000
            and 1 <= len(doc.get("frames", [])) <= 60
            and len(doc.get("layers", [])) <= 80
        )
        check(
            all(isinstance(f, dict) and isinstance(f.get("id"), str) for f in doc["frames"])
        )
        refs = set(
            [i["id"] for i in doc["frames"]]
            + [i["src"] for i in doc["layers"] if i.get("src")]
        )
        out = d.get("out", "")
        if out:
            refs.add(out)
        for key in refs:
            if key.startswith("file-"):
                locate(self.db, self.owner, key)
            else:
                catalog.one(key)
        self.records.rate("save" + self.owner, 30, 60)
        record = dict(
            refs=list(refs),
            doc=doc,
            title=str(d["title"])[:50],
            out=out,
            fmt=locate(self.db, self.owner, out)["format"] if out else "",
        )
        with quota.reserve(1500000):
            existing = self.records.own(d["id"], self.owner, "work") if d.get("id") else None
            if existing and (out or not existing.data["out"]):
                r = existing.update(**record)
            else:
                r = self.records.add("work", self.owner, record)
            self.db.commit()
            return r.public()

    def remove(self, key: str):
        r = self.records.own(key, self.owner)
        check(
            r.kind == "work"
            or (r.kind == "job" and r.data["state"] in ["完成", "失败", "转码待重试"]),
            "任务尚未结束",
        )
        self.db.delete(r)
        self.db.commit()
        return True


class CreationService(UserService):
    def create(self, d: dict):
        q = str(d["q"]).strip()
        check(0 < len(q) <= 380)
        base = d.get("base", "")
        if base:
            if base.startswith("file-"):
                locate(self.db, self.owner, base)
            else:
                catalog.one(base)
        method = d.get("method", "local")
        check(method == "local", "配字工具仅使用本地规则，请在工坊选择视频功能")
        self.records.rate("agent" + self.owner, 20, 60)
        catalog.reload()
        result = Assistant().create(
            self.db,
            self.owner,
            q,
            base,
            min(int(d.get("count", 0)), 60),
            method,
            d.get("fresh"),
            d.get("nonce", ""),
            lambda b: put_bytes(self.db, self.owner, b, "ai").id,
        )
        asset = catalog.rows.get(result["target"])
        return {**result, "asset": catalog.public(asset) if asset else None}

    def motion(self, d: MotionRequest):
        self.records.rate("job" + self.owner, 8, 60)
        return jobs.motion(self.db, self.owner, d)

    def prepare(self, d: Params):
        self.records.rate("job" + self.owner, 8, 60)
        return jobs.prepare(self.db, self.owner, d.model_dump())

    def polish_quote(self, key: str, d: dict):
        check(d.get("consent") is True, "请先同意使用外部润色服务")
        return polish(self.db, self.owner, key, d.get("scope"))

    def confirm(self, key: str, d: dict):
        check(d.get("confirm") is True, "请先确认生成内容及上传文件")
        quote = self.records.own(key, self.owner, "quote").data
        check(
            d.get("model") == MOTION["model"]
            and d.get("feeFen") == quote["price"].get("feeFen")
            and d.get("mode") == quote["params"]["mode"],
            "生成设置已更新，请刷新页面后重新确认",
            409,
        )
        return jobs.confirm(
            self.db, self.owner, key, d.get("credits"), d.get("rights"), d.get("polished")
        )

    def history(self):
        history = [public_job(r) for r in self.records.items("job", self.owner)]
        # Only restore angle selections for templates that still match the saved originals.
        views = {
            catalog.one(key)["_key"]: key
            for template in gallery.character_templates()
            for key in template["views"]
        }
        for job in history:
            refs = job.get("params", {}).get("reference_images")
            if refs:
                hashes = dict(zip(job.get("refs", []), job.get("hashes", [])))
                job["reference_sources"] = [views.get(hashes.get(key), key) for key in refs]
        return history

    def status(self, key: str):
        return public_job(self.records.own(key, self.owner, "job"))

    def resume(self, key: str):
        r = self.records.own(key, self.owner, "job")
        if r.data.get("mp4") and r.data["state"] == "转码待重试":
            r.update(state="正在转码", error="", next=now())
            self.db.commit()
            return r.public()
        check(
            r.data.get("remote") and r.data["state"] == "待恢复", "没有可恢复的服务商任务"
        )
        r.update(state="已受理", next=now(), resumed=now(), tries=0, error="")
        self.db.commit()
        return r.public()


def public_job(row):
    # Preserve diagnostic details in storage, including tasks from older releases.
    job = row.public()
    reason = job.get("error")
    if reason:
        if re.search(
            r"余额|算力|积分|额度|付费|计费|收费|扣费|费用|费率|价格|[¥￥]", reason
        ):
            reason = {
                "待恢复": "请继续查询原任务，避免重复提交。",
                "取回视频": "视频已生成，正在重试下载。",
            }.get(job["state"], "生成服务暂不可用，请联系管理员。")
        job["error"] = re.sub(
            r"技灵|JeekMind|Viggle|MiniMax[- ]?H3|agdr", "生成服务", reason, flags=re.I
        ).replace("免费重试", "重试")
    return job


gallery = GalleryService(catalog)
sessions = SessionService(PasswordHasher(time_cost=3, memory_cost=32768, parallelism=1))
