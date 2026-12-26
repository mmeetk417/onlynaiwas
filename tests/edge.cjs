const { chromium } = require("playwright"),
  fs = require("fs"),
  assert = require("assert"),
  crypto = require("crypto");
const host = "http://127.0.0.1:18080";
const out = "tests/out/";
fs.mkdirSync(out, { recursive: true });
const creds = () => ({
  name: "check_" + crypto.randomBytes(5).toString("hex"),
  password: crypto.randomBytes(16).toString("hex"),
});
const test = async () => {
  const browser = await chromium.launch({ channel: "msedge" });
  const ctx = await browser.newContext({
    viewport: { width: 1440, height: 960 },
    acceptDownloads: true,
  });
  const p = await ctx.newPage();
  p.setDefaultTimeout(12000);
  const txt = (v) => p.getByText(v, { exact: true }).first();
  const btn = (v) => p.getByRole("button", { name: v, exact: true }).first();
  p.on("pageerror", (err) =>
    console.log("pageerror", err.message.slice(0, 200)),
  );
  p.on("response", (r) => {
    if (r.status() >= 400)
      console.log("HTTP", r.status(), new URL(r.url()).pathname.slice(0, 50));
  });
  p.on("dialog", async (d) => d.accept());
  const capture = async (name) => {
    await p.waitForTimeout(520);
    console.log(
      name,
      await p.evaluate(() => [
        innerWidth,
        document.documentElement.scrollWidth,
        Array.from(document.images).filter((i) => i.complete && !i.naturalWidth)
          .length,
      ]),
    );
    await p.screenshot({ path: out + name + ".png" });
  };
  try {
    await p.goto(host);
    await p.locator(".tile img").first().waitFor();
    await capture("home");
    await p.setViewportSize({ width: 390, height: 844 });
    await capture("phone");
    await p.setViewportSize({ width: 1360, height: 880 });
    const credentials = creds();
    await btn("登录").click();
    await txt("没有账号？去注册").click();
    await p.locator(".signin input").nth(0).fill(credentials.name);
    await p.locator(".signin input").nth(1).fill(credentials.password);
    await btn("注册并登录").click();
    await p.locator(".avatar").waitFor();
    console.log("registered");
    await p.getByLabel("搜索表情包").fill("生气又不敢说话");
    await btn("搜索").click();
    await p.locator(".hint").waitFor();
    await txt("静态图").click();
    await p.waitForTimeout(500);
    await p.locator(".tile .pic").first().click();
    await p.keyboard.press("ArrowRight");
    await p.keyboard.press("ArrowLeft");
    await p.locator(".meta .row button:has(svg.lucide-heart)").click();
    await p.locator(".meta .red").waitFor();
    await p.locator(".meta .primary").click();
    await p.locator(".tool-picker").getByRole("button", {name: "图片动起来"}).click();
    await p.locator(".motion-screen img").waitFor();
    assert.equal(await p.locator(".editor,.manual,.effects").count(), 0);
    await capture("studio");
    // Seed an old-format PNG work for the read-only library and cross-client tests.
    await p.evaluate(async () => {
      const c = document.createElement("canvas");
      c.width = c.height = 128;
      const ctx = c.getContext("2d");
      ctx.fillStyle = "#fdde67";
      ctx.fillRect(0, 0, 128, 128);
      const img = await fetch("/api/upload", {method:"POST", headers:{"X-Only":"1"},
        body:await new Promise(resolve=>c.toBlob(resolve))});
      if (!img.ok) throw Error("fixture upload failed");
      const {id} = await img.json();
      const doc = {w:128,h:128,frames:[{id,w:128,h:128,x:.5,y:.5,z:1}],layers:[],log:[]};
      const r = await fetch("/api/save", {method:"POST",headers:{"X-Only":"1","Content-Type":"application/json"},
        body:JSON.stringify({title:"测试作品",doc,out:id})});
      if (!r.ok) throw Error("fixture save failed");
    });
    await p.setViewportSize({ width: 390, height: 844 });
    await p.waitForTimeout(3600);
    await capture("phone-studio");
    const record = await p.evaluate(async () => {
      const lib = await (await fetch("/api/library")).json();
      return {
        fav: lib.favs[0].id,
        id: lib.works[0].id,
        file: lib.works[0].out,
      };
    });
    const { safeStorage } = require("./private.cjs");
    safeStorage({ credentials, record });
    console.log("saved", record.fav);
    await p.setViewportSize({ width: 1360, height: 880 });
    await btn("奶娃表情包").click();
    await p.locator(".formats").getByText("GIF", { exact: true }).click();
    await p.waitForTimeout(750);
    await p.locator(".tile .pic:has(b)").first().click();
    assert.equal(await p.locator(".meta .primary").count(), 0);
    const gif = p.waitForEvent("download", { timeout: 120000 });
    await p.locator(".meta .btn").click();
    await (await gif).saveAs(out + "animated.gif");
    console.log("Original GIF downloaded");
  } catch (e) {
    await capture("failure");
    console.log(
      (await p.locator(".toast").allTextContents()).join().slice(0, 100),
    );
    throw e;
  } finally {
    await browser.close();
  }
};
test().catch((e) => {
  console.log(e.message.slice(0, 750));
  process.exitCode = 1;
});
