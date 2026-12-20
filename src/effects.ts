import { GIFEncoder, quantize, applyPalette } from "gifenc";

// Browser-only effects. The source picture stays intact; no person or pose synthesis.
export const presets = ["飘雪", "星星闪烁", "爱心上浮", "镜头推进"];
export async function effect(
  source: Blob,
  name: string,
  progress: (frame: number) => void,
) {
  const img = await createImageBitmap(source);
  try {
    const c = document.createElement("canvas");
    const k = Math.min(1, 400 / Math.max(img.width, img.height));
    const w = (c.width = Math.max(1, Math.round(img.width * k)));
    const h = (c.height = Math.max(1, Math.round(img.height * k)));
    const ctx = c.getContext("2d", { willReadFrequently: true })!;
    const gif = GIFEncoder(),
      frames = 32;
    const tau = Math.PI * 2,
      unit = Math.min(w, h) / 300;
    const heart = new Path2D("M0 9 C-16 -1 -9 -12 0 -5 C9 -12 16 -1 0 9Z");
    const star = new Path2D(
      "M0 -12 Q1 -1 9 0 Q1 1 0 12 Q-1 1 -9 0 Q-1 -1 0 -12Z",
    );
    for (let i = 0; i < frames; i++) {
      const t = i / frames;
      const zoom = name === presets[3] ? 1 + 0.11 * (1 - Math.cos(tau * t)) : 1;
      ctx.fillStyle = "#fff";
      ctx.fillRect(0, 0, w, h);
      ctx.drawImage(
        img,
        ((1 - zoom) * w) / 2,
        ((1 - zoom) * h) / 2,
        w * zoom,
        h * zoom,
      );
      for (
        let n = 1;
        n <= (name === presets[0] ? 54 : 16) && name !== presets[3];
        n++
      ) {
        const f = (n * 0.618 + t) % 1,
          phase = f * tau;
        const x = ((n * 0.373) % 1) * w + unit * 10 * Math.sin(phase);
        const y = (h + 44 * unit) * f - 22 * unit;
        ctx.save();
        ctx.shadowColor = "#4d2e2a77";
        ctx.shadowBlur = 3 * unit;
        if (name === presets[0]) {
          ctx.fillStyle = "#fff";
          ctx.globalAlpha = 0.65 + 0.35 * Math.sin(phase / 2);
          ctx.beginPath();
          ctx.arc(x, y, (1.2 + (n % 4) * 0.64) * unit, 0, tau);
          ctx.fill();
        } else {
          const spark = name === presets[1];
          ctx.translate(x, spark ? ((n * 0.723) % 1) * h : h - y);
          ctx.rotate(0.25 * Math.cos(phase));
          const r =
            unit *
            (spark
              ? 0.12 + 1.3 * Math.sin(phase) ** 4
              : 0.55 + 0.45 * Math.sin(phase / 2));
          ctx.scale(r, r);
          ctx.fillStyle = spark ? "#ffe36a" : n % 2 ? "#ff6380" : "#ff9f9f";
          ctx.strokeStyle = "#fff";
          ctx.lineWidth = 1.5;
          ctx.fill(spark ? star : heart);
          ctx.stroke(spark ? star : heart);
        }
        ctx.restore();
      }
      const data = ctx.getImageData(0, 0, w, h).data;
      const palette = quantize(data, 256, { format: "rgb565" });
      gif.writeFrame(applyPalette(data, palette), w, h, {
        palette,
        delay: 80,
        repeat: 0,
      });
      progress(i + 1);
      if (!(i % 2)) await new Promise((r) => setTimeout(r, 0));
    }
    gif.finish();
    return new Blob([gif.bytes()], { type: "image/gif" });
  } finally {
    img.close();
  }
}
