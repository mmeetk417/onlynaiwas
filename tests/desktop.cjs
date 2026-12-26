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
    await web.locator(".avatar").click();
    for (const view of [p, web]) {
      const card = view.locator('.profile .card').filter({
        has:view.locator('img[src*="'+record.file+'"]')
      });
      await card.getByText("预览", {exact:true}).click();
      const img=view.locator(".work-preview img");
      await img.evaluate(i=>i.decode());
      assert.equal(await img.getAttribute("src"), "/api/file/"+record.file);
      assert.equal(await view.getByText("继续编辑").count(),0);
    }
    await p.screenshot({ path: "tests/out/installed.png" });
    console.log("installed: shared login, favorites and read-only work preview passed");
  } finally {
    await app.close();
    await b.close();
  }
})().catch((e) => {
  console.log(e.message.slice(0, 500));
  process.exitCode = 1;
});
