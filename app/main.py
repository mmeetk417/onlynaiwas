import mimetypes, threading, contextlib, json, re
from argon2 import PasswordHasher
from fastapi import FastAPI, Request, Response, Depends, Body
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy.exc import IntegrityError
from .db import *
from .agent import catalog, Assistant, read, receipts
from .video import Params, MODES, jobs, MotionRequest, MOTION
from .media import PRIVATE, put, put_bytes, locate

hasher = PasswordHasher(time_cost=3, memory_cost=32768, parallelism=1)


@contextlib.asynccontextmanager
async def lifespan(app):
    migrate()
    catalog.reload()
    threading.Thread(target=jobs.work, daemon=True).start()
    yield


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def guard(req, call):
    if req.method not in ("GET", "HEAD"):
        if (
            req.headers.get("x-only") != "1"
            or req.headers.get("sec-fetch-site") == "cross-site"
        ):
            return JSONResponse({"detail": "请从本站操作"}, 403)
        if (
            not req.url.path.startswith("/api/upload")
            and int(req.headers.get("content-length", "0")) > 524288
        ):
            return JSONResponse({"detail": "请求过大"}, 413)
    r = await call(req)
    if "Cache-Control" not in r.headers:
        r.headers["Cache-Control"] = "no-store"
    return r


@app.exception_handler(Full)
async def full(req, exc):
    return JSONResponse({"detail": str(exc)}, 507)


@app.exception_handler(IntegrityError)
async def conflict(req, exc):
    return JSONResponse({"detail": "请求已处理，请刷新查看"}, 409)


def session():
    with Session(engine, expire_on_commit=False) as db:
        yield db


DB = Depends(session)


def current(req: Request, db=DB):
    token = req.cookies.get("nw", "")
    s = db.get(Row, "session-" + hid(token)) if token else None
    check(s and s.ts > now() - 2592000, "登录已过期，请重新登录", 401)
    return s


AUTH = Depends(current)


def issue(db, res, user):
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


def profile(db, user):
    if user.startswith("guest-"):
        return None
    u = account(db, user)
    return {k: u.data.get(k) for k in ["name", "nick", "avatar", "daily"]}


@app.get("/api/health")
def health(db=DB):
    return {"ok": bool(db.get(Row, "schema")), "assets": len(catalog.rows)}


@app.get("/api/notice/{key}")
def notices(key: str):
    from .sync import META

    check(re.fullmatch("[a-f0-9]{64}", key), "未知记录", 404)
    for line in (META / "SHA256SUMS").read_text().splitlines():
        if line.startswith(key + "  LICENSES/"):
            path = (META / line[66:]).resolve()
            check(path.is_relative_to((META / "LICENSES").resolve()), "非法路径", 404)
            return FileResponse(path, media_type="text/plain")
    raise HTTPException(404, "记录不存在")


@app.get("/api/me")
def me(req: Request, res: Response, db=DB):
    try:
        s = current(req, db)
    except HTTPException:
        s = issue(db, res, ident("guest-"))
        db.commit()
    catalog.reload()
    return dict(
        user=profile(db, s.owner),
        **catalog.filters(),
        modes=MODES,
        motion=MOTION,
        configured={
            k: configured(k + "_API_KEY") for k in ["VIGGLE", "DEEPSEEK", "IMAGE"]
        },
    )


@app.post("/api/account/{action}")
def auth(action: str, req: Request, res: Response, d: dict = Body(...), db=DB, s=AUTH):
    rate(db, "account" + req.headers.get("x-real-ip", "local"), 24, 60)
    db.commit()
    name = str(d.get("name", "")).strip().lower()
    password = str(d.get("password", ""))

    def verify(u, p):
        try:
            hasher.verify(u.data["password"], p)
        except Exception:
            raise HTTPException(400, "账号或密码错误")

    if action == "logout":
        db.delete(s)
        guest = issue(db, res, ident("guest-"))
        db.commit()
        return None
    if action == "profile":
        u = account(db, s.owner)
        nick = str(d.get("nick", "")).strip()
        check(1 <= len(nick) <= 20, "昵称需要 1 到 20 字")
        check(catalog.one(d.get("avatar", ""))["ui"])
        u.update(nick=nick, avatar=d["avatar"])
    else:
        check(8 <= len(password) <= 96, "密码需要 8 到 96 位")
        if action == "password":
            u = account(db, s.owner)
            verify(u, d.get("old", ""))
            u.update(password=hasher.hash(password))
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
                check(not u, "账号已存在", 409)
                u = add(
                    db,
                    "user",
                    key,
                    dict(
                        name=name,
                        nick=name[:20],
                        avatar="ui-frog-front",
                        password=hasher.hash(password),
                        daily=0,
                    ),
                    key,
                )
            else:
                verify(u, password)
            if s.owner.startswith("guest-"):
                for obj in items(db, "file", s.owner) + items(db, "job", s.owner):
                    obj.owner = u.id
            db.delete(s)
        issue(db, res, u.id)
    db.commit()
    return profile(db, u.id)


@app.get("/api/browse")
def browse(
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
    catalog.reload()
    xs = catalog.find(q, role, topic, mood, fmt, tag, shuffle)
    return dict(
        list=[catalog.public(x) for x in xs[skip : skip + 30]],
        count=len(xs),
        intent=catalog.intent.parse(q)["moods"],
    )


@app.get("/api/source/{key}")
def source(key: str):
    catalog.one(key)
    from .sync import META

    x = read(receipts / (key + ".json"))
    # Keep every upstream notice available even when a particular work has no firm license.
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
                    x.get("collectionBatch", "!").lower(),
                )
            )
        ]
    return x


