"""Supplement from public HTML only. Stream over SSH, never store the image library here."""

import re, subprocess, sys, json, hashlib, urllib.robotparser, os
from bs4 import BeautifulSoup
from .sync import SITE, Fetcher


class SiteSync:
    def __init__(self):
        self.f = Fetcher()
        self.rule = urllib.robotparser.RobotFileParser()
        self.rule.parse(self.f.load(SITE + "/robots.txt", 100000).decode().splitlines())

    def load(self, path):
        if (
            not self.rule.can_fetch("OnlyNaiwas", SITE + path)
            or not re.fullmatch(r"/[\w/?=&.-]+", path)
            or ".." in path
        ):
            raise PermissionError(path)
        return self.f.load(SITE + path, 32000000)

    def page(self, path):
        return BeautifulSoup(self.load(path), "html.parser")

    def slugs(self, doc):
        return {
            a["href"].split("/")[-1]
            for a in doc.select('a[href^="/zh/memes/"]')
            if re.fullmatch("/zh/memes/[-a-zA-Z0-9_]+", a["href"])
        }

    def pages(self, path):
        seen = set()
        while path and path not in seen:
            seen.add(path)
            doc = self.page(path)
            yield doc
            a = doc.select_one('a[rel=next],a[aria-label*="下一页"]')
            path = a["href"] if a and a["href"].startswith("/zh/") else None

    def main(self, host):
        ssh = ["ssh", "-T", "-o", "StrictHostKeyChecking=yes", "-o", "BatchMode=yes", host]
        prefix = "cd /opt/onlynaiwas/site && umask 077 && ../runtime/bin/python "
        existing = set(
            subprocess.check_output(
                ssh
                + [
                    prefix
                    + "-c \"from app.sync import *;print(*[p.stem for p in receipts.glob('ui-*.json')])\""
                ]
            )
            .decode()
            .split()
        )
        proc = subprocess.Popen(ssh + [prefix + "-m app.sync pipe"], stdin=subprocess.PIPE)

        def send(x, b=b""):
            proc.stdin.write(json.dumps(x).encode() + b"\n" + b)
            proc.stdin.flush()

        doc = self.page("/zh/assets/transparent-png")
        anchors = doc.select('a[data-asset-character][href$=".png"]')
        for a in sorted(anchors, key=lambda a: not a["href"].endswith("front.png")):
            path = a["href"]
            m = re.fullmatch(
                r"/brand/character-asset-files/([a-f0-9]{64})/(front|side|back)\.png", path
            )
            if not m:
                continue
            cid = a["data-asset-character"]
            if cid == "poo":
                continue
            key = "ui-" + cid + "-" + m[2]
            if key in existing:
                continue
            label = (
                re.sub(
                    r"下载|正面.*|侧面.*|背面.*|透明.*", "", a.get("aria-label", "")
                ).strip()
                or cid
            )
            try:
                raw = self.load(path)
                if hashlib.sha256(raw).hexdigest() != m[1]:
                    raise ValueError("mismatch")
                send(
                    dict(
                        stableID=key,
                        ui=True,
                        view=m[2],
                        file=path,
                        series={"label": {"zh": label}},
                        title={"zh": label},
                        bytes=len(raw),
                        sha256=m[1],
                        rightsUnknown=True,
                        sourceURLs=[SITE + "/zh/assets/transparent-png#character-" + cid],
                    ),
                    raw,
                )
                existing.add(key)
            except PermissionError:
                raise
            except Exception as e:
                print(key, type(e).__name__, flush=True)
        topics = {}
        observed = {}
        for url in ["/zh/memes", "/zh/memes?format=animated"]:
            observed[url] = sorted(set().union(*(self.slugs(d) for d in self.pages(url))))
        for a in self.page("/zh/topics").select('a.topic-tile[href^="/zh/topics/"]'):
            name = re.sub(r"\d+$", "", a.get_text(strip=True))
            try:
                topics[name] = sorted(set().union(*(self.slugs(d) for d in self.pages(a["href"]))))
            except PermissionError:
                raise
            except Exception as e:
                print(name, type(e).__name__)
        send(dict(topics=topics, observed=observed))
        proc.stdin.close()
        sys.exit(proc.wait())


site_sync = SiteSync()
load = site_sync.load
page = site_sync.page
slugs = site_sync.slugs
pages = site_sync.pages
main = site_sync.main


if __name__ == "__main__":
    main(sys.argv[1])
