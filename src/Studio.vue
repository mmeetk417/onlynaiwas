<script setup lang="ts">
import { ref, computed, nextTick, onMounted, onUnmounted, watch } from "vue";
import {
  Upload,
  Plus,
  Type,
  Smile,
  ImagePlus,
  Undo2,
  Redo2,
  Trash2,
  Crop,
  AlignCenter,
  ArrowUp,
  ArrowDown,
  ChevronLeft,
  ChevronRight,
  Download,
  Save,
  Eye,
  RotateCcw,
  Sparkles,
  Copy,
  Move,
  FolderOpen,
  X,
  Images,
  Check,
} from "lucide-vue-next";
import {
  state as s,
  api,
  desk,
  need,
  reload,
  notify,
  thumb,
  url,
  download,
  upload,
  nonce,
} from "./state";
import {
  freshDoc,
  frame,
  loadImg,
  render,
  output,
  clearImages,
} from "./canvas";
import Video from "./Video.vue";
import Motion from "./Motion.vue";
const confirm = window.confirm.bind(window);
const emit = defineEmits(["home", "library"]);
const d = ref<any>(freshDoc()),
  idx = ref(0),
  active = ref(-1),
  type = ref("png"),
  prompt = ref(""),
  method = ref("local"),
  lines = ref<string[]>([]),
  mode = ref(""),
  busy = ref(""),
  panel = ref("素材"),
  preview = ref(""),
  video = ref<any>(),
  c = ref<HTMLCanvasElement>(),
  list = ref<any[]>([]),
  q = ref(""),
  paint = ref(false),
  cropW = ref(640),
  cropH = ref(640),
  overlayJob = ref<any>(),
  allowed = ref("");
const undo = ref<string[]>([]),
  redo = ref<string[]>([]);
const current = computed(() => d.value.frames[idx.value]),
  layer = computed(() => d.value.layers[active.value]);
const gif = computed(() => s.tool === "GIF 制作");
const motion = ref<any>();
const manual = ref(false);
const single = computed(() => gif.value && !manual.value);
let lastCanvas = "";
async function chooseMode(v: string) {
  if (v !== "GIF 制作") return switchMode(v);
  switchMode(v);
  manual.value = false;
  if (current.value && !current.value.animated && d.value.frames.length === 1) {
    const fingerprint = JSON.stringify(d.value);
    if (fingerprint !== lastCanvas) {
      if (
        await motion.value.useCanvas(
          await output(d.value, idx.value, "png", () => {}),
        )
      )
        lastCanvas = fingerprint;
    }
  }
}
let moving: any,
  raf = 0;
