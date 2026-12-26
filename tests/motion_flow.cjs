const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const crypto = require("node:crypto");
(async () => {
  const b = await chromium.launch({ channel: "msedge" });
  const p = await b.newPage({
    viewport: { width: 1140, height: 840 },
    acceptDownloads: true,
  });
  const base = "http://127.0.0.1:" + Number(process.argv[2]);
  const click = (text) => p.getByText(text, { exact: true }).first().click();
  p.setDefaultTimeout(19000);
  const errors = [];
  const cleanPage = async () => assert.doesNotMatch(
    await p.locator("body").innerText(),
    /NaiwaHub|来源与用途|原页|完整署名|付费|费用|免费|积分|额度|算力|计费|报价|[¥￥]|技灵|MiniMax|agdr|Astra|Viggle|GPT-/i,
  );
  p.on("response", async (r) => {
    if (r.status() >= 400 && r.url().includes("/api/"))
      console.log(
        r.status(),
        new URL(r.url()).pathname,
        (await r.text()).slice(0, 120),
      );
  });
  p.on("pageerror", (e) => errors.push(e.message));
  await p.route("**/*", (r) =>
    r
      .request()
      .url()
      .startsWith(base + "/")
      ? r.continue()
      : r.abort(),
  );
  try {
    await p.goto(base);
    await p.locator(".tile").first().waitFor();
    await p.getByText("更多筛选", {exact:true}).click();
    assert.doesNotMatch(await p.locator(".filters").innerText(), /情绪/);
    const request = p.waitForRequest(r => r.url().includes("/api/browse?"));
    await p.locator(".formats").getByText("静态图", {exact:true}).click();
    const params = new URL((await request).url()).searchParams;
    assert.equal(params.get("fmt"), "静态图");
    assert.equal(params.has("mood"), false);
    await p.locator(".formats").getByText("清空", {exact:true}).click();
    await p.getByText("更多筛选", {exact:true}).click();
    await cleanPage();
    await p.locator(".tile .pic").first().click();
    await p.locator(".meta").waitFor();
    await cleanPage();
    assert.equal(await p.locator(".meta a").count(), 0);
    await p.locator(".detail .cross").click();
    await p.evaluate(async (pass) => {
      const r = await fetch("/api/account/register", {
        method: "POST",
        headers: { "X-Only": "1", "Content-Type": "application/json" },
        body: JSON.stringify({ name: "test-local", password: pass }),
      });
      if (!r.ok) throw Error("registration");
    }, crypto.randomUUID());
    await p.waitForTimeout(650);
    await p.reload();
    await p.locator(".tile").first().waitFor();
    await p.locator(".tile .pic").first().click();
    await p.locator(".meta .primary").click();
    await p.locator(".tool-picker").getByRole("button", {name: "图片动起来"}).click();
    await p.locator(".motion-screen img").waitFor();
    assert.equal(await p.locator(".editor,.manual,.effects,.frames").count(), 0);
    assert.doesNotMatch(await p.locator(".workshop").textContent(), /逐帧编辑|编辑图片|本地特效|贴纸|回工坊配字/);
    await p.getByLabel("动作描述").fill("飘雪");
    assert.equal(await p.locator(".times").isVisible(), true);
    assert.equal(await p.locator(".references:visible").count(), 1);
    await p.getByLabel("动作描述").fill("色块从左向右移动");
    const scope = p.locator(".motion .polish-options select");
    assert.equal(await scope.inputValue(), "visual");
    await scope.selectOption("off");
    await p.locator(".generate").click();
    await p.locator(".motion-confirm").waitFor();
    assert.equal(await p.getByText("改用原文").count(), 0);
    await click("取消");
    const extra = p.locator(".motion .references");
    await extra.getByText("从模板选").click();
    assert.equal(await extra.locator(".ref-roles button").count(), 2);
    await extra.getByLabel("搜索角色模板").fill("奶娃");
    await extra.getByText("奶蛙", {exact:true}).click();
    await extra.getByText("全选三视图").click();
    assert.equal(await extra.locator(".ref-grid [aria-pressed=true]").count(), 3);
    await extra.getByText("完成", {exact:true}).click();
    assert.deepEqual(await extra.locator(".ref-strip img").evaluateAll(els=>els.map(el=>el.alt)),["奶蛙 · 正面","奶蛙 · 侧面","奶蛙 · 背面"]);
    await extra.getByText("从模板选").click();
    await extra.getByText("奶蛋", {exact:true}).click();
    await extra.getByText("侧面", {exact:true}).click();
    await p.keyboard.press("Escape");
    assert.equal(await extra.locator(".ref-strip img").count(), 3);
    await extra.getByText("从模板选").click();
    await extra.getByText("奶蛋", {exact:true}).click();
    await extra.getByText("侧面", {exact:true}).click();
    await extra.getByText("完成", {exact:true}).click();
    assert.equal(await extra.locator(".ref-strip img").getAttribute("alt"),"奶蛋 · 侧面");
    const samples = await p.evaluate(() => ["red", "green"].map(color => {
      const canvas = document.createElement("canvas");
      canvas.width = canvas.height = 256;
      const ctx = canvas.getContext("2d");
      ctx.fillStyle = color;
      ctx.fillRect(0,0,256,256);
      return canvas.toDataURL().split(",")[1];
    }));
    await extra.locator('input[type=file]').setInputFiles(samples.map((data,i)=>({
      name: "view-"+i+".png", mimeType:"image/png",buffer:Buffer.from(data,"base64")
    })));
    await extra.getByLabel("移除参考图 3").click();
    assert.equal(await extra.locator(".ref-strip img").count(), 2);
    await scope.selectOption("text");
    await p.locator(".generate").click();
    const dlg = p.locator(".motion-confirm");
    await dlg.waitFor();
    assert.equal(await dlg.locator(".review-images img").count(), 2);
    assert.match(await dlg.textContent(),/图片2至图片3/);
    assert(await dlg.locator(".primary").isDisabled());
    await cleanPage();
    assert.match(await dlg.innerText(), /5 秒/);
    assert.match(await dlg.innerText(), /模拟润色/);
    await click("取消");
    assert.equal(
      await p.evaluate(
        async () => (await (await fetch("/api/jobs")).json()).length,
      ),
      0,
    );
    await scope.selectOption("visual");
    await p.locator(".generate").click();
    await dlg.getByRole("checkbox").check();
    await click("改用原文");
    assert(await dlg.locator(".primary").isDisabled());
    await click("采用润色稿");
    await dlg.getByRole("checkbox").check();
    await dlg.locator(".primary").click();
    await p.locator(".motion-task").waitFor();
    await p.reload();
    await p.locator(".tile").first().waitFor();
    await click("奶娃创意工坊");
    await click("图片动起来");
    await p.locator(".motion-log summary").click();
    await p.locator(".motion-log button").first().click();
    await p.getByText("下载 GIF", { exact: true }).waitFor();
    assert.equal(await extra.locator(".ref-strip img").count(),2);
    assert.equal(await extra.getByAltText("奶蛋 · 侧面").count(),1);
    await click("任务详情");
    await cleanPage();
    assert.match(await p.locator(".motion-task").innerText(), /采用的润色稿/);
    assert.doesNotMatch(
      await p.locator(".motion-task").innerText(),
      /预计等待/,
    );
    assert.equal(
      await p.getByLabel("动作描述").inputValue(),
      "色块从左向右移动",
    );
    const dl = p.waitForEvent("download");
    await click("下载 GIF");
    await (await dl).saveAs("tests/out/isolated-flow.gif");
    await click("保存作品");
    await p.getByText("动图已保存到我的作品", { exact: true }).waitFor();
    assert.deepEqual(
      await p.evaluate(async () => {
        const jobs = await (await fetch("/api/jobs")).json();
        const lib = await (await fetch("/api/library")).json();
        return [
          jobs.length,
          jobs[0].resultInfo.frames > 1,
          lib.works[0].out === jobs[0].result,
          !!jobs[0].mp4,
        ];
      }),
      [1, true, true, true],
    );
    await click("作品库");
    await p.locator(".profile .card").getByText("预览").click();
    await p.locator(".work-preview img").evaluate(img => img.decode());
    assert.equal(await p.getByText("继续编辑").count(), 0);
    await p.getByLabel("关闭预览").click();
    await click("奶娃表情包");
    await p.locator(".tile .make").first().click();
    await p.locator(".tool-picker").getByRole("button", {name: "视频换人"}).click();
    const mainRole = await p.locator(".role-pick img").getAttribute("src");
    assert.match(mainRole, /^\/api\/original\/fixture/);
    const roleReferences = p.locator(".videoGrid .references");
    await roleReferences.getByText("从模板选").click();
    await roleReferences.getByText("奶蛙", {exact:true}).click();
    await roleReferences.getByText("背面", {exact:true}).click();
    await roleReferences.getByText("完成", {exact:true}).click();
    await p.locator("#clip-upload").setInputFiles("tests/out/shapes.mp4");
    await p.locator(".movies video").first().waitFor();
    assert.equal(await p.locator(".role-pick img").getAttribute("src"), mainRole);
    assert.equal(await roleReferences.locator(".ref-strip img").count(),1);
    const png = await p.evaluate(() => {
      const c = document.createElement("canvas");
      c.width = c.height = 360;
      const ctx = c.getContext("2d");
      ctx.fillStyle = "#FDDE67";
      ctx.fillRect(64, 64, 232, 232);
      return c.toDataURL().split(",")[1];
    });
    for (const mode of ["视频换人", "动作跟拍"]) {
      if (mode === "动作跟拍") {
        await click(mode);
        await p.locator(".role-pick input").setInputFiles({
          name: "shape.png",
          mimeType: "image/png",
          buffer: Buffer.from(png, "base64"),
        });
        await p.locator('.role-pick img[src^="/api/file/"]').waitFor();
        await roleReferences.locator(".ref-strip img").waitFor({state:"hidden"});
      }
      const description = p.locator(".direction textarea");
      assert.equal(
        await p
          .locator(".direction")
          .evaluate((el) => getComputedStyle(el).display),
        "block",
      );
      assert.equal(await description.inputValue(), "");
      if (mode === "动作跟拍") await description.fill("加快节奏");
      await p
        .locator(".videoGrid button")
        .filter({ hasText: "按原片润色并预览" })
        .click();
      const quote = p.locator(".video-confirm");
      await quote.waitFor({ timeout: 4500 }).catch(async (e) => {
        console.log(errors, await p.locator(".videoGrid aside").innerText());
        throw e;
      });
      assert(await quote.locator(".primary").isDisabled());
      await cleanPage();
      if (mode === "视频换人") {
        assert.match(await quote.innerText(), /嘴角上扬/);
        assert.match(await quote.innerText(), /原片优先/);
        assert.doesNotMatch(await quote.locator(".prompt-review").textContent(), /分段|秒|脚本/);
        await quote.screenshot({path:"tests/out/source-review.png"});
        await click("改用原文");
        assert.doesNotMatch(await quote.innerText(), /嘴角上扬/);
        await click("采用润色稿");
        await quote.locator("summary").click();
      } else {
        assert.match(await quote.innerText(), /已保留原文/);
      }
      assert.match(
        await quote.innerText(),
        mode === "动作跟拍" ? /模仿[\s\S]*加快节奏/ : /替换成图片/,
      );
      await quote.getByRole("checkbox").check();
      await quote.locator(".primary").click();
      await p
        .locator(".videoGrid .job")
        .getByText("下载 MP4", { exact: true })
        .waitFor();
      assert.match(
        await p.locator(".videoGrid .job").innerText(),
        new RegExp(mode + " · 完成"),
      );
      // Loading the same job must not lose either player or the source duration.
      await p.waitForFunction(() => {
        const pair = [...document.querySelectorAll(".movies video")];
        return pair.length === 2 && pair.every(v => v.readyState >= 2);
      });
      const controls = p.locator(".videos .controls");
      const pos = p.getByLabel("播放位置");
      const duration = Number(await pos.getAttribute("max"));
      assert(duration > 0);
      for (const reopen of [false, true]) {
        if (reopen) await p.locator(".videoGrid aside > button.tag").first().click();
        assert.equal(Number(await pos.getAttribute("max")), duration);
        await controls.getByLabel("播放", {exact:true}).click();
        await p.waitForFunction(() => [...document.querySelectorAll(".movies video")]
          .every(v => v.currentTime > 0.2 && !v.paused),null,{timeout:4500});
        await controls.getByLabel("暂停", {exact:true}).click();
      }
      await controls.getByText("播放结果").click();
      await p.waitForFunction(() => {
        const v = document.querySelector(".result-player[open] video");
        return v && v.currentTime > 0.2 && !v.paused;
      },null,{timeout:4500});
      await p.getByLabel("关闭播放").click();
      await p.waitForFunction(()=>document.querySelector(".result-player video").paused);
      const crop = p.locator(".crop-view");
      await crop.locator("summary").click();
      await crop.getByLabel("裁剪左").fill("0.25");
      await crop.getByLabel("裁剪宽").fill("0.5");
      await crop.getByLabel("裁剪上").fill("0.2");
      await crop.getByLabel("裁剪高").fill("0.6");
      const preview = crop.getByLabel("裁剪后预览");
      const frame = () => preview.evaluate(c=>c.toDataURL());
      await p.waitForFunction(()=> {
        const c=document.querySelector(".crop-pair figure:last-child canvas");
        const v=document.querySelector(".movies video");
        return c.width === Math.floor(v.videoWidth/4)*2 && c.height === Math.floor(v.videoHeight*.3)*2;
      });
      const still = await frame();
      await crop.getByText("播放预览").click();
      await p.waitForFunction(data => document.querySelector(".crop-pair figure:last-child canvas").toDataURL() !== data,still,{timeout:4000});
      await crop.getByText("暂停预览").click();
      await crop.screenshot({path:"tests/out/crop-preview.png"});
      await p.setViewportSize({width:360,height:800});
      assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth),360);
      await crop.screenshot({path:"tests/out/crop-mobile.png"});
      await p.setViewportSize({width:1140,height:840});
      await crop.getByText("重置裁剪").click();
      assert.equal(await crop.getByLabel("裁剪宽").inputValue(),"1");
      await click("截取结果");
      await p.waitForFunction(()=>document.querySelector(".crop-pair figure:last-child canvas").width===360);
      await pos.fill("6.15");
      await controls.getByLabel("播放",{exact:true}).click();
      await p.waitForFunction(()=>document.querySelectorAll(".movies video")[1].currentTime>6.35,null,{timeout:4000});
      await controls.getByLabel("播放",{exact:true}).waitFor({timeout:4000});
      await controls.getByLabel("播放",{exact:true}).click();
      await p.waitForFunction(()=>document.querySelectorAll(".movies video")[1].currentTime<1);
      await controls.getByLabel("暂停",{exact:true}).click();
      await click("切回原片");
      await crop.locator("summary").click();
      await p.getByLabel("输出方式").selectOption(mode==="动作跟拍"?"transfer":"replace");
      console.log("playback, same-job restore, full video, crop, replay passed",mode);
      await cleanPage();
      await p.screenshot({
        path:
          "tests/out/isolated-" +
          (mode === "动作跟拍" ? "transfer" : "replace") +
          ".png",
        fullPage: true,
      });
    }
    assert.equal(
      await p.evaluate(
        async () => (await (await fetch("/api/jobs")).json()).length,
      ),
      3,
    );
    assert.deepEqual(errors, []);
    console.log(
      "isolated H3 image, replacement, motion transfer, quote, consent, cancel, refresh recovery, MP4, GIF and save passed",
    );
  } catch (e) {
    console.log(
      (await p.locator(".toast,[role=alert]").allTextContents())
        .join(",")
        .slice(0, 200),
    );
    throw e;
  } finally {
    await b.close();
  }
})().catch((e) => {
  console.log(e.stack.slice(0, 800));
  process.exitCode = 1;
});
