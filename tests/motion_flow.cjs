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
    await click("奶娃创意工坊");
    await click("制作 GIF");
    p.on("dialog", (d) => d.accept());
    await p.locator(".motion-strip button").first().click();
    await p.locator(".motion-screen img").waitFor();
    await p.getByLabel("动作描述").fill("色块从左向右移动");
    await p.locator(".generate").click();
    const dlg = p.locator(".motion-confirm");
    await dlg.waitFor();
    assert(await dlg.locator(".primary").isDisabled());
    assert.match(await dlg.innerText(), /5 积分/);
    await click("取消");
    assert.equal(
      await p.evaluate(
        async () => (await (await fetch("/api/jobs")).json()).length,
      ),
      0,
    );
    await p.locator(".generate").click();
    await dlg.getByRole("checkbox").check();
    await dlg.locator(".primary").click();
    await p.locator(".motion-task").waitFor();
    await p.reload();
    await p.locator(".tile").first().waitFor();
    await click("奶娃创意工坊");
    await click("制作 GIF");
    await p.locator(".motion-log summary").click();
    await p.locator(".motion-log button").first().click();
    await p.getByText("下载 GIF", { exact: true }).waitFor();
    await click("任务详情");
    assert.match(await p.locator(".motion-task").innerText(), /本次实际消耗 5 积分/);
    assert.doesNotMatch(await p.locator(".motion-task").innerText(), /预计等待/);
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
    assert.deepEqual(errors, []);
    console.log(
      "isolated H3 quote, consent, cancel, refresh recovery, MP4, GIF and save passed",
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
  console.log(e.message.slice(0, 450));
  process.exitCode = 1;
});