function snap() {
  return JSON.stringify([d.value, idx.value, active.value]);
}
function mark() {
  undo.value.push(snap());
  if (undo.value.length > 60) undo.value.shift();
  redo.value = [];
}
async function back(rev = false) {
  const from = rev ? redo : undo,
    to = rev ? undo : redo;
  if (!from.value.length) return;
  to.value.push(snap());
  [d.value, idx.value, active.value] = JSON.parse(from.value.pop()!);
  await hydrate();
}
function draw() {
  if (c.value) render(c.value, d.value, current.value);
}
function animate() {
  cancelAnimationFrame(raf);
  draw();
  if (
    s.tab === "studio" &&
    c.value &&
    current.value?.animated &&
    !document.hidden
  )
    raf = requestAnimationFrame(animate);
}
watch([() => s.tab, () => s.tool, current, single], () => nextTick(animate));
watch(d, () => nextTick(draw), { deep: true });
function clear() {
  d.value = freshDoc();
  mode.value = "";
  allowed.value = "";
  prompt.value = "";
  active.value = -1;
  idx.value = 0;
  undo.value = [];
  redo.value = [];
  lines.value = [];
  overlayJob.value = null;
  clearImages();
  video.value?.clear();
  motion.value?.reset();
  lastCanvas = "";
  closePreview();
}
async function hydrate() {
  cropW.value = d.value.w;
  cropH.value = d.value.h;
  await Promise.all(
    [
      ...d.value.frames.map((f) => f.id),
      ...d.value.layers.map((a) => a.src).filter(Boolean),
    ].map(loadImg),
  );
  animate();
}
async function restore(x: any) {
  clear();
  d.value = JSON.parse(JSON.stringify(x.doc));
  d.value.id = x.id;
  switchMode(
    d.value.frames.length > 1 || current.value?.animated
      ? "GIF 制作"
      : "图片编辑",
  );
  await hydrate();
}
function job(x: any) {
  if (x.params.mode === "h3") {
    switchMode("GIF 制作");
    manual.value = false;
    motion.value.restore(x);
    return;
  }
  s.tool = "视频换角色";
  video.value.restore(x);
}
defineExpose({ open, restore, clear, job, chooseMode });
function switchMode(v: string) {
  s.tool = v;
  manual.value = gif.value;
  type.value = gif.value ? "gif" : "png";
  panel.value = "素材";
}
async function open(x: any, append = false) {
  if (x.unknown && allowed.value !== x.id) {
    if (
      !confirm(
        "这张素材的改编权待核验。请先核对详情中的来源，仅在有权使用时继续编辑。",
      )
    )
      return;
    allowed.value = x.id;
  }
  const img = await loadImg(x.id);
  const w = img.naturalWidth,
    h = img.naturalHeight,
    scale = Math.min(1, 1800 / Math.max(w, h));
  if (!append) {
    lastCanvas = "";
    mark();
    lines.value = [];
    mode.value = "";
    d.value = freshDoc();
    active.value = -1;
    overlayJob.value = null;
    idx.value = 0;
    switchMode(x.ms ? "GIF 制作" : "图片编辑");
  } else mark();
  if (!d.value.frames.length) {
    d.value.w = cropW.value = Math.round(w * scale);
    d.value.h = cropH.value = Math.round(h * scale);
    d.value.title = x.title || "我的表情";
  }
  if (d.value.frames.length >= 60) throw Error("最多 60 份素材");
  d.value.frames.push(frame(x.id, w, h, x.ms));
  idx.value = d.value.frames.length - 1;
  if (x.ms || d.value.frames.length > 1) switchMode("GIF 制作");
  await nextTick();
  animate();
}
async function take(e: any) {
  const files: File[] = Array.from(e.target.files);
  e.target.value = "";
  busy.value = "正在上传…";
  try {
    for (const f of files) {
      const a = await upload(f);
      await open(a, gif.value || files.length > 1);
    }
  } finally {
    busy.value = "";
  }
}
async function lookup() {
  list.value = (await api("browse?q=" + encodeURIComponent(q.value))).list;
}
async function sticker(x: any) {
  if (
    x.unknown &&
    !confirm("透明图来自 NaiwaHub，权利待核验。请确认有权使用后添加。")
  )
    return;
  await loadImg(x.id);
  mark();
  d.value.layers.push({
    src: x.id,
    x: 0.5,
    y: 0.5,
    size: Math.round(d.value.w * 0.32),
  });
  active.value = d.value.layers.length - 1;
  panel.value = "属性";
}
function add(text = "今天也要开心") {
  if (window.innerWidth <= 910)
    nextTick(() =>
      document
        .querySelector('.editor .props textarea[placeholder="输入文字"]')
        ?.scrollIntoView({ block: "center" }),
    );
  mark();
  d.value.layers.push({
    text,
    x: 0.5,
    y: Math.max(0.15, 0.86 - d.value.layers.length * 0.17),
    font: "Microsoft YaHei",
    size: Math.max(14, Math.round(d.value.w / 11)),
    color: "#ffffff",
    stroke: "#29251f",
    line: Math.max(1, Math.round(d.value.w / 85)),
  });
  active.value = d.value.layers.length - 1;
  panel.value = "属性";
}
function del() {
  if (layer.value) {
    mark();
    d.value.layers.splice(active.value, 1);
    active.value = -1;
  }
}
function order(arr: any[], i: number, j: number) {
  if (j < 0 || j >= arr.length) return;
  mark();
  arr.splice(j, 0, ...arr.splice(i, 1));
  if (arr === d.value.frames) idx.value = j;
  else active.value = j;
}
function point(e: PointerEvent) {
  const r = c.value!.getBoundingClientRect();
  return [(e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height];
}
function down(e: PointerEvent) {
  const [x, y] = point(e);
  active.value = d.value.layers.findLastIndex(
    (a) =>
      Math.abs(a.x - x) * d.value.w < a.bw / 2 + 5 &&
      Math.abs(a.y - y) * d.value.h < a.bh / 2 + 5,
  );
  const a = layer.value || current.value;
  if (!a) return;
  mark();
  moving = { a, x: x - a.x, y: y - a.y };
  c.value!.setPointerCapture(e.pointerId);
  panel.value = "属性";
}
function move(e: PointerEvent) {
  if (moving) {
    const [x, y] = point(e);
    moving.a.x = x - moving.x;
    moving.a.y = y - moving.y;
  }
}
function crop() {
  const w = Math.round(+cropW.value),
    h = Math.round(+cropH.value);
  if (!(w >= 32 && h >= 32 && w <= 4096 && h <= 4096))
    throw Error("画布边长需为 32 至 4096");
  mark();
  for (const f of d.value.frames)
    f.z *=
      Math.min(d.value.w / f.w, d.value.h / f.h) / Math.min(w / f.w, h / f.h);
  for (const a of [...d.value.frames, ...d.value.layers]) {
    a.x = 0.5 + ((a.x - 0.5) * d.value.w) / w;
    a.y = 0.5 + ((a.y - 0.5) * d.value.h) / h;
  }
  d.value.w = w;
  d.value.h = h;
}
function reset() {
  if (!current.value) return;
  mark();
  const f = current.value;
  d.value.layers = [];
  active.value = -1;
  f.x = f.y = 0.5;
  f.z = 1;
  const scale = Math.min(1, 1800 / Math.max(f.w, f.h));
  d.value.w = cropW.value = Math.round(f.w * scale);
  d.value.h = cropH.value = Math.round(f.h * scale);
}
async function make(fresh = false) {
  if (!prompt.value.trim() || busy.value) return;
  if (gif.value) return;
  const paid =
    method.value !== "local" &&
    s.configured?.[method.value === "image" ? "IMAGE" : "DEEPSEEK"];
  if (paid && !s.user) return need(() => make(fresh));
  if (
    paid &&
    !confirm(
      "将只发送文字给 " +
        (method.value === "image" ? "OpenAI 生图" : "DeepSeek") +
        "，服务商可能计费，是否继续？",
    )
  )
    return;
  busy.value = "正在挑图配字…";
  try {
    const r = await api("create", {
      q: prompt.value,
      base: current.value?.id || "",
      count: d.value.frames.length,
      method: paid ? method.value : "local",
      fresh,
      confirm: !!paid,
      nonce: nonce(),
    });
    if (r.target && r.target !== current.value?.id) {
      const m = r.target.startsWith("file-")
        ? {}
        : await api("source/" + r.target);
      await open({
        id: r.target,
        title: m.title?.zh,
        unknown: m.rightsUnknown,
        ms: m.ms || 0,
      });
    }
    lines.value = r.lines;
    mode.value = r.mode + (r.cached ? " · 缓存" : "");
    d.value.log = r.log;
    if (!r.spec.only && current.value && r.target === current.value.id) {
      if (fresh && layer.value?.text) {
        mark();
        layer.value.text = r.lines[0];
      } else add(r.lines[0]);
    }
    if (r.spec.format === "gif") await chooseMode("GIF 制作");
    panel.value = "属性";
    notify(r.log.at(-1));
  } finally {
    busy.value = "";
  }
}
function closePreview() {
  if (preview.value) URL.revokeObjectURL(preview.value);
  preview.value = "";
}
async function save(final = false) {
  if (!s.user) return need(() => save(final));
  busy.value = "正在保存…";
  try {
    const out = final
      ? (
          await upload(
            await output(
              d.value,
              idx.value,
              type.value,
              (t) => (busy.value = t),
            ),
          )
        ).id
      : "";
    const x = await api("save", {
      title: d.value.title,
      doc: d.value,
      id: d.value.id,
      out,
    });
    d.value.id = x.id;
    notify(final ? "成品和可编辑图层已保存" : "草稿已保存");
    await reload();
  } finally {
    busy.value = "";
  }
}
async function exportFile(action = "download") {
  busy.value = "正在处理…";
  try {
    const ext = action === "copy" ? "png" : type.value;
    const b = await output(d.value, idx.value, ext, (t) => (busy.value = t));
    if (action === "preview") {
      closePreview();
      preview.value = URL.createObjectURL(b);
    } else await download(b, ext, action === "copy");
  } finally {
    busy.value = "";
  }
}
async function overlay(x: any) {
  await open(x.poster);
  overlayJob.value = x;
  notify("添加文字或贴纸后，点「应用到视频」");
}
async function applyVideo() {
  const j = overlayJob.value;
  d.value.w = j.w;
  d.value.h = j.h;
  const b = await upload(await output(d.value, 0, "overlay", () => {}));
  s.tool = "视频换角色";
  video.value.setOverlay(b.id);
}
function keys(e: KeyboardEvent) {
  if (
    s.tab !== "studio" ||
    s.login ||
    single.value ||
    s.tool === "视频换角色" ||
    ["INPUT", "TEXTAREA", "SELECT"].includes((e.target as any)?.tagName)
  )
    return;
  if (e.key === "Escape") closePreview();
  if (e.ctrlKey && ["s", "z", "y"].includes(e.key.toLowerCase())) {
    e.preventDefault();
    if (e.key === "s") save();
    else back(e.key === "y" || e.shiftKey);
  }
  if (e.key === "Delete") del();
  if (layer.value && e.key.startsWith("Arrow")) {
    e.preventDefault();
    mark();
    layer.value.x +=
      (e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0) / d.value.w;
    layer.value.y +=
      (e.key === "ArrowDown" ? 1 : e.key === "ArrowUp" ? -1 : 0) / d.value.h;
  }
}
onMounted(() => {
  window.addEventListener("keydown", keys);
  document.addEventListener("visibilitychange", animate);
});
onUnmounted(() => {
  window.removeEventListener("keydown", keys);
  cancelAnimationFrame(raf);
});
watch(
  () => s.tab,
  (v) => {
    if (v === "studio" && !list.value.length) lookup();
  },
);
</script>
<template>
  <main class="wrap workshop">
    <div class="toolhead row">
      <h1>奶娃创意工坊</h1>
      <div class="row tabs">
        <button
          v-for="v in ['图片编辑', 'GIF 制作', '视频换角色']"
          :class="{ active: s.tool === v }"
          @click="chooseMode(v)"
        >
          {{
            v === "图片编辑"
              ? "编辑图片"
              : v === "GIF 制作"
                ? "制作 GIF"
                : "替换视频人物"
          }}
        </button>
      </div>
      <button class="btn push" @click="emit('library')">
        <FolderOpen />作品库
      </button>
    </div>
    <Video
      v-show="s.tool === '视频换角色'"
      ref="video"
      @gif="open"
      @overlay="overlay"
    />
    <Motion
      v-show="single"
      :visible="single && s.tab === 'studio'"
      ref="motion"
      @edit="open"
      @manual="manual = true"
    />
    <template v-if="s.tool !== '视频换角色' && !single">
      <div v-if="gif" class="row manual-header">
        <button class="btn" @click="chooseMode('GIF 制作')">
          <ChevronLeft />一张图生成动作
        </button>
        <b>逐帧编辑</b>
        <small>添加多张图片或打开已有动图，调整顺序和停留时间。</small>
      </div>
      <div class="row mobile">
        <button @click="panel = panel === '素材' ? '' : '素材'">
          素材与贴纸</button
        ><button @click="panel = panel === '属性' ? '' : '属性'">
          {{ gif ? "图层与属性" : "图层与助手" }}
        </button>
      </div>
      <div class="editor">
        <aside class="box tools" :class="{ visible: panel === '素材' }">
          <label class="primary"
            ><Upload />{{ gif ? "添加本地帧" : "上传图片"
            }}<input
              hidden
              type="file"
              multiple
              accept="image/gif,image/webp,image/png,image/jpeg"
              @change="take"
          /></label>
          <h3><Smile />角色贴纸</h3>
          <div class="stickers">
            <button v-for="x in s.stickers" @click="sticker(x)">
              <img loading="lazy" :src="thumb(x.id)" :title="x.title" />
            </button>
          </div>
          <h3><Images />从图库选{{ gif ? "帧" : "图" }}</h3>
          <form class="row" @submit.prevent="lookup">
            <input v-model="q" placeholder="搜角色、动作" /><button
              title="搜索"
            >
              <Images />
            </button>
          </form>
          <div class="picker">
            <button v-for="x in list" @click="open(x, gif)" :title="x.title">
              <img :src="thumb(x.id)" loading="lazy" /><b v-if="x.ms">动</b>
            </button>
          </div>
        </aside>
        <div class="stage box">
          <div class="row controls">
            <button title="撤销" :disabled="!undo.length" @click="back()">
              <Undo2 /></button
            ><button title="重做" :disabled="!redo.length" @click="back(true)">
              <Redo2 /></button
            ><button title="重置" @click="reset"><RotateCcw /></button
            ><button class="btn" @click="add()"><Type />加字</button
            ><button class="btn" @click="paint = !paint"><Crop />裁剪</button
            ><button
              title="新建"
              class="push"
              @click="confirm('清空当前画布？') && clear()"
            >
              <Plus />
            </button>
          </div>
          <div class="row crop" v-if="paint">
            <input type="number" min="32" v-model="cropW" />×<input
              type="number"
              min="32"
              v-model="cropH"
            /><button class="btn" @click="crop">居中裁剪</button>
          </div>
          <div class="board">
            <canvas
              ref="c"
              :style="{ '--ratio': d.w / d.h }"
              @pointerdown="down"
              @pointermove="move"
              @pointerup="moving = null"
              @pointercancel="moving = null"
            ></canvas>
            <div class="empty" v-if="!current">
              <img v-if="s.ready" :src="thumb('ui-little-front')" /><b
                >今天做点什么？</b
              >
              <div class="row">
                <button class="btn" @click="emit('home')">去图库挑图</button
                ><label class="primary"
                  >本地选图<input
                    hidden
                    type="file"
                    accept="image/*"
                    multiple
                    @change="take"
                /></label>
              </div>
              <small>也可以让创作助手帮你选</small>
            </div>
          </div>
          <div class="row controls" v-if="current">
            <Move />底图<input
              type="range"
              min=".1"
              max="6"
              step=".01"
              v-model.number="current.z"
              @pointerdown="mark"
            /><small>{{ d.w }} × {{ d.h }}</small
            ><button class="push" @click="exportFile('preview')">
              <Eye />预览
            </button>
          </div>
          <template v-if="gif && current"
            ><div class="frames">
              <button
                v-for="(x, i) in d.frames"
                :class="{ active: i === idx }"
                @click="idx = i"
              >
                <img :src="thumb(x.id)" /> {{ i + 1 }}
              </button>
            </div>
            <div class="row controls">
              <button title="前移" @click="order(d.frames, idx, idx - 1)">
                <ChevronLeft /></button
              ><button title="后移" @click="order(d.frames, idx, idx + 1)">
                <ChevronRight /></button
              ><input
                class="short"
                type="number"
                min="20"
                max="60000"
                @focus="mark"
                v-model.number="current.duration"
              />毫秒
              <label><input type="checkbox" v-model="d.loop" />循环</label
              ><button
                title="移除帧"
                @click="
                  mark();
                  d.frames.splice(idx, 1);
                  idx = 0;
                "
              >
                <Trash2 />
              </button></div
          ></template>
          <div class="row controls" v-if="current">
            <input
              v-model="d.title"
              maxlength="48"
              placeholder="作品名称"
            /><button class="btn" :disabled="!!busy" @click="save()">
              <Save />存草稿</button
            ><button class="btn" :disabled="!!busy" @click="save(true)">
              保存成品
            </button>
          </div>
          <div class="row controls" v-if="current">
            <button v-if="overlayJob" class="primary" @click="applyVideo">
              应用到视频</button
            ><button v-if="desk" @click="exportFile('copy')">
              <Copy />复制</button
            ><select v-model="type" class="push">
              <option value="png">PNG</option>
              <option value="jpg">JPG</option>
              <option value="gif">GIF</option></select
            ><button class="primary" @click="exportFile()" :disabled="!!busy">
              <Download />导出
            </button>
          </div>
          <small v-if="busy">{{ busy }}</small>
        </div>
        <aside class="box props" :class="{ visible: panel === '属性' }">
          <template v-if="!gif">
            <h3><Sparkles />创作助手</h3>
            <textarea
              v-model="prompt"
              rows="3"
              placeholder="奶娃躺在床上不想上早八，配一句抽象文案"
            ></textarea>
            <div class="row">
              <select v-model="method">
                <option value="local">选图配文 · 免费</option>
                <option v-if="s.configured?.DEEPSEEK" value="deepseek">
                  DeepSeek 配文
                </option>
                <option v-if="s.configured?.IMAGE" value="image">
                  AI 生图
                </option></select
              ><button class="primary push" @click="make()" :disabled="!!busy">
                创作
              </button>
            </div>
            <template v-if="mode"
              ><small>{{ mode }} · {{ d.log.join(" → ") }}</small
              ><button class="tag" v-for="t in lines" @click="add(t)">
                {{ t }}</button
              ><button class="text" @click="make(true)">
                换一组
              </button></template
            >
          </template>
          <h3>图层与属性</h3>
          <div class="layers">
            <div
              class="row"
              v-for="(l, i) in d.layers"
              :class="{ active: i === active }"
            >
              <button @click="active = i">
                {{ l.src ? "角色贴纸" : l.text }}</button
              ><button
                class="push"
                title="上移"
                @click="order(d.layers, i, i + 1)"
              >
                <ArrowUp /></button
              ><button title="下移" @click="order(d.layers, i, i - 1)">
                <ArrowDown />
              </button>
            </div>
          </div>
          <small v-if="!layer">在画布上拖动图层，点击空白处可移动底图。</small>
          <template v-else>
            <textarea
              v-if="!layer.src"
              v-model="layer.text"
              @focus="mark"
              rows="2"
              maxlength="240"
              placeholder="输入文字"
            ></textarea>
            <div class="row" v-if="!layer.src">
              <select v-model="layer.font" @focus="mark">
                <option value="Microsoft YaHei">微软雅黑</option>
                <option value="SimSun">宋体</option>
                <option value="KaiTi">楷体</option>
                <option value="SimHei">黑体</option></select
              ><label
                >字色<input type="color" @focus="mark" v-model="layer.color"
              /></label>
            </div>
            <label
              >大小 {{ layer.size }}
              <input
                type="range"
                min="8"
                :max="layer.src ? d.w : d.w * 0.5"
                v-model.number="layer.size"
                @pointerdown="mark"
            /></label>
            <div class="row" v-if="!layer.src">
              描边<input
                type="color"
                @focus="mark"
                v-model="layer.stroke"
              /><input
                type="range"
                min="0"
                :max="Math.max(12, d.w / 25)"
                v-model.number="layer.line"
                @pointerdown="mark"
              />
            </div>
            <div class="row">
              <button
                class="btn"
                @click="
                  mark();
                  layer.x = 0.5;
                "
              >
                <AlignCenter />居中</button
              ><button
                @click="
                  mark();
                  layer.y = 0.5;
                "
              >
                垂直居中</button
              ><button title="删除图层" class="push" @click="del">
                <Trash2 />
              </button>
            </div>
          </template>
        </aside></div
    ></template>
    <div v-if="preview" class="veil" @click="closePreview">
      <div class="pop">
        <button class="cross" @click="closePreview"><X /></button
        ><img class="full" :src="preview" />
      </div>
    </div>
  </main>
</template>
