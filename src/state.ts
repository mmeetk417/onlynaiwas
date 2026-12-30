import { reactive } from "vue";

export const desk = (window as any).naiwa;
export const art = (key: string) => "/api/thumb/ui-" + key + "-front";
export const url = (id: string) =>
  "/api/" +
  (id.startsWith("file-") ? "file/" : "original/") +
  encodeURIComponent(id);
export const thumb = (id: string) =>
  id.startsWith("file-") ? url(id) : "/api/thumb/" + encodeURIComponent(id);
export const nonce = () =>
  Array.from(crypto.getRandomValues(new Uint8Array(16)), (v) =>
    v.toString(16).padStart(2, "0"),
  ).join("");
export const size = (n: number) => (n / 1048576).toFixed(2) + " MB";
export const stamp = (n: number) =>
  n
    ? new Date(n * 1000).toLocaleString("zh-CN", { hour12: false })
    : "服务商未提供";

class StudioClient {
  readonly state = reactive<any>({
    tab: "home",
    user: null,
    role: "guest",
    facets: {},
    stickers: [],
    templates: [],
    favs: [],
    works: [],
    jobs: [],
    login: "",
    notice: "",
    err: "",
    ready: false,
    pending: null,
    net: false,
    tool: "GIF 制作",
    returnTo: null,
  });
  private timer: any;

  readonly notify = (t: string) => {
    this.state.notice = t;
    clearTimeout(this.timer);
    this.timer = setTimeout(() => (this.state.notice = ""), 3600);
  };

  readonly need = (cb: () => any) => {
    if (this.state.user) return cb();
    this.state.login = "login";
    this.state.pending = cb;
  };

  readonly api = async (path: string, body?: any, method?: string) => {
    let r: Response;
    try {
      r = await fetch("/api/" + path, {
        method: method || (body !== undefined ? "POST" : "GET"),
        headers:
          body instanceof Blob
            ? { "X-Only": "1" }
            : { "X-Only": "1", "Content-Type": "application/json" },
        body: body instanceof Blob ? body : JSON.stringify(body),
        signal: AbortSignal.timeout(190000),
      });
    } catch (e) {
      this.state.net = true;
      throw Error("连接中断，请检查网络后重试");
    }
    if (r.status >= 500 && r.status !== 507) this.state.net = true;
    if (r.status === 401) {
      Object.assign(this.state, { user: null, role: "guest", jobs: [], works: [], favs: [], tab: "home" });
      this.state.login = "login";
      Object.assign(this.state, await this.api("me"));
    }
    if (r.status === 403 && path !== "me") {
      Object.assign(this.state, await this.api("me"));
      if (!this.state.user?.daily && this.state.tab === "studio") this.state.tab = "home";
    }
    const data = await r.json().catch(() => ({}));
    if (!r.ok)
      throw Error(
        typeof data.detail === "string"
          ? data.detail
          : r.status === 422
            ? "请检查格式、大小和参数"
            : "请求失败，请稍后再试",
      );
    return data;
  };

  readonly reload = async () => {
    Object.assign(this.state, await this.api("me"));
    if (this.state.user) Object.assign(this.state, await this.api("library"));
    else Object.assign(this.state, { favs: [], works: [] });
    this.state.jobs = this.state.user ? await this.api("jobs") : [];
    this.state.net = false;
    this.state.ready = true;
  };

  readonly liked = (id: string) => {
    return this.state.favs.some((x) => x.id === id);
  };

  readonly favorite = (x: any) => {
    return this.need(async () => {
      const b = await this.api("favorite/" + x.id, {});
      this.state.favs = this.state.favs.filter((y) => y.id !== x.id);
      if (b) this.state.favs.unshift(x);
      this.notify(b ? "收藏好啦" : "已取消收藏");
    });
  };

  readonly upload = async (blob: Blob, video = false) => {
    if (!blob || blob.size > (video ? 100 : 32) * 1048576)
      throw Error("视频上限 100 MiB，图片上限 32 MiB");
    if (crypto.subtle) {
      const digest = Array.from(
        new Uint8Array(
          await crypto.subtle.digest("SHA-256", await blob.arrayBuffer()),
        ),
        (x) => x.toString(16).padStart(2, "0"),
      ).join("");
      const old = await this.api("digest/" + digest);
      if (old) return old;
    }
    return await this.api("upload?video=" + video, blob);
  };

  readonly download = async (
    source: string | Blob,
    ext: string,
    copy = false,
  ) => {
    const name =
      "OnlyNaiwas-" + Date.now() + "." + (ext === "jpeg" ? "jpg" : ext);
    if (desk) {
      const blob =
        typeof source === "string"
          ? await fetch(url(source)).then((r) => {
              if (!r.ok) throw Error("获取文件失败");
              return r.blob();
            })
          : source;
      if (await desk.save(await blob.arrayBuffer(), ext, copy))
        this.notify(copy ? "已复制" : "已保存");
      return;
    }
    const a = document.createElement("a");
    a.href =
      typeof source === "string"
        ? url(source) + "?download=true"
        : URL.createObjectURL(source);
    a.download = name;
    a.click();
    if (typeof source !== "string")
      setTimeout(() => URL.revokeObjectURL(a.href), 20000);
  };

  // Older drafts may include the provider's name in the generated activity log.
  readonly workLog = (log?: string[]) => {
    if (!Array.isArray(log)) return "手动编辑";
    return log
      .filter((step) => typeof step === "string")
      .map((step) => step.endsWith(" 动图") ? "图片动起来" : step)
      .join(" → ") || "手动编辑";
  };

  readonly polishQuote = async (q: any, scope: string) => {
    if (scope === "off") return false;
    try {
      q.suggestion = await this.api("polish/" + q.id, { consent: true, scope });
      if (q.params.mode !== "h3" && q.suggestion?.prompt === q.params.prompt.trim()) {
        q.originalMotion = true;
        q.suggestion = null;
        return false;
      }
      if (q.suggestion) return true;
    } catch {
      // Never repeat a possibly billed request after a disconnect.
    }
    q.polishError = "本次未取得润色稿，已保留原文。未自动重试，尚未提交生成任务。";
    return false;
  };

  readonly confirmation = (q: any, usePolish = false) => {
    return {
      polished: usePolish ? q.suggestion.prompt : undefined,
      credits: q.price.credits,
      feeFen: q.price.feeFen,
      model: q.price.model,
      mode: q.params.mode,
      confirm: true,
      rights: true,
    };
  };
}

export const {
  state, notify, need, api, reload, liked, favorite, upload, download,
  workLog, polishQuote, confirmation
} = new StudioClient();
