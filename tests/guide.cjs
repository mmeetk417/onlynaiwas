const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const path = require("node:path");
const fs = require("node:fs");

// Run against the built dist with local fixtures only.
(async () => {
  const b = await chromium.launch({ channel: "msedge" });
  const p = await b.newPage({ viewport: { width: 1200, height: 820 } });
  p.setDefaultTimeout(11000);
  const errors = [], questions = [];
  p.on("pageerror", err => errors.push(err.message));
  const delay = ms => new Promise(r => setTimeout(r, ms));
  let release;
  const gate = new Promise(r => release = r);
  await p.route("**/*", async route => {
    const req = route.request(), url = new URL(req.url());
    if (url.hostname !== "localhost") return route.abort();
    const name = url.pathname;
    if (name === "/" || name === "/icon.svg" || name.startsWith("/assets/"))
      return route.fulfill({ path: path.join("dist", name === "/" ? "index.html" : name) });
    if (name === "/api/me") return route.fulfill({json: {
      user: { name: "abc", daily: true, avatar: "ui-frog-front" }, configured: {AGDR: true},
      facets: {}, motion: { seconds: [5,8,10,15] }
    }});
    if (name.startsWith("/api/thumb/")) return route.fulfill({path:"art/icon.ico"});
    if (name === "/api/browse") return route.fulfill({json:{list:[],count:0,intent:[]}});
    if (name === "/api/jobs" && req.method() === "GET") return route.fulfill({json:[]});
    if (name === "/api/library") return route.fulfill({json:{works:[],favs:[]}});
    if (name === "/api/guide") {
      questions.push(req.postDataJSON());
      if (questions.length === 1) await gate;
      if (questions.length === 3) return route.fulfill({status:400,json:{detail:"模拟超时"}});
      return route.fulfill({json:{
        source:"ai", answer:"可以点下方按钮。",
        actions: questions.length === 1 ? [
          {target:"search", value:"开心"}, {target:"draft", value:"开心地挥手"},
          {target:"confirm", value:"unexpected"}
        ] : [{target:"trimMp4", value:""}, {target:"history", value:""}]
      }});
    }
    errors.push(name);
    return route.abort();
  });
  const pet = p.locator(".pet");
  const frame = () => p.locator(".pet canvas").getAttribute("data-frame");
  const input = p.getByLabel("问问奶娃");
  const ask = async text => { await input.fill(text); await input.press("Enter"); };
  try {
    fs.mkdirSync("tests/out", {recursive:true});
    await p.goto("http://localhost/");
    await p.locator('.pet canvas[data-frame="0"]').waitFor();
    await pet.click();
    await delay(350);
    assert.equal(await frame(), "0");
    // A single frame is shorter than Playwright's locator polling interval.
    await p.locator(".pet canvas").evaluate(canvas => {
      let last;
      const observer = new MutationObserver(() => {
        const current = canvas.dataset.frame;
        if (last === "40" && current === "16") {
          canvas.dataset.loopObserved = "true";
          observer.disconnect();
        }
        last = current;
      });
      observer.observe(canvas, {attributes: true, attributeFilter: ["data-frame"]});
    });
    await ask("帮我找开心的表情");
    await p.locator(".waiting").waitFor();
    await pet.click();
    await p.locator('.pet canvas[data-loop-observed="true"]').waitFor();
    assert.equal(questions.length, 1);
    release();
    await p.locator('.pet canvas[data-frame="50"]').waitFor();
    await pet.click();
    await delay(400);
    assert.equal(await frame(), "50");
    assert.equal(await p.locator(".links > *").count(), 2);
    await p.getByText("搜索「开心」").click();
    assert.equal(await p.getByLabel("搜索表情包").inputValue(), "开心");
    await pet.click();
    await p.getByText("填入动作描述").click();
    assert.equal(await p.getByLabel("动作描述").inputValue(), "开心地挥手");
    await pet.click();
    await ask("裁剪视频");
    await p.locator(".links").getByText("裁剪 MP4").click();
    assert.equal(await p.getByLabel("输出方式").inputValue(), "mp4");
    assert.equal(questions[1].history.length,1);
    assert.equal(questions[1].page,"motion");
    await pet.click();
    await p.locator(".links").getByText("创作历史").click();
    await p.locator(".profile .tabs .active").getByText("创作历史").waitFor();
    await pet.click();
    await ask("超时");
    await p.locator(".guide [role=alert]").waitFor();
    assert.equal(await frame(),"0");
    assert.equal(questions.length,3);
    await p.getByLabel("新对话").click();
    await p.setViewportSize({width:360,height:640});
    await p.screenshot({path:"tests/out/guide-mobile.png"});
    const rect = await p.locator("#pet-panel").boundingBox();
    assert(rect.x >= 0 && rect.y >= 0 && rect.x + rect.width <= 360);
    await input.press("Escape");
    assert.equal(await p.locator("#pet-panel").count(),0);
    assert.deepEqual(errors,[]);
    console.log("Desktop and mobile, idle/loop/hold/reset, history, search, draft, trim and error passed");
  } finally { await b.close(); }
})().catch(e => {console.error(e); process.exitCode=1;});
