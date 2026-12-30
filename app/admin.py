"""Provision the reserved administrator once without a default password in source."""
import getpass
import sys

from .db import Session, Row, engine, add, hid, migrate
from .services import sessions


def provision(db, password):
    key = "user-" + hid("admin")
    if db.get(Row, key):
        raise ValueError("admin 已存在，不会覆盖现有账号或密码")
    if not 5 <= len(password) <= 96:
        raise ValueError("管理员初始密码长度不正确")
    add(db, "user", key, dict(name="admin", nick="管理员", avatar="ui-frog-front",
                              password=sessions.hasher.hash(password), admin=True,
                              aiEnabled=False), key)
    db.commit()


if __name__ == "__main__":
    migrate()
    with Session(engine) as db:
        provision(db, getpass.getpass() if sys.stdin.isatty() else sys.stdin.readline().strip())
