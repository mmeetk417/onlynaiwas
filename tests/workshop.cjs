const { chromium } = require("playwright"),
  assert = require("assert");
(async () => {
  const b = await chromium.launch({ channel: "msedge" });
  const p = await b.newPage({
    acceptDownloads: true,
    viewport: { width: 1380, height: 920 },
  });
  p.setDefaultTimeout(17000);
  p.on("dialog", (d) => d.accept());
  p.on("pageerror", (e) => console.log("pageerror", e.message.slice(0, 100)));
  p.on("response", (r) => {
    if (r.status() >= 400)
      console.log(r.status(), r.url().split("/").at(-1).slice(0, 24));
  });
  const click = (txt) => p.getByText(txt, { exact: true }).first().click();
  try {
    await p.goto("http://127.0.0.1:18080/");
    await p.locator(".tile").first().waitFor();
    await click("奶娃创意工坊");
    assert.deepEqual(await p.locator(".toolhead .tabs button").allTextContents().then(ts => ts.map(t=>t.trim())),
      ["图片动起来", "视频换人", "动作跟拍"]);
    assert.equal(await p.locator(".manual,.effects,.editor").count(),0);
    await click("视频换人");
    await p
      .locator('input[accept*="video/mp4"]')
      .setInputFiles("tests/out/shapes.mp4");
    await p.locator(".poster").first().waitFor();
    assert.equal(await p.getByText("叠字 / 贴纸").count(), 0);
    await p.getByLabel("输出方式").selectOption("mp4");
    await click("本地编码");
    await p.getByText("下载 MP4", { exact: true }).waitFor({ timeout: 45000 });
    const mp = p.waitForEvent("download");
    await click("下载 MP4");
    await (await mp).saveAs("tests/out/trimmed.mp4");
    await click("截取结果");
    await p.getByTitle("下一帧").click();
    await p.waitForTimeout(3800);
    await p.evaluate(() => scrollTo(0, 0));
    await p.screenshot({ path: "tests/out/compare.png" });
    console.log("trim MP4 and side by side passed");
  } catch (e) {
    console.log(await p.locator(".toast").allTextContents());
    await p.screenshot({ path: "tests/out/issue.png" });
    throw e;
  } finally {
    await b.close();
  }
})().catch((e) => {
  console.log(e.message.slice(0, 450));
  process.exitCode = 1;
});
