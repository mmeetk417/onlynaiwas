const { chromium, _electron } = require("playwright");
const assert = require("node:assert/strict");
const path = require("node:path");
const fs = require("node:fs");
const client = process.argv[2];
async function test() {
  const app = client
    ? await _electron.launch({
        executablePath: path.resolve(client),
        args: ["--user-data-dir=" + path.resolve(".cache", "motion-smoke")],
      })
    : null;
  const browser = client ? null : await chromium.launch({ channel: "msedge" });
  const p = client
    ? await app.firstWindow()
    : await browser.newPage({
        viewport: { width: 1366, height: 920 },
        acceptDownloads: true,
      });
  const errors = [];
  let upstream = 0;
  p.on("pageerror", (e) => errors.push(e.message));
  p.on("dialog", (d) => d.accept());
  p.setDefaultTimeout(10000);
  const click = (v) => p.getByText(v, { exact: true }).first().click();
  try {
    // Shared production server. For this run block all possible paid operations in the browser too.
    await p.route("**/api/confirm/**", (r) => {
      upstream++;
      return r.abort();
    });
    await p.route("**/api/create", (r) => {
      upstream++;
      return r.abort();
    });
    if (!app) await p.goto("http://127.0.0.1:18080/");
    await p.locator(".tile img").first().waitFor();
    await click("静态图");
    await p.waitForTimeout(600);
    await p.locator(".tile .make").first().click();
    await p.locator(".stage .controls small").first().waitFor();
    await click("制作 GIF");
    await p.locator(".motion-screen img").waitFor();
    await p.locator(".motion-strip img").first().waitFor();
    const batch = await p
      .locator(".motion-strip img")
      .first()
      .getAttribute("src");
    await click("换一批");
    await p.waitForFunction(
      (src) =>
        document.querySelector(".motion-strip img").getAttribute("src") !== src,
      batch,
    );
    assert.equal(await p.locator(".frames:visible,.props:visible").count(), 0);
    const prompt = p.getByLabel("动作描述");
    await prompt.fill("握拳，抬头目视前方");
    await p.locator(".motion .generate").click();
    await p.locator(".signin input").first().waitFor();
    await p.locator(".signin .cross").first().click();
    assert.equal(await prompt.inputValue(), "握拳，抬头目视前方");
    await click("8 秒");
    assert.match(await p.locator(".generate").textContent(), /8 积分/);
    await click("5 秒");
    await p.waitForTimeout(500);
    await p.screenshot({
      path: "tests/out/" + (app ? "motion-installed" : "motion") + ".png",
      fullPage: true,
    });
    if (!app) {
      for (const width of [1024, 850, 390, 360, 320]) {
        await p.setViewportSize({ width, height: 844 });
        await p.waitForTimeout(130);
        const layout = await p.evaluate(() => [
          document.documentElement.scrollWidth,
          Array.from(document.querySelectorAll(".motion img")).filter(
            (i) => i.complete && !i.naturalWidth,
          ).length,
        ]);
        assert.deepEqual(layout, [width, 0]);
        if (width === 390)
          await p.screenshot({
            path: "tests/out/motion-phone.png",
            fullPage: true,
          });
      }
      await p.setViewportSize({ width: 1366, height: 920 });
    }
    // Browser-drawn test card for the free path, no third-party picture is sent to a provider.
    const fixture = await p.evaluate(() => {
      const c = document.createElement("canvas");
      c.width = 360;
      c.height = 270;
      const g = c.getContext("2d");
      g.fillStyle = "#263661";
      g.fillRect(0, 0, c.width, c.height);
      g.fillStyle = "#fdde67";
      g.beginPath();
      g.arc(200, 124, 78, 0, Math.PI * 2);
      g.fill();
      g.fillStyle = "#263661";
      g.beginPath();
      g.arc(232, 96, 66, 0, Math.PI * 2);
      g.fill();
      return c.toDataURL().split(",")[1];
    });
    await p
      .locator(".motion input[type=file]")
      .setInputFiles({
        name: "moon.png",
        mimeType: "image/png",
        buffer: Buffer.from(fixture, "base64"),
      });
    await p.getByText("moon.png", { exact: true }).waitFor();
    await prompt.fill("让画面飘雪");
    await click("免费生成 GIF");
    await p.getByText("下载 GIF", { exact: true }).waitFor();
    const out = path.resolve(
      "tests/out/motion-" + (app ? "desktop" : "edge") + ".gif",
    );
    if (app) {
      await app.evaluate(({ dialog }, target) => {
        dialog.showSaveDialog = async () => ({
          canceled: false,
          filePath: target,
        });
      }, out);
      await click("下载 GIF");
      await p.getByText("已保存", { exact: true }).waitFor();
    } else {
      const dl = p.waitForEvent("download");
      await click("下载 GIF");
      await (await dl).saveAs(out);
    }
    assert.equal(fs.readFileSync(out).subarray(0, 3).toString(), "GIF");
    await click("加字 / 贴纸");
    await p.locator(".frames button").first().waitFor();
    await click("加字");
    await p.getByPlaceholder("输入文字").fill("今晚有雪");
    await click("预览");
    await p.locator(".pop img.full").waitFor();
    await p.locator(".pop .cross").first().click();
    await click("替换视频人物");
    assert.equal(
      await p.locator(".videoGrid aside select").first().inputValue(),
      "lite",
    );
    assert.equal(await p.locator("option[value=h3]").count(), 0);
    await click("编辑图片");
    await p.locator(".editor").waitFor();
    if (!app) {
      for (const [hash, selector] of [
        ["gif", ".motion .generate"],
        ["replace", ".videoGrid aside"],
        ["edit", ".editor .stage"],
      ]) {
        await p.goto("http://127.0.0.1:18080/#" + hash);
        await p.reload();
        await p.locator(selector).waitFor();
      }
    }
    assert.equal(upstream, 0);
    assert.deepEqual(errors, []);
    console.log(
      app ? "installed" : "Edge",
      "canvas, prompt/login, local GIF, editor roundtrip, video OK",
      fs.statSync(out).size,
    );
  } catch (e) {
    console.log(
      (await p.locator(".toast,[role=alert]").allTextContents())
        .join(",")
        .slice(0, 240),
    );
    await p.screenshot({ path: "tests/out/issue-motion.png" });
    throw e;
  } finally {
    if (app) await app.close();
    if (browser) await browser.close();
  }
}
test().catch((e) => {
  console.log(e.message.slice(0, 500));
  process.exitCode = 1;
});
