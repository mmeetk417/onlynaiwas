const {
  app,
  protocol,
  net,
  BrowserWindow,
  ipcMain,
  dialog,
  safeStorage,
  clipboard,
  nativeImage,
  shell,
} = require("electron");
const path = require("node:path"),
  fs = require("node:fs"),
  http = require("node:http"),
  https = require("node:https"),
  { Readable } = require("node:stream"),
  { pathToFileURL } = require("node:url");
protocol.registerSchemesAsPrivileged([
  {
    scheme: "naiwa",
    privileges: {
      secure: true,
      standard: true,
      supportFetchAPI: true,
      stream: true,
      corsEnabled: true,
    },
  },
]);
let win,
  settings,
  sessionFile,
  cookie = "",
  server = "http://100.124.27.124:8080";
function valid(raw) {
  const u = new URL(raw);
  if (
    u.pathname !== "/" ||
    u.username ||
    u.password ||
    u.search ||
    u.hash ||
    !["https:", "http:"].includes(u.protocol) ||
    !(
      /^(127\.0\.0\.1|100\.(6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d+\.\d+)$/.test(
        u.hostname,
      ) ||
      (u.protocol === "https:" && u.hostname.endsWith(".ts.net"))
    )
  )
    throw Error("请输入 Tailscale 或本机转发地址");
  return u.origin;
}
// Keep Chromium's parallel gallery requests bounded on the private connection.
const agents = {
  http: new http.Agent({ keepAlive: true, maxSockets: 8, maxFreeSockets: 4 }),
  https: new https.Agent({ keepAlive: true, maxSockets: 8, maxFreeSockets: 4 }),
};
function proxy(req, u) {
  return new Promise((resolve) => {
    const headers = {};
    for (const k of [
      "range",
      "content-type",
      "content-length",
      "x-only",
      "if-range",
    ])
      if (req.headers.has(k)) headers[k] = req.headers.get(k);
    if (cookie) headers.cookie = cookie;
    const client = server.startsWith("https:") ? https : http;
    const upstream = client.request(
      new URL(server + u.pathname + u.search),
      { method: req.method, headers, timeout: 190000,
        agent: client === https ? agents.https : agents.http },
      (r) => {
        const sid = r.headers["set-cookie"]?.[0]?.split(";")[0];
        if (sid && /^nw=[\w-]+$/.test(sid)) {
          cookie = sid;
          if (safeStorage.isEncryptionAvailable())
            fs.writeFileSync(
              sessionFile,
              safeStorage.encryptString(server + "\n" + sid),
            );
        }
        const h = new Headers();
        for (const k of [
          "content-type",
          "content-length",
          "content-range",
          "accept-ranges",
          "cache-control",
          "etag",
          "last-modified",
        ])
          if (r.headers[k]) h.set(k, r.headers[k]);
        resolve(
          new Response(
            r.statusCode === 304 || req.method === "HEAD"
              ? null
              : Readable.toWeb(r),
            { status: r.statusCode, headers: h },
          ),
        );
      },
    );
    upstream.on("timeout", () => upstream.destroy());
    upstream.on("error", () =>
      resolve(
        new Response(
          '{"detail":"连接服务器失败，请检查 Tailscale 或更改地址"}',
          { status: 503 },
        ),
      ),
    );
    req.signal.addEventListener("abort", () => upstream.destroy(), {
      once: true,
    });
    if (req.body)
      Readable.fromWeb(req.body)
        .on("error", () => upstream.destroy())
        .pipe(upstream);
    else upstream.end();
  });
}
function privileged(e) {
  if (
    !win ||
    e.sender !== win.webContents ||
    e.senderFrame !== win.webContents.mainFrame ||
    !e.senderFrame.url.startsWith("naiwa://app/")
  )
    throw Error("非法来源");
}
app.whenReady().then(() => {
  settings = path.join(app.getPath("userData"), "server.txt");
  sessionFile = path.join(app.getPath("userData"), "auth.bin");
  try {
    server = valid(fs.readFileSync(settings, "utf8"));
  } catch {}
  try {
    const [host, sid] = safeStorage
      .decryptString(fs.readFileSync(sessionFile))
      .split("\n");
    if (host === server) cookie = sid;
  } catch {}
  protocol.handle("naiwa", async (req) => {
    const u = new URL(req.url);
    if (u.host !== "app") return new Response(null, { status: 403 });
    if (u.pathname.startsWith("/api/")) return proxy(req, u);
    if (!/^\/(index\.html|icon\.svg|assets\/[\w.-]+)?$/.test(u.pathname))
      return new Response(null, { status: 404 });
    const r = await net.fetch(
      pathToFileURL(
        path.join(
          __dirname,
          "../dist",
          u.pathname === "/" ? "index.html" : u.pathname,
        ),
      ).href,
    );
    const h = new Headers(r.headers);
    h.set(
      "Content-Security-Policy",
      "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; media-src 'self' blob:; object-src 'none'",
    );
    return new Response(r.body, { headers: h });
  });
  ipcMain.handle("server", (e) => {
    privileged(e);
    return server;
  });
  ipcMain.handle("setServer", (e, value) => {
    privileged(e);
    server = valid(value);
    cookie = "";
    fs.writeFileSync(settings, server);
    win.reload();
  });
  ipcMain.handle("save", async (e, bytes, ext, copy) => {
    privileged(e);
    if (
      !(bytes instanceof ArrayBuffer) ||
      bytes.byteLength > 105000000 ||
      !["png", "jpg", "jpeg", "webp", "gif", "mp4", "webm"].includes(ext)
    )
      throw Error("文件或格式超限");
    const data = Buffer.from(bytes);
    if (copy) {
      if (!["png", "jpg", "jpeg", "webp"].includes(ext)) return false;
      const img = nativeImage.createFromBuffer(data);
      if (img.isEmpty()) throw Error("暂不支持复制此格式");
      clipboard.writeImage(img);
      return true;
    }
    const choice = await dialog.showSaveDialog(win, {
      defaultPath: "OnlyNaiwas-" + Date.now() + "." + ext,
      filters: [{ name: "媒体文件", extensions: [ext] }],
    });
    if (
      choice.canceled ||
      path.extname(choice.filePath).toLowerCase() !== "." + ext
    )
      return false;
    await fs.promises.writeFile(choice.filePath, data);
    return true;
  });
  win = new BrowserWindow({
    title: "Only奶娃s",
    backgroundColor: "#FFFCF3",
    width: 1360,
    height: 900,
    minWidth: 700,
    minHeight: 560,
    autoHideMenuBar: true,
    icon: path.join(__dirname, "icon.ico"),
    webPreferences: {
      preload: path.join(__dirname, "preload.cjs"),
      sandbox: true,
      nodeIntegration: false,
      contextIsolation: true,
      webSecurity: true,
    },
  });
  win.webContents.setWindowOpenHandler(({ url }) => {
    if (/^https:\/\/naiwahub\.com\/zh\//.test(url)) shell.openExternal(url);
    if (/^naiwa:\/\/app\/api\/source\/[\w-]+$/.test(url))
      shell.openExternal(server + new URL(url).pathname);
    return { action: "deny" };
  });
  win.webContents.on("will-navigate", (e) => e.preventDefault());
  win.webContents.session.setPermissionRequestHandler((_wc, _p, cb) =>
    cb(false),
  );
  win.loadURL("naiwa://app/index.html");
});
app.on("window-all-closed", () => app.quit());
