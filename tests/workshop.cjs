const { chromium } = require("playwright"),
  assert = require("assert"),
  { read } = require("./private.cjs");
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
  const dl = async (path) => {
    const promise = p.waitForEvent("download", { timeout: 60000 });
    await click("导出");
    await (await promise).saveAs("tests/out/" + path);
  };
  try {
    await p.goto("http://127.0.0.1:18080/");
    await p.locator(".tile").first().waitFor();
    await click("奶娃创意工坊");
    await p
      .locator(".props textarea")
      .first()
      .fill("帮我做一张奶娃躺在床上不想上早八的表情包，配一句抽象文案");
    await click("创作");
    const input = p.getByPlaceholder("输入文字");
    await input.waitFor();
    assert((await input.inputValue()).includes("早八"));
    console.log("assistant placed editable text");
    await p.screenshot({ path: "tests/out/assistant.png" });
    await click("存草稿");
    const { credentials } = read();
    await p.locator(".signin input").first().fill(credentials.name);
    await p.locator(".signin input").last().fill(credentials.password);
    const save = p.waitForResponse((r) => r.url().endsWith("/api/save"));
    await p.locator(".signin .primary").click();
    assert.equal((await save).status(), 200);
    await p.waitForTimeout(300);
    assert((await input.inputValue()).includes("早八"));
    await p.locator(".stickers button").first().click();
    await p.locator(".layers .row").nth(1).waitFor();
    await p.keyboard.press("Control+z");
    await p.keyboard.press("Control+y");
    await p.locator(".layers .row").nth(1).waitFor();
    await p.locator("select.push").selectOption("jpg");
    await dl("layers.jpg");
    await click("制作 GIF");
    await click("多张图拼接 / 逐帧编辑");
    await p.locator(".picker button").first().click();
    await p.locator(".frames button").nth(1).waitFor();
    await p.getByTitle("前移").click();
    await p.locator(".stage .short").fill("240");
    await dl("two.gif");
    console.log("guest, draft, sticker, history, JPG, ordered GIF passed");
    await click("替换视频人物");
    await p
      .locator('input[accept*="video/mp4"]')
      .setInputFiles("tests/out/shapes.mp4");
    await p.locator(".poster").first().waitFor();
    await click("叠字 / 贴纸");
    await click("加字");
    await input.fill("本地视频");
    await click("应用到视频");
    await click("本地编码");
    await p.getByText("下载 MP4", { exact: true }).waitFor({ timeout: 45000 });
    const mp = p.waitForEvent("download");
    await click("下载 MP4");
    await (await mp).saveAs("tests/out/layers.mp4");
    await click("编辑结果");
    await p.getByTitle("下一帧").click();
    await p.waitForTimeout(3800);
    await p.evaluate(() => scrollTo(0, 0));
    await p.screenshot({ path: "tests/out/compare.png" });
    console.log("overlay MP4 and side by side passed");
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
