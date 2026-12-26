const { chromium, _electron } = require("playwright");
const assert = require("node:assert/strict");
const path = require("node:path");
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
  p.on("dialog", (d) => {
    errors.push("Unexpected dialog: " + d.message());
    return d.dismiss();
  });
  p.setDefaultTimeout(10000);
  const click = (v) => p.getByText(v, { exact: true }).first().click();
  try {
    // Shared production server. For this run block all possible paid operations in the browser too.
    await p.route("**/api/{confirm,polish}/**", (r) => {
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
    const picker = p.locator(".tool-picker");
    const src = await p.locator(".tile .pic img").first().getAttribute("src");
    const original = src.replace("/thumb/", "/original/");
    await p.locator(".tile .pic").first().click();
    await p.locator(".meta .primary").click();
    await picker.waitFor();
    assert.equal(await picker.locator(".tool-choice").count(), 3);
    assert.equal(await picker.locator("img").getAttribute("src"), src);
    await p.keyboard.press("Escape");
    await p.locator(".detail .cross").click();
    for (const mode of ["视频换人", "动作跟拍"]) {
      await p.locator(".tile .make").first().click();
      await picker.getByRole("button", {name: mode}).click();
      await p.locator(".role-pick img").waitFor();
      assert.equal(await p.locator(".role-pick img").getAttribute("src"), original);
      assert.equal(await p.locator(".tabs .active").first().innerText(), mode);
      assert.equal(await p.locator(".editor:visible").count(), 0);
      await click("奶娃表情包");
    }
    await p.locator(".tile .make").first().click();
    await picker.getByRole("button", { name: "图片动起来" }).click();
    await p.locator(".motion-screen img").waitFor();
    assert.equal(await p.locator(".motion-screen img").getAttribute("src"), original);
    assert.equal(await p.locator(".editor:visible").count(), 0);
    assert.equal(await p.locator(".editor,.manual,.effects").count(), 0);
    assert.doesNotMatch(await p.locator(".workshop").textContent(), /加字|拼接|逐帧编辑|本地特效/);
    await p.locator(".motion-strip img").first().waitFor();
    await p.locator(".motion-strip button").first().click();
    await p.locator(".motion-strip button.selected").first().waitFor();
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
    assert.equal(await p.locator(".times .selected").innerText(), "8 秒");
    assert.doesNotMatch(await p.locator(".motion").innerText(), /¥|费用|积分|额度|算力|技灵|MiniMax|agdr|Astra/i);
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
    await prompt.fill("飘雪");
    assert(await p.locator(".motion .times").isVisible());
    assert(await p.locator(".motion .references").isVisible());
    await click("视频换人");
    assert.equal(
      await p.getByLabel("输出方式").inputValue(),
      "replace",
    );
    assert.equal(await p.locator("option[value=h3]").count(), 0);
    await click("动作跟拍");
    assert.equal(await p.getByLabel("输出方式").inputValue(), "transfer");
    if (!app) {
      await p.setViewportSize({ width: 360, height: 800 });
      assert.equal(
        await p.evaluate(() => document.documentElement.scrollWidth),
        360,
      );
      await p.setViewportSize({ width: 1366, height: 920 });
    }
    await click("图片动起来");
    await p.locator(".motion .generate").waitFor();
    if (!app) {
      for (const [hash, selector] of [
        ["gif", ".motion .generate"],
        ["replace", ".videoGrid aside"],
        ["transfer", ".videoGrid .direction"],
        ["edit", ".motion .generate"],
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
      "three tools, prompt/login, legacy route and video OK",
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
