<script setup lang="ts">
import { ref, computed, onUnmounted, watch } from "vue";
import {
  Upload,
  Download,
  Sparkles,
  Images,
  Film,
  X,
  WandSparkles,
  RefreshCw,
  Pencil,
  Check,
  ArrowRight,
  ImagePlus as ImagePlusIcon,
  Shuffle,
} from "lucide-vue-next";
import {
  api,
  state as s,
  thumb,
  url,
  upload,
  download,
  need,
  notify,
  nonce,
  size,
  stamp,
  reload,
} from "./state";
import { loadImg, frame, freshDoc } from "./canvas";
import { presets, effect } from "./effects";

const emit = defineEmits(["edit", "manual"]);
const props = defineProps<{ visible: boolean }>();
const source = ref(""),
  title = ref(""),
  prompt = ref(""),
  seconds = ref(5);
const choices = ref<any[]>([]),
  task = ref<any>(),
  quote = ref<any>(),
  rights = ref(false);
const working = ref(""),
  issue = ref(""),
  local = ref(""),
  showOriginal = ref(false);
const localTitle = ref("");
const input = ref<HTMLInputElement>(),
  textBox = ref<HTMLTextAreaElement>(),
  preview = ref<HTMLDivElement>();
const clock = ref(Date.now() / 1000);
const examples = [
  "慢慢握紧拳头，抬头看向前方",
  "朝镜头眨眨眼，笑着挥手",
  "左右摇头，再回到起始姿势",
];
const recent = computed(() =>
  s.jobs.filter((x: any) => x.params.mode === "h3"),
);
const price = computed(() => s.motion?.rate * seconds.value);
const result = computed(() => local.value || task.value?.result);
const output = computed(() =>
  result.value && !showOriginal.value ? result.value : source.value,
);
const pending = computed(
  () =>
    task.value &&
    !["完成", "失败", "待恢复", "提交状态未知", "转码待重试"].includes(
      task.value.state,
    ),
);
const locked = computed(() => !!working.value || pending.value);
const localEffect = computed(() => {
  const text = prompt.value
    .trim()
    .replace(/^(让)?(画面|图片|照片|背景)?(中|里)?(加上|开始|出现)?/, "")
    .replace(/[。！! ]+$/, "");
  return presets.find(
    (x, i) =>
      x === text ||
      [
        /^(下雪|下起雪来|飘起雪花|雪花飘落)$/,
        /^(星星闪烁|闪闪发光|星光闪烁)$/,
        /^(爱心飘起来|飘爱心|冒爱心)$/,
        /^(推近镜头|慢慢放大|镜头慢慢拉近)$/,
      ][i].test(text),
  );
});
let seq = 0;
const timer = setInterval(() => {
  if (props.visible) clock.value = Date.now() / 1000;
}, 1000);
onUnmounted(() => clearInterval(timer));
watch(
  () => s.jobs,
  (jobs) => {
    if (task.value) task.value = jobs.find((j: any) => j.id === task.value.id);
  },
);
watch(
  () => props.visible,
  async (v) => {
    if (!v) {
      quote.value = null;
      return;
    }
    if (!source.value && !working.value) {
      const last = recent.value.find(
        (j: any) => !["完成", "失败"].includes(j.state),
      );
      if (last) restore(last);
    }
    if (!choices.value.length) await shuffle();
  },
);
async function shuffle() {
  const seed = crypto.getRandomValues(new Uint32Array(1))[0] || 1;
  choices.value = (
    await api("browse?fmt=" + encodeURIComponent("静态图") + "&shuffle=" + seed)
  ).list
    .filter((x: any) => !x.ms)
    .slice(0, 12);
}
function reset() {
  seq++;
  working.value =
    source.value =
    title.value =
    prompt.value =
    local.value =
    issue.value =
      "";
  task.value = quote.value = null;
  seconds.value = 5;
  showOriginal.value = false;
}
function pick(id: string, label: string) {
  if (locked.value) return;
  source.value = id;
  title.value = label;
  task.value = quote.value = null;
  local.value = issue.value = "";
  showOriginal.value = false;
}
async function run(label: string, fn: (id: number) => Promise<void>) {
  if (working.value) return;
  const id = ++seq;
  issue.value = "";
  working.value = label;
  try {
    await fn(id);
  } catch (e: any) {
    if (seq === id) issue.value = e.message || "操作未完成，请重试";
  } finally {
    if (seq === id) working.value = "";
  }
}
async function chooseFile(e: Event) {
  const target = e.target as HTMLInputElement,
    file = target.files?.[0];
  target.value = "";
  if (!file || locked.value) return;
  await setImage(file, file.name);
}
async function setImage(file: Blob, label: string) {
  await run("读取图片…", async (id) => {
    if (file.size > s.motion.maxBytes)
      throw Error("请选择 20 MiB 以内的静态图片");
    const info = await upload(file);
    if (info.frames !== 1 || !["webp", "png", "jpeg"].includes(info.format))
      throw Error("请选择单张静态图。已有 GIF 请点「逐帧编辑」。");
    if (seq === id) {
      working.value = "";
      pick(info.id, label);
    }
  });
}
async function useCanvas(file: Blob) {
  if (locked.value) return false;
  await setImage(file, "来自图片编辑");
  return !issue.value;
}
async function gallery(x: any) {
  if (
    locked.value ||
    (x.unknown &&
      !window.confirm(
        "此图库素材的改编权待核验。请仅在有权使用时继续，选图不会发给外部服务。",
      ))
  )
    return;
  await loadImg(x.id);
  pick(x.id, x.title);
}
function restore(x: any) {
  reset();
  task.value = x;
  source.value = x.params.image;
  prompt.value = x.params.prompt;
  seconds.value = x.params.seconds;
  title.value = "历史首帧";
}
function focusResult() {
  if (window.innerWidth < 850)
    preview.value?.scrollIntoView({ block: "center", behavior: "smooth" });
}
async function generate() {
  if (locked.value || quote.value) return;
  if (!source.value) {
    input.value?.click();
    return;
  }
  if (!prompt.value.trim()) {
    textBox.value?.focus();
    issue.value = "写一句动作描述，或点下方示例。";
    return;
  }
  const name = localEffect.value;
  if (name) {
    return run("正在合成…", async (id) => {
      const blob = await readSource();
      const out = await effect(blob, name, (n) => {
        if (seq !== id) throw Error("已取消");
        working.value = "合成 GIF · " + n + "/32";
      });
      const f = await upload(out);
      if (seq !== id) return;
      task.value = null;
      local.value = f.id;
      localTitle.value = prompt.value;
      showOriginal.value = false;
      focusResult();
    });
  }
  if (!s.user) return need(generate);
  await run("核对图片和费用…", async (id) => {
    if (!s.configured?.VIGGLE)
      throw Error("服务器暂未配置 Viggle，可先使用免费特效。");
    if (!s.user.daily) {
      await reload();
      if (!s.user?.daily)
        throw Error(
          "当前账号未开通 AI 动作。请联系机主授权，或选一个免费特效。",
        );
    }
    let image = source.value;
    if (!image.startsWith("file-")) {
      const blob = await readSource();
      if (blob.size > s.motion.maxBytes)
        throw Error("图片超过 20 MiB，请缩小后重试");
      image = (await upload(blob)).id;
    }
    if (seq !== id || !props.visible) return;
    const q = await api("motion", {
      image,
      prompt: prompt.value.trim(),
      seconds: seconds.value,
      nonce: nonce(),
    });
    if (seq !== id || !props.visible) return;
    rights.value = false;
    quote.value = q;
  });
}
async function readSource() {
  const r = await fetch(url(source.value));
  if (!r.ok) throw Error("图片读取失败，请重新选图");
  return r.blob();
}
async function pay() {
  const q = quote.value;
  if (!q || !rights.value || working.value) return;
  await run("登记任务…", async (id) => {
    const j = await api("confirm/" + q.id, {
      credits: q.price.credits,
      confirm: true,
      rights: true,
    });
    if (seq !== id) return;
    quote.value = null;
    source.value = j.params.image;
    task.value = j;
    local.value = "";
    showOriginal.value = false;
    s.jobs = [j, ...s.jobs.filter((x: any) => x.id !== j.id)];
    focusResult();
  });
}
async function resume() {
  await run("恢复任务…", async (id) => {
    const j = await api("resume/" + task.value.id, {});
    if (seq === id) {
      task.value = j;
      s.jobs = [j, ...s.jobs.filter((x: any) => x.id !== j.id)];
    }
  });
}
async function edit() {
  emit("edit", await api("info/" + result.value));
}
async function save() {
  if (!s.user) return need(save);
  await run("保存中…", async (id) => {
    const x = await api("info/" + result.value);
    const doc = {
      ...freshDoc(),
      w: x.width,
      h: x.height,
      title: (
        task.value?.params.prompt ||
        localTitle.value ||
        "我的动图"
      ).slice(0, 46),
      frames: [frame(x.id, x.width, x.height, x.ms)],
      log: [task.value ? "Viggle H3 首帧动画" : "本地动效", "循环 GIF"],
    };
    await api("save", { doc, title: doc.title, out: x.id });
    await reload();
    if (seq === id) notify("动图已保存到我的作品");
  });
}
defineExpose({ reset, restore, useCanvas });
</script>
<template>
  <div class="motion">
    <section class="box motion-pic">
      <div class="row">
        <h2><i>1</i>选一张图片</h2>
        <button class="btn push" :disabled="locked" @click="input?.click()">
          <Upload />{{ source ? "换一张" : "上传图片" }}
        </button>
        <input
          type="file"
          hidden
          accept="image/jpeg,image/png,image/webp"
          ref="input"
          @change="chooseFile"
        />
      </div>
      <div class="motion-screen" ref="preview">
        <img
          v-if="output"
          :src="url(output)"
          :alt="result && !showOriginal ? '生成的 GIF' : '动画首帧'"
        />
        <button v-else class="choose" @click="input?.click()">
          <ImagePlusIcon />
          <b>点击上传一张静态图</b>
          <small>PNG、JPG、WebP · 最大 20 MiB</small>
        </button>
        <span v-if="source">{{
          result && !showOriginal ? "GIF 预览" : "首帧"
        }}</span>
        <button
          class="btn compare"
          v-if="result"
          @click="showOriginal = !showOriginal"
        >
          {{ showOriginal ? "播放 GIF" : "看原图" }}
        </button>
      </div>
      <div v-if="result" class="row downloads">
        <button class="primary" @click="download(result, 'gif')">
          <Download />下载 GIF
        </button>
        <button class="btn" @click="save" :disabled="locked">保存作品</button>
        <button class="btn" @click="edit"><Pencil />加字 / 贴纸</button>
      </div>
      <div class="row">
        <b><Images /> 从图库挑一张</b>
        <button class="push" @click="shuffle"><Shuffle />换一批</button>
      </div>
      <div class="motion-strip">
        <button
          v-for="x in choices"
          :key="x.id"
          :title="x.title"
          :disabled="locked"
          :class="{ selected: source === x.id }"
          @click="gallery(x)"
        >
          <img :src="thumb(x.id)" :alt="x.title" />
        </button>
      </div>
      <small v-if="title" class="pic-name">{{ title }}</small>
    </section>
    <section class="box motion-settings">
      <h2><i>2</i>想让它怎么动？</h2>
      <div>
        <textarea
          ref="textBox"
          rows="4"
          v-model="prompt"
          :disabled="locked"
          maxlength="500"
          aria-label="动作描述"
          placeholder="例如，先看着手心，慢慢握拳，抬头直视前方。镜头保持不动。"
          @input="issue = ''"
        />
        <div class="row examples">
          <button
            v-for="t in examples"
            :disabled="locked"
            @click="
              prompt = t;
              issue = '';
            "
          >
            {{ t }}
          </button>
        </div>
      </div>
      <template v-if="!localEffect">
        <div class="row times">
          <b>时长</b>
          <button
            v-for="n in s.motion?.seconds"
            :disabled="locked"
            :class="{ selected: seconds === n }"
            @click="seconds = n"
          >
            {{ n }} 秒
          </button>
        </div>
        <small
          >Viggle H3 根据首帧生成动作，自动转成循环
          GIF。确认费用后才会发送图片和描述。</small
        >
      </template>
      <small v-else>免费特效 · 浏览器本地合成，保留原图内容。</small>
      <button class="primary generate" :disabled="locked" @click="generate">
        <WandSparkles />{{
          working ||
          (pending
            ? task.state + "…"
            : !source
              ? "先选一张图片"
              : localEffect
                ? "免费生成 GIF"
                : "生成 GIF · 预计 " + price + " 积分")
        }}
      </button>
      <p role="alert" v-if="issue && !quote">{{ issue }}</p>
      <small
        v-else-if="
          !localEffect && !pending && !result && s.user && !s.user.daily
        "
        >账号尚未开通共享积分，可先试试下面的免费特效。</small
      >
      <div class="motion-task" v-if="task" aria-live="polite">
        <b>AI 动作 · {{ task.state }}</b>
        <small v-if="pending"
          >已等待 {{ Math.max(0, Math.floor(clock - task.created)) }} 秒 ·
          最近查询 {{ stamp(task.last) }}</small
        >
        <small v-if="task.state === '取回视频'">
          视频已生成。{{
            task.error && task.next > clock
              ? "将在 " + Math.ceil(task.next - clock) + " 秒后重试下载。"
              : "正在下载原视频。"
          }}
        </small>
        <small v-else-if="task.state === '正在转码'"
          >原视频已保存，正在本地转换 GIF。</small
        >
        <small v-else-if="task.state === '排队' && !task.readyAt"
          >排位 {{ task.details?.queue_position ?? "服务商未提供" }} · 预计等待
          {{
            task.details?.estimated_wait_seconds != null
              ? task.details.estimated_wait_seconds + " 秒"
              : "服务商未提供"
          }}</small
        >
        <small v-if="task.error">{{ task.error }}</small>
        <button
          v-if="['待恢复', '转码待重试'].includes(task.state)"
          class="btn"
          :disabled="!!working"
          @click="resume"
        >
          <RefreshCw />{{ task.mp4 ? "免费重试转 GIF" : "继续查询" }}
        </button>
        <small v-if="task.result"
          >{{ task.resultInfo.width }} × {{ task.resultInfo.height }} ·
          {{ task.resultInfo.frames }} 帧 ·
          {{ size(task.resultInfo.bytes) }}</small
        >
        <button class="btn" v-if="task.mp4" @click="download(task.mp4, 'mp4')">
          下载原视频 MP4
        </button>
        <details>
          <summary>任务详情</summary>
          <small
            >{{ task.params.prompt }}<br />请求号 {{ task.id }}<br />{{
              task.remote
            }}<br />{{
              task.price.actual != null
                ? "本次实际消耗 " + task.price.actual + " 积分"
                : "估算 " + task.price.credits + " 积分，实际结算未提供"
            }}</small
          >
        </details>
      </div>
      <div class="effects">
        <b><Sparkles /> 免费特效</b>
        <small>给整张图加动效，人物动作请用上方 AI 生成。</small>
        <div class="row examples">
          <button
            v-for="t in presets"
            :class="{ selected: t === localEffect }"
            :disabled="locked"
            @click="
              prompt = t;
              issue = '';
            "
          >
            {{ t }}
          </button>
        </div>
      </div>
      <button class="manual" @click="emit('manual')">
        <Film />多张图拼接 / 逐帧编辑<ArrowRight class="push" />
      </button>
      <details v-if="recent.length" class="motion-log">
        <summary>最近的 AI 动图任务（{{ recent.length }}）</summary>
        <button
          class="tag"
          v-for="j in recent.slice(0, 10)"
          :disabled="!!working"
          @click="restore(j)"
        >
          {{ j.state }} · {{ j.params.prompt.slice(0, 20) }} · {{ stamp(j.ts) }}
        </button>
      </details>
    </section>
    <div class="veil" v-if="quote" @keydown.esc="!working && (quote = null)">
      <section
        class="pop motion-confirm"
        role="dialog"
        aria-modal="true"
        aria-label="确认生成 GIF"
      >
        <button
          :disabled="!!working"
          class="cross"
          @click="quote = null"
          aria-label="取消"
        >
          <X />
        </button>
        <h2>确认生成 GIF</h2>
        <img :src="url(quote.params.image)" alt="准备发送的首帧" />
        <p>{{ quote.params.prompt }}</p>
        <small
          >将向 Viggle H3 发送上图和动作描述，生成 {{ quote.price.seconds }} 秒
          {{ quote.price.resolution }} 视频（{{
            quote.params.aspect_ratio
          }}）。服务器自动转为循环 GIF。</small
        >
        <b
          >预计 {{ quote.price.credits }} 积分 · US$
          {{ Number(quote.price.usd).toFixed(2) }}</b
        >
        <label
          ><input type="checkbox" v-model="rights" />
          我有权使用此图片，并同意将它和描述发送给 Viggle。</label
        >
        <p role="alert" v-if="issue">{{ issue }}</p>
        <button class="primary" :disabled="!!working || !rights" @click="pay">
          <Check />{{ working || "确认付费生成" }}
        </button>
        <button :disabled="!!working" @click="quote = null">取消</button>
      </section>
    </div>
  </div>
