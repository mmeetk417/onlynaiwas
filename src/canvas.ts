import { state, url } from "./state";
import { GIFEncoder, quantize, applyPalette } from "gifenc";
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
const images = new Map<string, HTMLImageElement>();
const originals = new WeakMap<HTMLImageElement, Blob>();
const pending = new Map<string, Promise<HTMLImageElement>>();
let generation = 0;

class Unavailable extends Error {}
async function readImage(id: string) {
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
    originals.set(img, b);
    return img;
  } finally {
    img.onload = img.onerror = null;
    URL.revokeObjectURL(objectUrl);
  }
}
async function retrieve(id: string, start: number) {
  for (let i = 0; ; i++) {
    try {
      const img = await readImage(id);
      if (generation !== start) throw new Unavailable("画布已切换，请重新选择图片");
      if (images.size >= 80) images.delete(images.keys().next().value);
      images.set(id, img);
      return img;
    } catch (err) {
      if (err instanceof Unavailable || start !== generation) throw err;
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
export async function loadImg(id: string) {
  if (images.has(id)) return images.get(id)!;
  const existing = pending.get(id);
  if (existing) return existing;
  const task = retrieve(id, generation);
  pending.set(id, task);
  try { return await task; }
  finally { if (pending.get(id) === task) pending.delete(id); }
}
export function clearImages() {
  generation++;
  pending.clear();
  images.clear();
}
export function render(
  c: HTMLCanvasElement,
  d: any,
  f: any,
  override?: any,
  overlay = false,
  jpg = false,
) {
  if (c.width !== d.w) c.width = d.w;
  if (c.height !== d.h) c.height = d.h;
  const ctx = c.getContext("2d", { willReadFrequently: true })!;
  ctx.clearRect(0, 0, d.w, d.h);
  if (jpg) {
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, d.w, d.h);
  }
  if (f && !overlay) {
    const img = override || images.get(f.id),
      z = Math.min(d.w / f.w, d.h / f.h) * f.z;
    if (img)
      ctx.drawImage(
        img,
        f.x * d.w - (f.w * z) / 2,
        f.y * d.h - (f.h * z) / 2,
        f.w * z,
        f.h * z,
      );
  }
  for (const a of d.layers) {
    ctx.save();
    ctx.translate(a.x * d.w, a.y * d.h);
    if (a.src) {
      const img = images.get(a.src);
      if (img) {
        a.bw = a.size;
        a.bh = (a.size * img.height) / img.width;
        ctx.drawImage(img, -a.bw / 2, -a.bh / 2, a.bw, a.bh);
      }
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
      a.bw = Math.min(
        d.w * 0.96,
        Math.max(...lines.map((s) => ctx.measureText(s).width)),
      );
      a.bh = lines.length * a.size * 1.2;
      lines.forEach((text, i) => {
        const y = (i - (lines.length - 1) / 2) * a.size * 1.2;
        if (a.line > 0) ctx.strokeText(text, 0, y, d.w * 0.96);
        ctx.fillText(text, 0, y, d.w * 0.96);
      });
    }
    ctx.restore();
  }
}
export async function output(
  d: any,
  idx: number,
  type: string,
  progress: (n: string) => void,
) {
  const c = document.createElement("canvas");
  if (type !== "gif") {
    render(c, d, d.frames[idx], null, type === "overlay", type === "jpg");
    return await new Promise<Blob>((res, rej) =>
      c.toBlob(
        (b) => (b ? res(b) : rej(Error("画布导出失败"))),
        type === "jpg" ? "image/jpeg" : "image/png",
        0.95,
      ),
    );
  }
  const gif = GIFEncoder();
  let frames = 0;
  const write = (f: any, img: any, delay: number) => {
    if (++frames > 900 || frames * d.w * d.h > 165000000)
      throw Error("画面过大，请缩小画布或减少帧数");
    render(c, d, f, img, false, true);
    const data = c.getContext("2d")!.getImageData(0, 0, d.w, d.h).data;
    const pal = quantize(data, 256, { format: "rgb565" });
    gif.writeFrame(applyPalette(data, pal), d.w, d.h, {
      palette: pal,
      delay: Math.max(20, delay),
      repeat: d.loop ? 0 : -1,
    });
    progress("正在合成 · 第 " + frames + " 帧");
  };
  for (const f of d.frames) {
    if (f.animated) {
      const img = await loadImg(f.id);
      const b = originals.get(img)!;
      const D = (window as any).ImageDecoder;
      if (!D)
        throw Error("此浏览器缺少动图解码器，请使用本机入口或 Windows 客户端");
      const decoder = new D({
        data: await b.arrayBuffer(),
        type: b.type,
        preferAnimation: true,
      });
      try {
        await decoder.tracks.ready;
        const n = decoder.tracks.selectedTrack.frameCount;
        for (let i = 0; i < n; i++) {
          const { image } = await decoder.decode({ frameIndex: i });
          try {
            write(
              f,
              image,
              (((image.duration || 100000) / 1000) * f.duration) / f.ms,
            );
          } finally {
            image.close();
          }
          if (i % 3 === 0) await new Promise((r) => setTimeout(r, 0));
        }
      } catch (e) {
        if (e instanceof DOMException || e instanceof TypeError)
          throw Error("动图帧读取失败，请重新打开原图或换用其他动图");
        throw e;
      } finally {
        decoder.close();
      }
    } else write(f, undefined, f.duration);
  }
  if (frames < 2) throw Error("请至少再添加一帧，或导入已有动图");
  gif.finish();
  return new Blob([gif.bytes()], { type: "image/gif" });
}