@app.get("/api/thumb/{key}")
def thumb(key: str):
    x = catalog.one(key)
    return FileResponse(
        DATA / "thumb" / (x["_key"] + ".webp"),
        media_type="image/webp",
        headers={"Cache-Control": "private,max-age=1800"},
    )


def serve(path, fmt, download):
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


@app.get("/api/original/{key}")
def orig(key: str, download: bool = False):
    x = catalog.one(key)
    return serve(SRC / x["_key"], x["ext"], download)


@app.get("/api/file/{key}")
def file(key: str, download: bool = False, db=DB, s=AUTH):
    return serve(PRIVATE / key, locate(db, s.owner, key)["format"], download)


@app.get("/api/info/{key}")
def info(key: str, db=DB, s=AUTH):
    return {**locate(db, s.owner, key), "id": key}


@app.get("/api/digest/{digest}")
def digest(digest: str, db=DB, s=AUTH):
    r = db.get(Row, "file-" + hid(s.owner + digest))
    return r.public() if r and r.owner == s.owner else None


@app.post("/api/upload")
async def upload(req: Request, video: bool = False, db=DB, s=AUTH):
    from starlette.concurrency import run_in_threadpool

    rate(db, "upload" + s.owner, 45, 60)
    db.commit()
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
            r = await run_in_threadpool(put, db, s.owner, path, video)
            db.commit()
            return r.public()
        finally:
            path.unlink(missing_ok=True)


@app.get("/api/library")
def library(db=DB, s=AUTH):
    account(db, s.owner)
    return dict(
        favs=[
            catalog.public(catalog.rows[x.data["asset"]])
            for x in items(db, "fav", s.owner)
            if x.data["asset"] in catalog.rows
        ],
        works=[x.public() for x in items(db, "work", s.owner)],
    )


@app.post("/api/favorite/{key}")
def favorite(key: str, db=DB, s=AUTH):
    account(db, s.owner)
    catalog.one(key)
    k = "fav-" + hid(s.owner + key)
    old = db.get(Row, k)
    if old:
        db.delete(old)
    else:
        add(db, "fav", s.owner, dict(asset=key), k)
    db.commit()
    return not old


@app.post("/api/save")
def save(d: dict, db=DB, s=AUTH):
    account(db, s.owner)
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
            locate(db, s.owner, key)
        else:
            catalog.one(key)
    rate(db, "save" + s.owner, 30, 60)
    record = dict(
        refs=list(refs),
        doc=doc,
        title=str(d["title"])[:50],
        out=out,
        fmt=locate(db, s.owner, out)["format"] if out else "",
    )
    with quota.reserve(1500000):
        existing = own(db, d["id"], s.owner, "work") if d.get("id") else None
        if existing and (out or not existing.data["out"]):
            r = existing.update(**record)
        else:
            r = add(db, "work", s.owner, record)
        db.commit()
        return r.public()


@app.delete("/api/item/{key}")
def remove(key: str, db=DB, s=AUTH):
    r = own(db, key, s.owner)
    check(
        r.kind == "work"
        or (r.kind == "job" and r.data["state"] in ["完成", "失败", "转码待重试"]),
        "任务尚未结束",
    )
    db.delete(r)
    db.commit()
    return True


@app.post("/api/create")
def create(d: dict, db=DB, s=AUTH):
    q = str(d["q"]).strip()
    check(0 < len(q) <= 380)
    base = d.get("base", "")
    if base:
        if base.startswith("file-"):
            locate(db, s.owner, base)
        else:
            catalog.one(base)
    method = d.get("method", "local")
    check(method in ("image", "deepseek", "local"))
    if method != "local" and d.get("confirm") is not True:
        service = "IMAGE_API_KEY" if method == "image" else "DEEPSEEK_API_KEY"
        check(not configured(service), "请先确认将文字发送给外部服务及可能产生的费用")
        method = "local"
    rate(db, "agent" + s.owner, 20, 60)
    catalog.reload()
    return Assistant().create(
        db,
        s.owner,
        q,
        base,
        min(int(d.get("count", 0)), 60),
        method,
        d.get("fresh"),
        d.get("nonce", ""),
        lambda b: put_bytes(db, s.owner, b, "ai").id,
    )


@app.post("/api/motion")
def motion(d: MotionRequest, db=DB, s=AUTH):
    rate(db, "job" + s.owner, 8, 60)
    return jobs.motion(db, s.owner, d)


@app.post("/api/jobs")
def prepare(d: Params, db=DB, s=AUTH):
    rate(db, "job" + s.owner, 8, 60)
    return jobs.prepare(db, s.owner, d.model_dump())


@app.post("/api/confirm/{key}")
def confirm(key: str, d: dict, db=DB, s=AUTH):
    check(d.get("confirm") is True, "请确认费用及上传文件")
    return jobs.confirm(db, s.owner, key, d.get("credits"), d.get("rights"))


@app.get("/api/jobs")
def history(db=DB, s=AUTH):
    return [r.public() for r in items(db, "job", s.owner)]


@app.get("/api/jobs/{key}")
def status(key: str, db=DB, s=AUTH):
    return own(db, key, s.owner, "job").public()


@app.post("/api/resume/{key}")
def resume(key: str, db=DB, s=AUTH):
    r = own(db, key, s.owner, "job")
    if r.data.get("mp4") and r.data["state"] == "转码待重试":
        r.update(state="正在转码", error="", next=now())
        db.commit()
        return r.public()
    check(
        r.data.get("remote") and r.data["state"] == "待恢复", "没有可恢复的服务商任务"
    )
    r.update(state="已受理", next=now(), resumed=now(), tries=0, error="")
    db.commit()
    return r.public()
