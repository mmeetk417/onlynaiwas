"""Read-only readiness checks for the two public hostnames. No private fallback."""
import argparse
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

import httpx

root = Path(__file__).resolve().parents[1]
host = "https://onlynaiwas.top"


def check():
    with httpx.Client(base_url=host, headers={"X-Only": "1"}, trust_env=False, timeout=15) as c:
        health = c.get("/api/health").raise_for_status().json()
        if health.get("ok") is not True or health.get("assets", 0) <= 0:
            raise ValueError("健康检查未通过")
        redirect = c.get("https://www.onlynaiwas.top/api/health")
        if not redirect.is_redirect or redirect.headers.get("location") != host + "/api/health":
            raise ValueError("www 跳转未生效")
        if "<title>Only奶娃s</title>" not in c.get("/").raise_for_status().text:
            raise ValueError("首页未返回预期内容")
        c.get("/api/me").raise_for_status()
        items = c.get("/api/browse").raise_for_status().json()["list"]
        image = c.get("/api/thumb/" + quote(items[0]["id"], safe="")).raise_for_status()
        if not image.headers.get("content-type", "").startswith("image/") or not image.content:
            raise ValueError("缩略图读取失败")
        for suffix in ("x64", "portable-x64"):
            name = f"OnlyNaiwas-1.1.0-{suffix}.exe"
            with (root / "release" / name).open("rb") as f:
                sample = f.read(4096)
            with c.stream("GET", "/download/" + name, headers={"Range": "bytes=0-4095"}) as r:
                r.raise_for_status()
                if next(r.iter_bytes(4096), None) != sample:
                    raise ValueError(name + " 文件头不一致")
        return f"通过。HTTPS、www 跳转、首页、图库（{len(items)} 项）、缩略图、两个 EXE 前 4096 字节均正常。"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--wait-minutes", type=int, default=0)
    args = parser.parse_args()
    deadline = time.monotonic() + args.wait_minutes * 60
    report = root / ".cache" / "public-ready.txt"
    report.parent.mkdir(exist_ok=True)
    while True:
        try:
            msg, passed = check(), True
        except (ValueError, IndexError, KeyError, OSError, httpx.HTTPError) as exc:
            msg, passed = f"未通过。{type(exc).__name__} {str(exc)[:180]}", False
        line = f"{datetime.now():%Y-%m-%d %H:%M:%S}  {msg}"
        report.write_text(line + "\n", encoding="utf-8")
        print(line, flush=True)
        if passed:
            break
        if time.monotonic() >= deadline:
            raise SystemExit(1)
        time.sleep(min(120, max(0, deadline - time.monotonic())))
