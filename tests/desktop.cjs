const { _electron, chromium } = require("playwright"),
  path = require("path"),
  assert = require("assert");
const { credentials, record } = require("./private.cjs").read();
async function login(p) {
  await p.locator(".tile").first().waitFor();
  if (!(await p.locator(".avatar").count())) {
    await p.locator(".login").click();
    await p.locator(".signin input").nth(0).fill(credentials.name);
    await p.locator(".signin input").nth(1).fill(credentials.password);
    await p.locator(".signin .primary").click();
  }
  await p.locator(".avatar").waitFor();
}
(async () => {
  const b = await chromium.launch({ channel: "msedge" });
  const app = await _electron.launch({
    executablePath: path.resolve(process.argv[2]),
    args: ["--user-data-dir=" + path.resolve(".cache", "test-installed")],
  });
  try {
    const web = await b.newPage();
    await web.goto("http://127.0.0.1:18080/");
    await login(web);
    const p = await app.firstWindow();
    p.setDefaultTimeout(12000);
    p.on("pageerror", (e) => console.log(e.message.slice(0, 120)));
    p.on("response", (r) => {
      if (r.status() >= 400)
        console.log(r.status(), new URL(r.url()).pathname.slice(0, 30));
    });
    await login(p);
    assert.strictEqual(await p.locator("a.client").count(), 0);
    await p.locator(".avatar").click();
    await p.locator(".profile .card").first().waitFor();
    await p.getByText("收藏", { exact: true }).click();
    await p.locator('.profile .card img[src*="' + record.fav + '"]').waitFor();
    await p.getByText("作品", { exact: true }).click();
    await p
      .locator(".profile .card")
      .filter({ has: p.getByText(/PNG ·/) })
      .first()
      .getByText("继续编辑")
      .click();
    const ta = p.locator('.props textarea[placeholder="输入文字"]');
    await p.locator(".layers button").first().click();
    const next = "桌面端 " + Date.now().toString().slice(-4);
    await ta.fill(next);
    await p.getByText("保存成品", { exact: true }).click();
    await p.getByText("成品和可编辑图层已保存").waitFor();
    await p.waitForTimeout(650);
    await p.getByText("复制", { exact: true }).click();
    await p.getByText("已复制", { exact: true }).waitFor();
    await p.waitForTimeout(3600);
    await p.screenshot({ path: "tests/out/installed.png" });
    await web.reload();
    await web.locator(".avatar").click();
    await web.getByText("继续编辑", { exact: true }).first().click();
    await web.locator(".layers button").first().click();
    assert.equal(
      await web.locator('.props textarea[placeholder="输入文字"]').inputValue(),
      next,
    );
    console.log(
      "installed: shared login, favorites, editable layers, save, clipboard, web refresh passed",
    );
  } finally {
    await app.close();
    await b.close();
  }
})().catch((e) => {
  console.log(e.message.slice(0, 500));
  process.exitCode = 1;
});
