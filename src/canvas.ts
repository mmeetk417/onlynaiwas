import { url } from "./state";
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
export async function loadImg(id: string) {
  if (images.has(id)) return images.get(id)!;
  const img = new Image();
  img.src = url(id);
  await img.decode();
  if (images.size > 80) images.delete(images.keys().next().value);
  images.set(id, img);
  return img;
}
export function clearImages() {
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
      const b = await fetch(url(f.id)).then((r) => r.blob());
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
      } finally {
        decoder.close();
      }
    } else write(f, undefined, f.duration);
  }
  if (frames < 2) throw Error("请至少再添加一帧，或导入已有动图");
  gif.finish();
  return new Blob([gif.bytes()], { type: "image/gif" });
}
