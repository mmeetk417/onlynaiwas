// Read-only smoke tests. Pass a loopback SSH forward to test before DNS activation.
const { _electron, chromium } = require("playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const http = require("node:http");
const { spawn } = require("node:child_process");
const { setTimeout: delay } = require("node:timers/promises");
const cloud = "https://47.98.170.34";
const port = Number(process.argv[2] || 0);
fs.mkdirSync(".cache", {recursive:true});
const profile = fs.mkdtempSync(path.resolve(".cache", "public-test-"));
fs.writeFileSync(path.join(profile, "server.txt"), "http://127.0.0.1:18080");

fs.writeFileSync(path.join(profile, "server-v2.txt"), "https://onlynaiwas.top");

async function gallery(page, started) {
  await page.locator(".tile").first().waitFor({timeout: port ? 25000 : 60000});
  await page.waitForFunction(() => Array.from(document.querySelectorAll(".tile img")).some(i => i.naturalWidth > 0));
  console.log(await page.title(), "gallery items", await page.locator(".tile").count(),
              "first visible image check after", Date.now() - started, "ms");
}
async function main() {
  let bridge, browser, desktop, portable, p;
  try {
    let origin = cloud;
    if (port) {
      bridge = http.createServer((req, res) => {
        if (req.method !== "GET" && req.method !== "HEAD") return res.writeHead(405).end();
        const upstream = http.request({
          hostname: "127.0.0.1", port, path: req.url, method: req.method,
          headers: {...req.headers, host: "onlynaiwas.top", "x-forwarded-proto": "https"},
        }, r => {res.writeHead(r.statusCode, r.headers); r.pipe(res);});
        upstream.on("error", () => res.writeHead(502).end());
        req.pipe(upstream);
      });
      await new Promise(resolve => bridge.listen(0, "127.0.0.1", resolve));
      origin = "http://127.0.0.1:" + bridge.address().port;
    }
    browser = await chromium.launch({channel:"msedge"});
    const page = await browser.newPage({viewport:{width:390,height:844}});
    const webStarted = Date.now();
    await page.goto(origin, {waitUntil:"domcontentloaded",timeout:60000});
    await gallery(page, webStarted);
    assert.equal(await page.locator("a.client").getAttribute("href"), "/download/OnlyNaiwas-1.1.0-x64.exe");
    const desktopStarted = Date.now();
    if (process.argv[3]) {
      // The portable launcher does not forward the child Electron process's stderr.
      const file = path.join(profile, "DevToolsActivePort");
      portable = spawn(path.resolve(process.argv[3]), [
        "--user-data-dir="+profile, "--remote-debugging-port=0", "--remote-debugging-address=127.0.0.1",
      ], {stdio:"ignore"});
      for (let n=0; n<300 && !fs.existsSync(file) && portable.exitCode === null; n++) await delay(100);
      const debugPort = Number(fs.readFileSync(file,"utf8").split("\n")[0]);
      desktop = await chromium.connectOverCDP("http://127.0.0.1:"+debugPort);
      const context = desktop.contexts()[0];
      p = context.pages()[0] || await context.waitForEvent("page");
      await p.waitForURL("naiwa://app/**");
    } else {
      desktop = await _electron.launch({
        executablePath:path.resolve("release/win-unpacked/Only奶娃s.exe"),
        args:["--user-data-dir="+profile],
      });
      p = await desktop.firstWindow();
    }
    await p.waitForLoadState("domcontentloaded");
    assert.equal(await p.evaluate(() => window.naiwa.server()), cloud);
    for (const bad of ["http://47.98.170.34", "https://47.98.170.34:8443", "http://onlynaiwas.top", "https://onlynaiwas.top.invalid", "https://onlynaiwas.top:8443"]) {
      await assert.rejects(p.evaluate(url => window.naiwa.setServer(url), bad));
    }
    if (port) {
      await p.locator('[title="服务器地址"]').click();
      await p.getByRole("textbox",{name:"服务器地址"}).fill(origin);
      await p.getByText("保存并重连").click();
    }
    await gallery(p, desktopStarted);
    assert.equal(await p.evaluate(async () => (await (await fetch("/api/me")).json()).role), "guest");
    assert.equal(await p.locator('.tile [title="收藏"], .tile [title="进入工坊"]').count(), 0);
    assert.equal(await p.locator("a.client").count(), 0);
    assert.equal(await p.evaluate(() => window.naiwa.server()), origin);
    console.log(port ? "Origin via SSH passed. Public DNS/TLS not tested." : "Public HTTPS passed.");
  } finally {
    if (portable && p && !p.isClosed()) await p.close();
    await desktop?.close();
    await browser?.close();
    bridge?.close();
    bridge?.closeAllConnections();
  }
}
main().catch(e => {console.error(e);process.exitCode=1;});
