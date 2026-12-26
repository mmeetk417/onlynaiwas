const {chromium, _electron} = require("playwright");
const assert = require("node:assert/strict");
const path = require("node:path");
const crypto = require("node:crypto");
const fs = require("node:fs");
const origin = "http://127.0.0.1:" + Number(process.argv[2]);
const profile = path.join(process.argv[3], "desktop");
fs.mkdirSync(profile);
fs.writeFileSync(path.join(profile,"server-v2.txt"),origin);
const account = {name:"roundtrip",password:crypto.randomUUID()};
async function signIn(page, register) {
  page.setDefaultTimeout(12000);
  await page.locator(".tile").first().waitFor();
  await page.locator("button.login").click();
  if (register) await page.getByText("没有账号？去注册").click();
  await page.locator(".signin input").nth(0).fill(account.name);
  await page.locator(".signin input").nth(1).fill(account.password);
  await page.locator(".signin .primary").click();
  await page.locator("button.avatar").waitFor();
}
async function main(){
  let browser, app;
  try {
    browser = await chromium.launch({channel:"msedge"});
    const web = await browser.newPage();
    await web.goto(origin);
    await signIn(web,true);
    await web.locator(".tile [title=收藏]").first().click();
    await web.locator(".tile .red").first().waitFor();
    app = await _electron.launch({
      executablePath:path.resolve("release/win-unpacked/Only奶娃s.exe"),
      args:["--user-data-dir="+profile],
    });
    const p = await app.firstWindow();
    await signIn(p,false);
    await p.locator(".tile .red").first().waitFor();
    const fileId = await p.evaluate(async ()=>{
      const canvas=document.createElement("canvas");
      canvas.width=165;canvas.height=120;
      canvas.getContext("2d").fillRect(0,0,165,120);
      const blob=await new Promise(resolve=>canvas.toBlob(resolve));
      const res=await fetch("/api/upload?video=false",{method:"POST",body:blob,headers:{"X-Only":"1"}});
      if (!res.ok) throw new Error("Upload "+res.status);
      return (await res.json()).id;
    });
    assert.match(fileId,/^file-/);
    const file=await web.request.get(origin+"/api/file/"+fileId);
    assert.equal(file.status(),200);
    assert.match(file.headers()["content-type"],/^image\//);
    const me=await (await web.request.get(origin+"/api/me")).json();
    assert.equal(me.user.daily,false);
    console.log("Temporary DB: web registration -> desktop login -> shared favorite -> desktop PNG upload -> web read. New user has no paid AI access.");
  } finally {await app?.close(); await browser?.close();}
}
main().catch(e=>{console.error(e);process.exitCode=1;});
