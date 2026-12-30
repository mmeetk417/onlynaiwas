import threading, contextlib
from fastapi import Query, FastAPI, Request, Response, Depends, Body
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from .db import (
    Full, HTTPException, Row, Session, check, configured, engine, hid, ident, migrate, now,
)
from .agent import catalog
from .video import Params, MODES, jobs, MotionRequest, MOTION
from .services import (
    AdminService, FileService, LibraryService, CreationService, gallery, sessions, public_job,
)
from .guide import Question, reply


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


def member(db=DB, s=AUTH):
    from .db import account
    account(db, s.owner)
    return s


def creator(db=DB, s=AUTH):
    from .db import require_ai
    require_ai(db, s.owner)
    return s


def administrator(db=DB, s=AUTH):
    return AdminService(db, s)


MEMBER = Depends(member)
CREATOR = Depends(creator)
ADMIN = Depends(administrator)


@app.get("/api/admin/users")
def admin_users(admin=ADMIN):
    return admin.users()


@app.post("/api/admin/access")
def admin_access(name: str = Body(max_length=40), enabled: bool = Body(strict=True), admin=ADMIN):
    return admin.grant(name, enabled)


@app.get("/api/admin/gallery")
def admin_gallery(q: str = Query("", max_length=180), skip: int = Query(0, ge=0),
                  hidden: bool = False, admin=ADMIN):
    return admin.assets(q, skip, hidden)


@app.post("/api/admin/gallery/{key}")
def admin_publish(key: str, public: bool = Body(embed=True, strict=True), admin=ADMIN):
    catalog.publish(key, public)
    return {"public": public}


def issue(db, res, user):
    return sessions.issue(db, res, user)


def profile(db, user):
    return sessions.profile(db, user)


@app.get("/api/health")
def health(db=DB):
    return {"ok": bool(db.get(Row, "schema")), "assets": len(catalog.rows)}


@app.get("/api/notice/{key}")
def notices(key: str):
    return gallery.notices(key)


def character_templates():
    return gallery.character_templates()


@app.get("/api/me")
def me(req: Request, res: Response, db=DB):
    try:
        s = current(req, db)
    except HTTPException:
        s = issue(db, res, ident("guest-"))
        db.commit()
    catalog.reload()
    user = profile(db, s.owner)
    return dict(
        user=user, role=user["role"] if user else "guest",
        **catalog.filters(),
        templates=character_templates(),
        modes=MODES,
        motion=MOTION,
        configured={k: configured(k + "_API_KEY") for k in ["JEEKMIND", "AGDR"]},
    )


@app.post("/api/guide")
def guide(d: Question, db=DB, s=AUTH):
    return reply(db, s.owner, d)


@app.post("/api/account/{action}")
def auth(action: str, req: Request, res: Response, d: dict = Body(...), db=DB, s=AUTH):
    return sessions.auth(action, req, res, d, db, s)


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
    return gallery.browse(q, role, topic, mood, fmt, tag, shuffle, skip)


@app.get("/api/source/{key}")
def source(key: str):
    return gallery.source(key)


@app.get("/api/thumb/{key}")
def thumb(key: str):
    return gallery.thumb(key)


def serve(path, fmt, download):
    return gallery.serve(path, fmt, download)


@app.get("/api/original/{key}")
def orig(key: str, download: bool = False):
    return gallery.orig(key, download)


@app.get("/api/file/{key}")
def file(key: str, download: bool = False, db=DB, s=MEMBER):
    return FileService(db, s).file(key, download)


@app.get("/api/info/{key}")
def info(key: str, db=DB, s=MEMBER):
    return FileService(db, s).info(key)


@app.get("/api/digest/{digest}")
def digest(digest: str, db=DB, s=CREATOR):
    return FileService(db, s).digest(digest)


@app.post("/api/template-files")
def template_files(keys: list[str], db=DB, s=CREATOR):
    return FileService(db, s).template_files(keys)


@app.post("/api/upload")
async def upload(req: Request, video: bool = False, db=DB, s=CREATOR):
    return await FileService(db, s).upload(req, video)


@app.get("/api/library")
def library(db=DB, s=MEMBER):
    return LibraryService(db, s).library()


@app.post("/api/favorite/{key}")
def favorite(key: str, db=DB, s=MEMBER):
    return LibraryService(db, s).favorite(key)


@app.post("/api/save")
def save(d: dict, db=DB, s=CREATOR):
    return LibraryService(db, s).save(d)


@app.delete("/api/item/{key}")
def remove(key: str, db=DB, s=MEMBER):
    return LibraryService(db, s).remove(key)


@app.post("/api/create")
def create(d: dict, db=DB, s=CREATOR):
    return CreationService(db, s).create(d)


@app.post("/api/motion")
def motion(d: MotionRequest, db=DB, s=CREATOR):
    return CreationService(db, s).motion(d)


@app.post("/api/jobs")
def prepare(d: Params, db=DB, s=CREATOR):
    return CreationService(db, s).prepare(d)


@app.post("/api/polish/{key}")
def polish_quote(key: str, d: dict, db=DB, s=CREATOR):
    return CreationService(db, s).polish_quote(key, d)


@app.post("/api/confirm/{key}")
def confirm(key: str, d: dict, db=DB, s=CREATOR):
    return CreationService(db, s).confirm(key, d)


@app.get("/api/jobs")
def history(db=DB, s=AUTH):
    if s.owner.startswith("guest-"):
        return []  # Installed clients load this on the public gallery.
    return CreationService(db, s).history()


@app.get("/api/jobs/{key}")
def status(key: str, db=DB, s=MEMBER):
    return CreationService(db, s).status(key)


@app.post("/api/resume/{key}")
def resume(key: str, db=DB, s=CREATOR):
    return CreationService(db, s).resume(key)
