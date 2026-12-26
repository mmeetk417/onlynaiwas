<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { Pause, Play, RotateCcw } from "lucide-vue-next";

const props = defineProps<{
  video?: HTMLVideoElement;
  result: boolean;
  playing: boolean;
  visible: boolean;
}>();
const emit = defineEmits(["play"]);
const crop = defineModel<number[]>({ required: true });

class CropController {
  readonly open = ref(false);
  readonly source = ref<HTMLCanvasElement>();
  readonly preview = ref<HTMLCanvasElement>();
  readonly dimensions = ref("");
  readonly labels = ["左", "上", "宽", "高"];
  private readonly enabled = computed(() => this.open.value && props.visible);

  constructor() {
    watch([this.enabled, () => props.video], ([active, v], _, cleanup) => {
      this.dimensions.value = "";
      if (!active || !v) return;
      let animation = 0;
      const animate = () => {
        cancelAnimationFrame(animation);
        this.draw();
        if (!v!.paused && !v!.ended) animation = requestAnimationFrame(animate);
      };
      const events = ["loadeddata", "seeked", "playing", "pause", "ended"];
      for (const name of events) v.addEventListener(name, animate);
      animate();
      cleanup(() => {
        cancelAnimationFrame(animation);
        for (const name of events) v.removeEventListener(name, animate);
      });
    }, { flush: "post" });
    watch(crop, this.draw, { flush: "post" });
  }

  readonly change = (i: number, e: Event) => {
    const values = crop.value.map(n => Math.round(n * 100));
    const next = Math.round((e.target as HTMLInputElement).valueAsNumber * 100);
    values[i] = next;
    // Moving an edge shrinks the crop if necessary. Growing it moves the origin back.
    const other = (i + 2) % 4;
    values[other] = Math.min(values[other], 100 - next);
    crop.value = values.map(n => n / 100);
  };

  readonly fit = (canvas: HTMLCanvasElement, w: number, h: number) => {
    const scale = Math.min(1, 720 / Math.max(w, h));
    const width = Math.max(1, Math.round(w * scale));
    const height = Math.max(1, Math.round(h * scale));
    if (canvas.width !== width) canvas.width = width;
    if (canvas.height !== height) canvas.height = height;
    return canvas.getContext("2d")!;
  };

  private readonly draw = () => {
    const v = props.video, left = this.source.value, right = this.preview.value;
    if (!this.enabled.value || !v || !left || !right || v.readyState < 2) return;
    const W = v.videoWidth, H = v.videoHeight;
    if (!W || !H) return;
    const [u, t, rw, rh] = crop.value;
    // Use the same even crop dimensions as the FFmpeg filter before output scaling.
    const w = Math.max(2, Math.floor(W * rw / 2) * 2);
    const h = Math.max(2, Math.floor(H * rh / 2) * 2);
    const x = Math.min(W - w, Math.round(W * u)) & ~1;
    const y = Math.min(H - h, Math.round(H * t)) & ~1;
    this.dimensions.value = w + " × " + h;
    const ctx = this.fit(left, W, H);
    ctx.drawImage(v, 0, 0, left.width, left.height);
    const sx = left.width / W, sy = left.height / H;
    ctx.beginPath();
    ctx.rect(0, 0, left.width, left.height);
    ctx.rect(x * sx, y * sy, w * sx, h * sy);
    ctx.fillStyle = "rgba(12, 10, 7, .65)";
    ctx.fill("evenodd");
    ctx.strokeStyle = "#fdde67";
    ctx.lineWidth = 4;
    ctx.strokeRect(x * sx, y * sy, w * sx, h * sy);
    this.fit(right, w, h).drawImage(v, x, y, w, h, 0, 0, right.width, right.height);
  };
}

const {
  open, source, preview, dimensions, labels, change, fit
} = new CropController();
</script>

<template>
  <details class="crop-view" @toggle="open = ($event.target as HTMLDetailsElement).open">
    <summary>裁剪画面 · 实时预览</summary>
    <template v-if="open">
      <div class="crop-pair">
        <figure>
          <figcaption>{{ result ? "结果" : "原片" }} · 选区</figcaption>
          <div><canvas ref="source" aria-label="裁剪选区" /></div>
        </figure>
        <figure>
          <figcaption>裁剪后 <small>{{ dimensions }}</small></figcaption>
          <div><canvas ref="preview" aria-label="裁剪后预览" /></div>
        </figure>
      </div>
      <div class="row crop-tools">
        <button class="btn" @click="emit('play')">
          <Pause v-if="playing" /><Play v-else />{{ playing ? "暂停预览" : "播放预览" }}
        </button>
        <button class="push" @click="crop = [0, 0, 1, 1]"><RotateCcw />重置裁剪</button>
      </div>
      <label v-for="(label, i) in labels" :key="label">
        {{ label }}
        <input type="range" :aria-label="'裁剪' + label" :min="i < 2 ? 0 : 0.05"
          :max="i < 2 ? 0.95 : 1" step="0.01" :value="crop[i]" @input="change(i, $event)" />
        <output>{{ Math.round(crop[i] * 100) }}%</output>
      </label>
    </template>
  </details>
</template>

<style scoped>
summary { font-weight: 700; cursor: pointer; }
.crop-pair { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin: 12px 0; }
figure { margin: 0; }
figcaption { display: flex; gap: 6px; align-items: center; flex-wrap: wrap; font-weight: 650; margin-bottom: 6px; }
figcaption small { font-weight: 400; }
figure div { display: grid; place-items: center; height: clamp(140px, 20vw, 290px); background: #25221d; border-radius: 12px; overflow: hidden; }
canvas { width: 100%; height: 100%; object-fit: contain; min-height: 0; }
.crop-tools { margin-bottom: 10px; }
.crop-tools button { font-size: 13px; gap: 5px; }
label { display: grid; grid-template-columns: 1.5em 1fr 3.5em; gap: 8px; align-items: center; min-height: 32px; }
output { text-align: right; font-variant-numeric: tabular-nums; }
@media(max-width:600px) {
  .crop-pair { gap: 6px; }
  figcaption { font-size: 12px; min-height: 38px; align-content: center; }
  .crop-tools .btn { padding: 6px 9px; }
}
</style>