</template>
<style scoped>
.motion {
  display: grid;
  grid-template-columns: minmax(0, 1.55fr) minmax(365px, 1fr);
  align-items: start;
  gap: 20px;
  max-width: 1410px;
  margin: 0 auto;
  font-size: 14px;
}
.motion .box,
.motion-confirm,
.motion-task,
.effects {
  display: flex;
  flex-direction: column;
  gap: 15px;
}
.motion .box {
  padding: clamp(16px, 1.6vw, 27px);
}
.motion h2,
.motion-pic b,
.effects b {
  display: flex;
  align-items: center;
  gap: 9px;
}
.motion h2 {
  font-size: 20px;
}
.motion h2 i {
  background: var(--sun);
  font: 800 16px/1 sans-serif;
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  border: 1.5px solid var(--ink);
  border-radius: 11px;
  transform: rotate(-6deg);
  box-shadow: 1px 2px var(--ink);
}
.motion-screen {
  background-color: #f8f6ed;
  background-image: radial-gradient(#dcd4c6 0.88px, transparent 1px);
  background-size: 16px 16px;
  border-radius: 16px;
  height: clamp(285px, 48vh, 525px);
  overflow: hidden;
  display: grid;
  place-items: center;
  position: relative;
}
.motion-screen > img {
  width: 100%;
  height: 100%;
  position: absolute;
}
.motion-screen > span,
.compare {
  position: absolute;
  right: 12px;
  bottom: 12px;
}
.motion-screen > span {
  left: 12px;
  top: 12px;
  right: auto;
  bottom: auto;
  color: white;
  background: #29251fce;
  font-size: 12px;
  padding: 4px 10px;
  border-radius: 8px;
}
.choose {
  flex-direction: column;
  width: 100%;
  height: 100%;
  font-size: 17px;
}
.choose svg {
  width: 62px;
  height: 62px;
  padding: 14px;
  background: var(--sun);
  border: 2px solid var(--ink);
  border-radius: 18px;
  box-shadow: var(--shadow);
  transform: rotate(-5deg);
  margin-bottom: 10px;
}
.motion-strip {
  display: grid;
  grid-template-columns: repeat(6, 1fr);
  gap: 8px;
}
.motion-strip button {
  aspect-ratio: 1.2;
  border: 1.5px solid var(--line);
  border-radius: 11px;
  overflow: hidden;
  position: relative;
}
.motion-strip img {
  width: 100%;
  height: 100%;
  position: absolute;
}
.motion-strip button:hover,
.motion-strip .selected {
  border-color: var(--ink);
  box-shadow: 0 0 0 2px var(--sun);
}
.pic-name {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.motion-settings textarea {
  display: block;
  font-size: 16px;
  line-height: 1.7;
  margin: 4px 0 12px;
  padding: 14px;
}
.examples {
  gap: 7px;
}
.examples button,
.times button {
  font-size: 13px;
  padding: 7px 11px;
  background: var(--soft);
  border: 1px solid transparent;
  border-radius: 10px;
}
.times button {
  background: white;
  border: 1px solid var(--line);
  flex: 1;
  white-space: nowrap;
}
.examples button:hover,
.times button:hover,
.motion .selected {
  background: var(--sun);
  border-color: var(--ink);
}
.motion small {
  display: block;
  line-height: 1.65;
}
.motion .generate {
  min-height: 50px;
  font-size: 16px;
  width: 100%;
}
.effects,
.manual {
  border-top: 1px solid var(--line);
  padding-top: 17px;
  gap: 10px;
}
.motion-task {
  background: var(--cream);
  padding: 13px;
  border-radius: 13px;
  gap: 8px;
}
.motion-log button {
  margin-top: 8px;
}
.motion-confirm {
  max-width: 450px;
}
.motion-confirm img {
  max-height: 190px;
}
.motion-confirm b {
  font-size: 17px;
}
.motion-confirm label {
  cursor: pointer;
}
.motion [role="alert"] {
  color: #893414;
  background: #fff0dd;
  padding: 10px 14px;
  border-radius: 12px;
}
@media (max-width: 1050px) {
  .motion {
    gap: 13px;
  }
  .motion-strip {
    grid-template-columns: repeat(4, 1fr);
  }
  .motion-strip button:nth-child(n + 9) {
    display: none;
  }
}
@media (max-width: 850px) {
  .motion {
    grid-template-columns: 100%;
  }
  .motion-screen {
    height: clamp(150px, 29vh, 320px);
  }
  .motion .box {
    padding: 14px;
    gap: 12px;
  }
  .motion h2 {
    font-size: 17px;
  }
  .motion-strip {
    grid-template-columns: repeat(6, 1fr);
    gap: 5px;
  }
  .motion-strip button:nth-child(n + 7) {
    display: none;
  }
  .motion-strip button {
    aspect-ratio: 1;
  }
  .motion-settings textarea {
    font-size: 15px;
    height: 94px;
  }
  .motion .btn,
  .downloads .primary {
    font-size: 13px;
    padding: 7px 9px;
  }
  .examples button,
  .times button {
    font-size: 12px;
    padding: 6px 8px;
  }
  .times {
    gap: 5px;
  }
  .pic-name {
    display: none !important;
  }
}
</style>
