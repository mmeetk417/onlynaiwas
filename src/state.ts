import { reactive, ref } from "vue";
export const desk = (window as any).naiwa;
export const state = reactive<any>({
  tab: "home",
  user: null,
  facets: {},
  stickers: [],
  favs: [],
  works: [],
  jobs: [],
  login: "",
  notice: "",
  err: "",
  ready: false,
  pending: null,
  net: false,
  tool: "图片编辑",
  returnTo: null,
});
let timer: any;
export function notify(t: string) {
  state.notice = t;
  clearTimeout(timer);
  timer = setTimeout(() => (state.notice = ""), 3600);
}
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
export function need(cb: () => any) {
  if (state.user) return cb();
  state.login = "login";
  state.pending = cb;
}
export async function api(path: string, body?: any, method?: string) {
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
    state.net = true;
    throw Error("连接中断，请检查网络后重试");
  }
  if (r.status >= 500 && r.status !== 507) state.net = true;
  if (r.status === 401) {
    state.user = null;
    state.login = "login";
    await api("me");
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
}
export async function reload() {
  Object.assign(state, await api("me"));
  if (state.user) Object.assign(state, await api("library"));
  else Object.assign(state, { favs: [], works: [] });
  state.jobs = await api("jobs");
  state.net = false;
  state.ready = true;
}
export function liked(id: string) {
  return state.favs.some((x) => x.id === id);
}
export function favorite(x: any) {
  return need(async () => {
    const b = await api("favorite/" + x.id, {});
    state.favs = state.favs.filter((y) => y.id !== x.id);
    if (b) state.favs.unshift(x);
    notify(b ? "收藏好啦" : "已取消收藏");
  });
}
export async function upload(blob: Blob, video = false) {
  if (!blob || blob.size > (video ? 100 : 32) * 1048576)
    throw Error("视频上限 100 MiB，图片上限 32 MiB");
  if (crypto.subtle) {
    const digest = Array.from(
      new Uint8Array(
        await crypto.subtle.digest("SHA-256", await blob.arrayBuffer()),
      ),
      (x) => x.toString(16).padStart(2, "0"),
    ).join("");
    const old = await api("digest/" + digest);
    if (old) return old;
  }
  return await api("upload?video=" + video, blob);
}
export async function download(
  source: string | Blob,
  ext: string,
  copy = false,
) {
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
      notify(copy ? "已复制" : "已保存");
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
}
export const size = (n: number) => (n / 1048576).toFixed(2) + " MB";
export const stamp = (n: number) =>
  n
    ? new Date(n * 1000).toLocaleString("zh-CN", { hour12: false })
    : "服务商未提供";
