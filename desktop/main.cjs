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
const privateServer = "http://100.124.27.124:8080";
const localForward = "http://127.0.0.1:18080";

// Resolve only before a session starts or when the user retries. Never replay a POST.
async function routeFor(origin) {
  if (origin !== privateServer || process.platform !== "win32") return origin;
  const alive = await new Promise((resolve) => {
    const req = http.get(
      origin + "/api/health",
      { signal: AbortSignal.timeout(1400) },
      (r) => {
        r.resume();
        resolve(r.statusCode === 200);
      },
    );
    req.on("error", () => resolve(false));
  });
  if (alive) return origin;
  // Use the existing project tunnel only when the listener belongs to trusted Windows OpenSSH.
  const { execFile } = require("node:child_process");
  const ps = path.join(
    process.env.SystemRoot,
    "System32",
    "WindowsPowerShell",
    "v1.0",
    "powershell.exe",
  );
  const check = [
    "$ErrorActionPreference='Stop'",
    "$owner=(Get-NetTCPConnection -LocalAddress 127.0.0.1 -LocalPort 18080 -State Listen).OwningProcess",
    "$proc=Get-CimInstance Win32_Process -Filter ('ProcessId='+$owner)",
    "$ssh=Join-Path $env:SystemRoot 'System32\\OpenSSH\\ssh.exe'",
    "if($proc.ExecutablePath -eq $ssh -and $proc.CommandLine.Contains('StrictHostKeyChecking=yes') -and ($proc.CommandLine.EndsWith('-L 127.0.0.1:18080:100.124.27.124:8080 mobman@192.168.20.64') -or $proc.CommandLine.EndsWith('-L 127.0.0.1:18080:100.124.27.124:8080 mobman@100.124.27.124'))){exit 0}",
    "exit 1",
  ].join("; ");
  return new Promise((resolve) =>
    execFile(
      ps,
      ["-NoProfile", "-NonInteractive", "-Command", check],
      { windowsHide: true, timeout: 5500 },
      (err) => resolve(err ? origin : localForward),
    ),
  );
}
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
      /^(127\.0\.0\.1|100\.(6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d+\.\d+)$/.test(
        u.hostname,
      ) ||
      (u.protocol === "https:" && u.hostname.endsWith(".ts.net"))
    )
  )
    throw Error("请使用杭州云服务器、官网或受信任的私网地址");
  return u.origin;
}

class DesktopConnection {
  transport = "";
  probe;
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
    this.probe = undefined;
    this.transport = "";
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
      const client = this.transport.startsWith("https:") ? https : http;
      const upstream = client.request(
        new URL(this.transport + u.pathname + u.search),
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
        if (!req.signal.aborted && this.server === origin) this.transport = "";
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
      if (!this.transport) {
        const origin = this.server;
        const pending = (this.probe ??= routeFor(origin));
        const dest = await pending;
        if (this.server !== origin || req.signal.aborted)
          return new Response(null, { status: 503 });
        if (this.probe === pending) {
          this.transport = dest;
          this.probe = undefined;
        }
        if (!this.transport) return new Response(null, { status: 503 });
      }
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
