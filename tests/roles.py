"""Run separately with python -m tests.roles against disposable data only."""
from tests.test_core import setup, png, engine, tmp
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from app.admin import provision
from app.main import app
from app.agent import Catalog
from app.db import Row, hid


def client():
    return TestClient(app, headers={"X-Only": "1"})


def check():
    setup()
    with Session(engine) as db:
        provision(db, "demo5")
    guest, member, admin = client(), client(), client()
    assert guest.get("/api/browse?q=困").json()["count"] == 1
    for path in ("thumb/sleep", "original/sleep", "original/sleep?download=true"):
        res = guest.get("/api/" + path)
        assert res.status_code == 200 and res.content
    assert "attachment" in res.headers["content-disposition"]
    for c in (guest, member, admin):
        assert c.get("/api/me").json()["role"] == "guest"
    assert guest.post("/api/account/register", json=dict(name="ADMIN", password="12345678")).status_code == 409
    body = dict(name="visitor", password="demo-pass", admin=True, aiEnabled=True)
    assert member.post("/api/account/register", json=body).json()["role"] == "member"
    assert admin.post("/api/account/login", json=dict(name="admin", password="demo5")).json()["role"] == "admin"
    assert "password" not in admin.get("/api/admin/users").text

    def deny(c, code):
        for endpoint in ["upload", "save", "create", "jobs", "motion", "template-files",
                         "confirm/x", "polish/x", "resume/x"]:
            res = c.post("/api/" + endpoint, json={})
            assert res.status_code == code, (endpoint, res.status_code, res.text)

    for c, code in [(guest, 401), (member, 403)]:
        deny(c, code)
        assert c.get("/api/admin/users").status_code == code
        assert c.post("/api/admin/access", json=dict(name="visitor", enabled=True)).status_code == code
        assert c.post("/api/admin/gallery/sleep", json=dict(public=False)).status_code == code
    assert admin.post("/api/admin/access", json=dict(name="visitor", enabled="false")).status_code == 422
    assert admin.post("/api/admin/access", json=dict(name="admin", enabled=True)).status_code == 404
    assert admin.post("/api/admin/access", json=dict(name="visitor", enabled=True)).is_success
    assert member.get("/api/me").json()["role"] == "creator"
    assert member.get("/api/admin/gallery").status_code == 403
    assert member.post("/api/favorite/sleep", json={}).is_success
    image = member.post("/api/upload", content=png())
    assert image.is_success, image.text
    file = image.json()["id"]
    assert member.get("/api/file/" + file).is_success
    assert guest.get("/api/file/" + file).status_code == 401
    assert admin.get("/api/file/" + file).status_code == 404
    draft = {"doc": {"frames": [{"id": file}], "layers": []}, "title": "草稿"}
    assert member.post("/api/save", json=draft).is_success
    assert admin.post("/api/admin/access", json=dict(name="visitor", enabled=False)).is_success
    deny(member, 403)
    assert member.get("/api/library").json()["works"][0]["title"] == "草稿"
    assert admin.post("/api/admin/gallery/sleep", json=dict(public=False)).is_success
    assert not guest.get("/api/browse?q=困").json()["count"]
    assert not member.get("/api/library").json()["favs"]
    for path in ("thumb/sleep", "source/sleep", "original/sleep?download=true"):
        assert guest.get("/api/" + path).status_code == 404
    other = Catalog()
    other.reload()
    assert "sleep" not in other.rows
    assert admin.get("/api/admin/gallery?hidden=true").json()["count"] == 1
    assert admin.post("/api/admin/gallery/sleep", json=dict(public=True)).is_success
    assert "sleep" in other.rows and guest.get("/api/original/sleep").is_success
    assert member.get("/api/library").json()["favs"]
    with Session(engine) as db:
        u = db.get(Row, "user-" + hid("visitor"))
        u.data = {k: v for k, v in u.data.items() if k != "aiEnabled"} | {"daily": 5}
        db.commit()
    assert member.get("/api/me").json()["role"] == "creator"
    assert admin.post("/api/account/logout", json={}).is_success
    assert admin.get("/api/admin/users").status_code == 401
    print("Role and gallery checks passed")


if __name__ == "__main__":
    try:
        check()
    finally:
        engine.dispose()
        tmp.cleanup()
