const { chromium } = require("playwright"),
  assert = require("assert"),
  fs = require("fs"),
  crypto = require("crypto");
(async () => {
  const b = await chromium.launch({ channel: "msedge" });
  try {
    const p = await b.newPage({ acceptDownloads: true });
    await p.goto("http://127.0.0.1:18080/");
    const dl = p.waitForEvent("download", { timeout: 30000 });
    await p.locator("a.client").click();
    const file = await dl;
    assert.strictEqual(file.suggestedFilename(), "OnlyNaiwas-1.1.0-x64.exe");
    const out = "tests/out/" + file.suggestedFilename();
    await file.saveAs(out);
    const hash = (x) =>
      crypto.createHash("sha256").update(fs.readFileSync(x)).digest("hex");
    assert.strictEqual(hash(out), hash("release/" + file.suggestedFilename()));
    console.log("installer matches, bytes", fs.statSync(out).size);
  } finally {
    await b.close();
  }
})().catch((e) => {
  console.log(e.message.slice(0, 300));
  process.exitCode = 1;
});
