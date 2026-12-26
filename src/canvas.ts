import { state, url, upload, api } from "./state";

export const freshDoc = () => ({
  frames: [] as any[],
  layers: [] as any[],
  w: 640,
  h: 640,
  log: [] as string[],
  title: "奶娃日常",
  id: "",
  loop: true,
});
export const frame = (id: string, w: number, h: number, ms = 0) => ({
  id,
  w,
  h,
  x: 0.5,
  y: 0.5,
  z: 1,
  duration: ms || 500,
  animated: !!ms,
  ms,
});
class Unavailable extends Error {}

class ImageCache {
  private readonly images = new Map<string, HTMLImageElement>();
  private readonly originals = new WeakMap<HTMLImageElement, Blob>();
  private readonly pending = new Map<string, Promise<HTMLImageElement>>();
  private generation = 0;

  private async readImage(id: string) {
    const r = await fetch(url(id), {
      cache: "no-store",
      signal: AbortSignal.timeout(30000),
    });
    if (r.status === 401 || r.status === 403) {
      state.login = "login";
      throw new Unavailable("登录已失效，请重新登录后打开图片");
    }
    if (r.status === 404 || r.status === 410)
      throw new Unavailable(id.startsWith("file-")
        ? "文件已失效或无权访问，请重新上传"
        : "这张素材已下架，请刷新图库后换一张");
    if (r.status === 429 || r.status >= 500)
      throw Error("图片服务暂时繁忙，请稍后重试");
    if (!r.ok) throw new Unavailable("无法读取图片，请重新选择素材");
    const b = await r.blob();
    if (!b.size || !/^image\/(png|webp|gif|jpeg)$/i.test(b.type))
      throw Error("没有收到有效的图片，请重新加载");
    const img = new Image();
    const objectUrl = URL.createObjectURL(b);
    try {
      await new Promise<void>((resolve, reject) => {
        img.onload = () => img.naturalWidth && img.naturalHeight
          ? resolve() : reject(Error("图片尺寸异常，请换一张"));
        img.onerror = () => reject(Error("图片数据不完整或格式不受支持，请换一张或重新上传"));
        img.src = objectUrl;
      });
      this.originals.set(img, b);
      return img;
    } finally {
      img.onload = img.onerror = null;
      URL.revokeObjectURL(objectUrl);
    }
  }

  private async retrieve(id: string, start: number) {
    for (let i = 0; ; i++) {
      try {
        const img = await this.readImage(id);
        if (this.generation !== start) throw new Unavailable("素材已切换，请重新选择图片");
        if (this.images.size >= 80) this.images.delete(this.images.keys().next().value);
        this.images.set(id, img);
        return img;
      } catch (err) {
        if (err instanceof Unavailable || start !== this.generation) throw err;
        if (i === 2) {
          if (err instanceof TypeError || err instanceof DOMException) {
            state.net = true;
            throw Error("图片下载中断，请检查网络后重试");
          }
          throw err;
        }
        await new Promise(resolve => setTimeout(resolve, i ? 1200 : 400));
      }
    }
  }

  readonly loadImg = async (id: string) => {
    if (this.images.has(id)) return this.images.get(id)!;
    const existing = this.pending.get(id);
    if (existing) return existing;
    const task = this.retrieve(id, this.generation);
    this.pending.set(id, task);
    try { return await task; }
    finally { if (this.pending.get(id) === task) this.pending.delete(id); }
  };

  // Keep the public gallery ID until the user requests generation in their session.
  readonly generationFile = async (id: string) => {
    if (id.startsWith("file-")) return id;
    const img = await this.loadImg(id);
    let blob = this.originals.get(img)!;
    // A single-frame GIF is a static gallery item, but the generator requires PNG/JPEG/WebP.
    if (blob.type === "image/gif") {
      const canvas = document.createElement("canvas");
      canvas.width = img.naturalWidth;
      canvas.height = img.naturalHeight;
      canvas.getContext("2d")!.drawImage(img, 0, 0);
      blob = await new Promise<Blob>((resolve, reject) =>
        canvas.toBlob((b) => b ? resolve(b) : reject(Error("图片转换失败")), "image/png"),
      );
    }
    if (blob.size > state.motion.maxBytes) throw Error("图片超过 20 MiB，请缩小后重试");
    return (await upload(blob)).id;
  };

  readonly referenceFiles = async (ids: string[], primary: string) => {
    const views = ids.filter(id => id.startsWith("ui-"));
    const imported = views.length ? await api("template-files", views) : {};
    const files: string[] = [];
    for (const id of ids) {
      const file = id.startsWith("ui-") ? imported[id] : await this.generationFile(id);
      if (!file) throw Error("模板已更新，请重新选择角色参考图。");
      if (file === primary || files.includes(file))
        throw Error("参考图与主图或其他参考图重复，请移除重复图片。");
      files.push(file);
    }
    return files;
  };

  readonly clearImages = () => {
    this.generation++;
    this.pending.clear();
    this.images.clear();
  };

  // Read-only first-frame preview for drafts saved by older clients.
  readonly previewDraft = async (c: HTMLCanvasElement, d: any) => {
    const f = d.frames[0];
    const layers = d.layers || [];
    const img = await this.loadImg(f.id);
    const stickers = await Promise.all(layers.map(a => a.src ? this.loadImg(a.src) : null));
    if (c.width !== d.w) c.width = d.w;
    if (c.height !== d.h) c.height = d.h;
    const ctx = c.getContext("2d", { willReadFrequently: true })!;
    ctx.clearRect(0, 0, d.w, d.h);
    const z = Math.min(d.w / f.w, d.h / f.h) * f.z;
    ctx.drawImage(img, f.x * d.w - (f.w * z) / 2, f.y * d.h - (f.h * z) / 2, f.w * z, f.h * z);
    for (const [i, a] of layers.entries()) {
      ctx.save();
      ctx.translate(a.x * d.w, a.y * d.h);
      if (a.src) {
        const sticker = stickers[i];
        const height = (a.size * sticker.height) / sticker.width;
        ctx.drawImage(sticker, -a.size / 2, -height / 2, a.size, height);
      } else {
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.lineJoin = "round";
        ctx.font =
          "bold " + a.size + 'px "' + a.font + '","Microsoft YaHei",sans-serif';
        ctx.strokeStyle = a.stroke;
        ctx.lineWidth = a.line;
        ctx.fillStyle = a.color;
        const lines = a.text.split("\n");
        lines.forEach((text, i) => {
          const y = (i - (lines.length - 1) / 2) * a.size * 1.2;
          if (a.line > 0) ctx.strokeText(text, 0, y, d.w * 0.96);
          ctx.fillText(text, 0, y, d.w * 0.96);
        });
      }
      ctx.restore();
    }
  };
}

export const {
  loadImg, generationFile, referenceFiles, clearImages, previewDraft
} = new ImageCache();
