from .quota import *
from sqlalchemy import create_engine, String, JSON, BigInteger, select, delete, URL
from sqlalchemy.orm import DeclarativeBase, Session, Mapped, mapped_column
import hashlib, secrets, sys
from fastapi import HTTPException

CONFIG = Path(os.getenv("NAI_CONFIG", Path.home() / ".config/onlynaiwas"))


def secret(name):
    path = Path(
        os.getenv(
            name + "_FILE",
            CONFIG / ("viggle" if name == "VIGGLE_API_KEY" else name.lower()),
        )
    )
    if path.is_file():
        if os.name == "posix" and path.stat().st_mode & 0o077:
            raise PermissionError("私密文件权限应为 600")
        return path.read_text().strip()
    return os.getenv(name, "").strip()


def configured(name):
    try:
        return bool(secret(name))
    except PermissionError:
        return False


def address():
    if "NAI_DB" in os.environ:
        return os.environ["NAI_DB"]
    socket = (
        {}
        if "MYSQL_HOST" in os.environ
        else {"unix_socket": str(ROOT / "run/mysql.sock")}
    )
    return URL.create(
        "mysql+pymysql",
        username="naiwa",
        password=(CONFIG / "dbpass").read_text().strip(),
        host=os.getenv("MYSQL_HOST", "localhost"),
        database="naiwa",
        query={"charset": "utf8mb4", **socket},
    )


engine = create_engine(
    address(), pool_pre_ping=True, pool_recycle=900, echo=False, hide_parameters=True
)


class Base(DeclarativeBase):
    pass


class Row(Base):
    __tablename__ = "records"
    id: Mapped[str] = mapped_column(String(191), primary_key=True)
    kind: Mapped[str] = mapped_column(String(18), index=True)
    owner: Mapped[str] = mapped_column(String(80), index=True)
    ts: Mapped[int] = mapped_column(BigInteger, index=True)
    data: Mapped[dict] = mapped_column(JSON)

    def update(self, **data):
        self.data = {**self.data, **data}
        self.ts = now()
        return self

    def public(self):
        return {**self.data, "id": self.id, "ts": self.ts}


def now():
    return int(time.time())


def hid(s):
    return hashlib.sha256(s.encode()).hexdigest()


def ident(prefix=""):
    return prefix + secrets.token_hex(16)


def add(db, kind, owner, data, key=None):
    r = Row(kind=kind, id=key or ident(kind + "-"), owner=owner, ts=now(), data=data)
    db.add(r)
    return r


def check(ok, msg="参数不正确", code=400):
    if not ok:
        raise HTTPException(code, msg)


def own(db, key, user, kind=None):
    r = db.get(Row, key)
    check(
        r and r.owner == user and (not kind or r.kind == kind),
        "内容不存在或无权访问",
        404,
    )
    return r


def items(db, kind, user=None):
    q = select(Row).where(Row.kind == kind).order_by(Row.ts.desc())
    if user:
        q = q.where(Row.owner == user)
    return list(db.scalars(q))


def migrate():
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        if not db.get(Row, "schema"):
            add(
                db,
                "control",
                "system",
                {"version": 1, "globalLimit": int(os.getenv("GLOBAL_DAILY", 300))},
                "schema",
            )
        db.commit()


def account(db, user):
    r = db.get(Row, user)
    check(r and r.kind == "user", "请先登录", 401)
    return r


def rate(db, scope, limit, seconds):
    key = "rate-" + hid(scope)
    row = db.get(Row, key, with_for_update=True) or add(db, "limit", "system", {}, key)
    times = [i for i in row.data.get("times", []) if i > now() - seconds]
    check(len(times) < limit, "操作太频繁，请稍后再试", 429)
    row.update(times=times + [now()])


def spend(db, user, units, scope="viggle"):
    gate = db.get(Row, "schema", with_for_update=True)
    u = account(db, user)
    daily = u.data.get("daily", 0)
    check(daily > 0, "此账户尚未获得共享额度，请联系服务器所有者", 403)
    rate(db, "paid" + user, 4, 60)
    day = time.strftime("%Y%m%d", time.gmtime(now() + 28800))
    for who, cap in [("system", gate.data["globalLimit"]), (user, daily)]:
        key = "spent-" + day + who
        r = db.get(Row, key) or add(db, "spent", who, {}, key)
        total = r.data.get("total", 0) + units
        check(total <= cap, "今日预留额度不足", 429)
        r.update(total=total)


def clean():
    with Session(engine) as db:
        for kind, life in [
            ("cache", 86400),
            ("limit", 86400),
            ("quote", 3600),
            ("session", 2592000),
        ]:
            db.execute(delete(Row).where(Row.kind == kind, Row.ts < now() - life))
        refs = set()
        for r in items(db, "work") + items(db, "job") + items(db, "quote"):
            if (
                r.kind == "job"
                and r.ts < now() - 86400 * 3
                and r.owner.startswith("guest-")
                and r.data["state"] in ["完成", "失败", "待恢复"]
            ):
                db.delete(r)
                continue
            refs.update(r.data.get("refs", []))
        for r in db.scalars(
            select(Row).where(Row.kind == "file", Row.ts < now() - 86400 * 3)
        ):
            if r.id not in refs:
                db.delete(r)
                db.flush()
                (DATA / "private" / r.id).unlink(missing_ok=True)
        db.commit()
    for p in TMP.iterdir():
        if p.is_file() and p.stat().st_mtime < now() - 86400:
            p.unlink(missing_ok=True)


if __name__ == "__main__":
    migrate()
    with Session(engine) as db:
        cmd = sys.argv[1]
        if cmd in ("allow", "revoke"):
            r = account(db, "user-" + hid(sys.argv[2].strip().lower()))
            r.update(daily=max(0, int(sys.argv[3])) if cmd == "allow" else 0)
            print("daily", r.data["daily"])
        elif cmd == "global":
            db.get(Row, "schema").update(globalLimit=max(0, int(sys.argv[2])))
        elif cmd == "clean":
            clean()
        db.commit()
