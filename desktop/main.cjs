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
const defaultServer = "https://47.98.170.34";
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
      u.origin === defaultServer ||
      u.origin === "https://onlynaiwas.top" ||
      u.hostname === "127.0.0.1"
    )
  )
    throw Error("请使用杭州云服务器、官网或本机地址 127.0.0.1");
  return u.origin;
}

class DesktopConnection {
  cookie = "";
  server = defaultServer;

  // Keep Chromium's parallel gallery requests bounded on the private connection.
  agents = {
    http: new http.Agent({ keepAlive: true, maxSockets: 8, maxFreeSockets: 4 }),
    https: new https.Agent({ keepAlive: true, maxSockets: 8, maxFreeSockets: 4 }),
  };

  constructor() {
    // Start on the ECS origin without importing older hosts or login sessions.
    this.settings = path.join(app.getPath("userData"), "server-v3.txt");
    this.sessionFile = path.join(app.getPath("userData"), "auth-v3.bin");
    try {
      this.server = valid(fs.readFileSync(this.settings, "utf8"));
    } catch {}
    try {
      const [host, sid] = safeStorage
        .decryptString(fs.readFileSync(this.sessionFile))
        .split("\n");
      if (host === this.server) this.cookie = sid;
    } catch {}
  }

  setServer(value) {
    const next = valid(value);
    fs.rmSync(this.sessionFile, { force: true });
    this.server = next;
    this.cookie = "";
    fs.writeFileSync(this.settings, this.server);
  }

  proxy(req, u) {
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
      if (this.cookie) headers.cookie = this.cookie;
      const origin = this.server;
      const client = origin.startsWith("https:") ? https : http;
      const upstream = client.request(
        new URL(origin + u.pathname + u.search),
        {
          method: req.method,
          headers,
          timeout: 190000,
          agent: client === https ? this.agents.https : this.agents.http,
        },
        (r) => {
          const sid = r.headers["set-cookie"]?.find((s) => s.startsWith("nw="))?.split(";")[0];
          if (this.server === origin && sid && /^nw=[\w-]+$/.test(sid)) {
            this.cookie = sid;
            if (safeStorage.isEncryptionAvailable())
              fs.writeFileSync(
                this.sessionFile,
                safeStorage.encryptString(this.server + "\n" + sid),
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
              [204, 205, 304].includes(r.statusCode) || req.method === "HEAD"
                ? null
                : Readable.toWeb(r),
              { status: r.statusCode, headers: h },
            ),
          );
        },
      );
      upstream.on("timeout", () => upstream.destroy());
      upstream.on("error", () => {
        resolve(
          new Response(
            '{"detail":"暂时无法连接服务，请检查网络后重试"}',
            { status: 503 },
          ),
        );
      });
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

  async handle(req) {
    const u = new URL(req.url);
    if (u.host !== "app") return new Response(null, { status: 403 });
    if (u.pathname.startsWith("/api/")) {
      if (req.signal.aborted) return new Response(null, { status: 503 });
      return this.proxy(req, u);
    }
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
  }
}

class DesktopApplication {
  privileged(e) {
    if (
      !this.win ||
      e.sender !== this.win.webContents ||
      e.senderFrame !== this.win.webContents.mainFrame ||
      !e.senderFrame.url.startsWith("naiwa://app/")
    )
      throw Error("非法来源");
  }

  start() {
    const connection = new DesktopConnection();
    protocol.handle("naiwa", (req) => connection.handle(req));
    ipcMain.handle("server", (e) => {
      this.privileged(e);
      return connection.server;
    });
    ipcMain.handle("setServer", (e, value) => {
      this.privileged(e);
      connection.setServer(value);
      this.win.reload();
    });
    ipcMain.handle("save", async (e, bytes, ext, copy) => {
      this.privileged(e);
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
      const choice = await dialog.showSaveDialog(this.win, {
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
    this.win = new BrowserWindow({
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
    this.win.webContents.setWindowOpenHandler(() => ({ action: "deny" }));
    this.win.webContents.on("will-navigate", (e) => e.preventDefault());
    this.win.webContents.session.setPermissionRequestHandler((_wc, _p, cb) =>
      cb(false),
    );
    this.win.loadURL("naiwa://app/index.html");
  }
}

const desktop = new DesktopApplication();
app.whenReady().then(() => desktop.start());
app.on("window-all-closed", () => app.quit());
