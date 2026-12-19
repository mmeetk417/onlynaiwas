"""Production read/private-account regression. Never confirms an AI request."""

import httpx, os, secrets, json, io, sys
from PIL import Image


def test(host="http://127.0.0.1:18080"):
    def client():
        c = httpx.Client(
            base_url=host + "/api/",
            headers={"X-Only": "1"},
            trust_env=False,
            timeout=25,
        )
        assert c.get("me").status_code == 200
        return c

    a, b = client(), client()

    def get(path, **params):
        return a.get(path, params=params).raise_for_status().json()

    def post(c, path, **data):
        return c.post(path, json=data).raise_for_status().json()

    def user():
        return {"name": "qa_" + secrets.token_hex(5), "password": secrets.token_hex(16)}

    u = user()
    assert post(a, "account/register", **u)["daily"] == 0
    assert b.post("account/register", json=u).status_code == 409
    assert (
        b.post("account/login", json={**u, "password": "invalid-xx"}).status_code == 400
    )
    post(b, "account/register", **user())
    values = get("me")
    assert values["total"] > 100
    assert get("browse", q="奶史") == get("browse", q="奶屎")
    print("aliases", get("browse", q="奶史")["count"])
    for facet in ["role", "fmt", "mood", "topic"]:
        for k, n in values["facets"][facet].items():
            r = get("browse", **{facet: k})
            assert n == r["count"], (facet, k, n, r["count"])
        print(facet, len(values["facets"][facet]))
    trial = get("browse", topic="跳舞", fmt="GIF", role="奶蛙")
    print("combined", trial["count"])
    assert trial["count"] > 0
    for x in trial["list"][:4]:
        i = Image.open(
            io.BytesIO(
                a.get("original/" + x["id"] + "?download=true")
                .raise_for_status()
                .content
            )
        )
        assert i.n_frames > 1 and i.format == "GIF"
        assert get("source/" + x["id"])["frames"] == i.n_frames
    s = a.get("original/ui-frog-front")
    assert "A" in Image.open(io.BytesIO(s.content)).mode
    r = post(a, "create", q="帮我做一张奶娃躺在床上不想上早八的表情包，配一句抽象文案")
    print(get("source/" + r["target"])["title"]["zh"], r["lines"][0])
    assert post(
        a, "create", q="帮我做一张奶娃躺在床上不想上早八的表情包，配一句抽象文案"
    )["cached"]
    assert (
        post(
            a, "create", q="只要文案", base=r["target"], method="deepseek", confirm=True
        )["mode"]
        == "本地规则"
    )
    assert (
        post(a, "create", q="AI生图", method="image", confirm=True)["mode"]
        == "本地规则"
    )
    print("local cache and fallback OK")
    raw = io.BytesIO()
    Image.new("RGB", (180, 160), "green").save(raw, "PNG")

    def upload():
        return a.post("upload", content=raw.getvalue()).raise_for_status().json()["id"]

    file = upload()
    assert upload() == file
    work = post(
        a, "save", doc={"frames": [{"id": file}], "layers": []}, title="qa", out=file
    )
    assert b.get("file/" + file).status_code == 404
    assert b.delete("item/" + work["id"]).status_code == 404
    assert b.post("save", json=work).status_code == 404
    assert b.get("library").json()["works"] == []
    assert a.delete("item/" + work["id"]).status_code == 200
    assert a.post("upload", content=b"<html>fake</html>").status_code == 422
    v = (
        a.post("upload?video=true", content=open("tests/out/shapes.mp4", "rb").read())
        .raise_for_status()
        .json()["id"]
    )
    d = dict(mode="gif", start=1, end=2, nonce=secrets.token_hex(16), video=v)
    j = post(a, "jobs", **d)
    assert b.get("jobs/" + j["id"]).status_code == 404
    assert b.post("resume/" + j["id"], json={}).status_code == 404
    assert post(a, "jobs", **d)["id"] == j["id"]
    assert (
        a.post("jobs", json=dict(d, mode="lite", end=5.5, character=file)).status_code
        == 403
    )
    print("private files/works/tasks and default deny passed")
    change = secrets.token_hex(14)
    post(a, "account/password", old=u["password"], password=change)
    post(a, "account/logout")
    assert a.post("account/login", json=u).status_code == 400
    post(a, "account/login", name=u["name"], password=change)
    post(a, "account/profile", avatar="ui-egg-front", nick="临时测试")
    print("account management passed")


if __name__ == "__main__":
    test()
