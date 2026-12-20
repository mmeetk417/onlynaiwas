const { chromium } = require("playwright"),
  assert = require("assert");
(async () => {
  const b = await chromium.launch({ channel: "msedge" });
  try {
    const p = await b.newPage({
      viewport: { width: 1340, height: 920 },
      acceptDownloads: true,
    });
    p.setDefaultTimeout(18000);
    p.on("pageerror", (e) => console.log("error", e.message));
    p.on("response", (r) => {
      if (r.status() >= 400)
        console.log("HTTP", r.status(), new URL(r.url()).pathname);
    });
    await p.goto("http://127.0.0.1:18080/");
    await p.locator(".tile img").first().waitFor();
    await p.getByText("奶娃创意工坊", { exact: true }).first().click();
    await p.getByText("替换视频人物", { exact: true }).click();
    await p
      .locator('input[accept*="video/mp4"]')
      .setInputFiles("tests/out/shapes.mp4");
    await p.locator(".poster").first().waitFor();
    const src = await p.locator("video").first().getAttribute("src");
    const range = await p.evaluate(async (url) => {
      const r = await fetch(url, { headers: { Range: "bytes=0-127" } });
      return [r.status, (await r.arrayBuffer()).byteLength];
    }, src);
    console.log("Range", range);
    assert.deepEqual(range, [206, 128]);
    await p.locator(".videoGrid aside select").first().selectOption("gif");
    const inputs = p.locator(".videos input[type=number]");
    await inputs.nth(0).fill("1");
    await inputs.nth(1).fill("3");
    await p.locator(".videoGrid aside select").nth(1).selectOption("240");
    await p.locator(".videoGrid aside select").nth(2).selectOption("8");
    await p.locator(".videos summary").click();
    await p.locator(".videos details input").nth(2).fill("0.8");
    await p.getByText("本地编码", { exact: true }).click();
    await p.waitForTimeout(7000);
    console.log(
      "job",
      (await p.locator(".job").allTextContents()).join("").slice(-110),
    );
    await p.screenshot({ path: "tests/out/video.png" });
    const button = p.getByText("下载 GIF", { exact: true });
    await button.waitFor();
    const dl = p.waitForEvent("download");
    await button.click();
    await (await dl).saveAs("tests/out/video.gif");
    await p.getByText("回工坊配字", { exact: true }).click();
    await p.locator("canvas").waitFor();
    console.log("video to gif & import OK");
  } finally {
    await b.close();
  }
})().catch((e) => {
  console.log(e.message.slice(0, 400));
  process.exitCode = 1;
});
