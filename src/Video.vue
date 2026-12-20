<script setup lang="ts">
import {
  ref,
  reactive,
  computed,
  onMounted,
  onUnmounted,
  watch,
  nextTick,
} from "vue";
import {
  Pause,
  Play,
  StepForward,
  StepBack,
  Upload,
  Download,
  RefreshCw,
  X,
  Scissors,
} from "lucide-vue-next";
import {
  state as s,
  api,
  need,
  notify,
  upload,
  download,
  nonce,
  size,
  url,
  stamp,
} from "./state";
const emit = defineEmits(["gif", "overlay"]);
const base = ref<any>(),
  character = ref<any>(),
  a = ref<HTMLVideoElement>(),
  b = ref<HTMLVideoElement>(),
  active = ref<any>(),
  quote = ref<any>(),
  busy = ref(""),
  clock = ref(Date.now() / 1000),
  find = ref(""),
  result = ref(false),
  overlay = ref(""),
  zoom = ref(1),
  speed = ref(1),
  tick = ref(0),
  playing = ref(false),
  focus = ref("50% 50%");
const p = reactive({
  mode: "lite",
  start: 0,
  end: 0,
  edge: 360,
  fps: 12,
  loop: true,
  target: 5,
  prompt: "",
  crop: [0, 0, 1, 1],
});
const paid = computed(() => !["gif", "mp4"].includes(p.mode));
const output = computed(() =>
  active.value?.resultInfo?.fps ? active.value : null,
);
const videoJobs = computed(() => s.jobs.filter((j) => j.params.mode !== "h3"));
const versions = computed(() =>
  videoJobs.value.filter((j) => j.params.video === base.value?.id),
);
const info = computed(() =>
  result.value && output.value ? output.value.resultInfo : base.value,
);
const selected = computed(() =>
  result.value && output.value ? output.value.result : base.value?.id,
);
const origin = () => output.value?.params.start || 0;
const stampInfo = (x: any) =>
  x
    ? [
        x.width + " × " + x.height,
        x.orientation,
        x.fps ? x.fps + " fps" : "",
        x.ms / 1000 + " 秒",
        size(x.bytes),
      ]
        .filter(Boolean)
        .join(" · ")
    : "";
const poster = ref("");
let timer: any;
function clear() {
  stop();
  a.value = undefined;
  b.value = undefined;
  base.value = null;
  character.value = null;
  active.value = null;
  result.value = false;
  quote.value = null;
  overlay.value = "";
  poster.value = "";
}
function stop() {
  a.value?.pause();
  b.value?.pause();
  playing.value = false;
}
function seek(t: number) {
  stop();
  tick.value = t;
  if (a.value) a.value.currentTime = t + (result.value ? origin() : 0);
  if (b.value)
    b.value.currentTime = Math.max(0, t - (result.value ? 0 : origin()));
}
function play() {
  if (playing.value) return stop();
  if (!a.value) return;
  if (tick.value >= p.end || tick.value < p.start) seek(p.start);
  for (const el of [a.value, b.value])
    if (el) {
      el.playbackRate = speed.value;
      el.play().catch(() => notify("请等待视频加载后播放"));
    }
  playing.value = true;
}
function sync() {
  if (!a.value || !playing.value) return;
  tick.value = a.value.currentTime - (result.value ? origin() : 0);
  if (
    b.value &&
    Math.abs(a.value.currentTime - origin() - b.value.currentTime) > 0.09
  )
    b.value.currentTime = Math.max(0, a.value.currentTime - origin());
  if (tick.value >= p.end) stop();
}
async function pick(e: any, isVideo: boolean) {
  const f = e.target.files[0];
  if (!f) return;
  e.target.value = "";
  busy.value = "上传并读取媒体信息…";
  try {
    const x = await upload(f, isVideo);
    if (isVideo) {
      const saved = character.value;
      clear();
      character.value = saved;
      base.value = x;
      p.start = 0;
      p.end = x.ms / 1000;
      tick.value = 0;
      p.crop = [0, 0, 1, 1];
    } else character.value = x;
  } finally {
    busy.value = "";
  }
}
async function submit() {
  if (busy.value) return;
  if (paid.value && !s.user) return need(submit);
  if (paid.value && !character.value) throw Error("请先选择角色图片");
  busy.value = paid.value ? "正在本地裁剪并核算费用…" : "正在加入编码队列…";
  try {
    const d = {
      mode: p.mode,
      start: p.start,
      end: p.end,
      crop: p.crop,
      edge: p.edge,
      fps: p.fps,
      target: p.target,
      loop: p.loop,
      nonce: nonce(),
      video: selected.value,
      character: paid.value ? character.value.id : "",
      overlay: paid.value ? "" : overlay.value,
      prompt: p.mode === "agent" ? p.prompt : "",
    };
    const r = await api("jobs", d);
    if (paid.value) quote.value = r;
    else {
      if (result.value) {
        base.value = { ...info.value, id: d.video };
        result.value = false;
      }
      active.value = r;
      await poll(true);
    }
  } finally {
    busy.value = "";
  }
}
async function pay() {
  if (!quote.value || busy.value) return;
  busy.value = "正在登记…";
  try {
    const q = quote.value;
    active.value = await api("confirm/" + q.id, {
      credits: q.price.credits,
      confirm: true,
    });
    quote.value = null;
    await poll(true);
  } finally {
    busy.value = "";
  }
}
async function poll(force = false) {
  clock.value = Date.now() / 1000;
  if (
    !force &&
    !s.jobs.some(
      (j) =>
        !["完成", "失败", "待恢复", "提交状态未知", "转码待重试"].includes(
          j.state,
        ),
    )
  )
    return;
  try {
    s.jobs = await api("jobs");
    if (active.value)
      active.value =
        s.jobs.find((j) => j.id === active.value.id) || active.value;
  } catch {}
}
async function restore(x: any) {
  clear();
  active.value = x;
  base.value = { id: x.params.video };
  Object.assign(p, { ...x.params, crop: [...x.params.crop] });
  if (x.params.character) character.value = { id: x.params.character };
  await nextTick();
  seek(p.start);
}
async function meta() {
  if (!a.value) return;
  const v = a.value;
  if (!base.value?.ms) base.value = { ...(await api("info/" + base.value.id)) };
  const c = document.createElement("canvas");
  c.width = 180;
  c.height = Math.round((v.videoHeight / v.videoWidth) * 180);
  c.getContext("2d")?.drawImage(v, 0, 0, c.width, c.height);
  poster.value = c.toDataURL();
}
function selectResult() {
  stop();
  result.value = !result.value;
  p.mode = "gif";
  p.start = 0;
  p.end = info.value.ms / 1000;
  p.crop = [0, 0, 1, 1];
  overlay.value = "";
  seek(0);
}
async function annotate() {
  stop();
  const v = result.value ? b.value : a.value;
  const c = document.createElement("canvas");
  c.width = v!.videoWidth;
  c.height = v!.videoHeight;
  c.getContext("2d")!.drawImage(v!, 0, 0);
  const blob = await new Promise<Blob>((r) => c.toBlob(r, "image/png"));
  const still = await upload(blob);
  emit("overlay", { poster: still, w: c.width, h: c.height });
}
function failed() {
  stop();
  notify("视频加载失败，请检查连接后从历史版本重新打开");
}
function setOverlay(id: string) {
  overlay.value = id;
  p.mode = "mp4";
}
async function recover() {
  await api("resume/" + active.value.id, {});
  await poll(true);
}
function locate() {
  const j = videoJobs.value.find(
    (j) => j.id === find.value.trim() || j.remote === find.value.trim(),
  );
  if (j) restore(j);
  else notify("本账户没有这个任务");
}
onMounted(() => (timer = setInterval(() => poll(), 4500)));
onUnmounted(() => clearInterval(timer));
watch([() => s.tab, () => s.tool], stop);
defineExpose({ clear, restore, setOverlay });
</script>
<template>
  <div class="videoGrid">
    <section class="box videos">
      <div class="row">
        <label class="primary"
          ><Upload />选择视频<input
            type="file"
            hidden
            accept="video/mp4,video/webm,video/quicktime"
            @change="pick($event, true)" /></label
        ><small>MP4 / MOV / WebM · 最大 100 MiB</small>
      </div>
      <div v-if="base" class="row">
        <img class="poster" v-if="poster" :src="poster" /><small>{{
          stampInfo(base)
        }}</small>
      </div>
      <div class="movies" :class="{ split: !!output }" v-if="base">
        <div
          v-for="(file, i) in output ? [base.id, output.result] : [base.id]"
          :key="file"
          @click="
            focus =
              ($event.offsetX / ($event.currentTarget as any).clientWidth) *
                100 +
              '% ' +
              ($event.offsetY / ($event.currentTarget as any).clientHeight) *
                100 +
              '%'
          "
        >
          <video
            v-if="!i"
            :style="{
              transform: 'scale(' + zoom + ')',
              transformOrigin: focus,
            }"
            :src="url(file)"
            playsinline
            muted
            @error="failed"
            @loadeddata="
              a = $event.target as HTMLVideoElement;
              meta();
            "
            @ended="stop"
            @timeupdate="sync"
          ></video>
          <video
            v-else
            :src="url(file)"
            :style="{
              transform: 'scale(' + zoom + ')',
              transformOrigin: focus,
            }"
            playsinline
            muted
            @error="failed"
            @loadeddata="
              b = $event.target as HTMLVideoElement;
              seek(p.start);
            "
          ></video>
          <span>{{ i ? "结果" : "原片" }}</span>
        </div>
      </div>
      <div v-else class="empty">
        <img v-if="s.ready" src="/icon.svg" />先选一段你有权使用的视频
      </div>
      <template v-if="base">
        <div class="row controls">
          <button
            title="上一帧"
            @click="seek(Math.max(0, tick - 1 / (info.fps || 24)))"
          >
            <StepBack /></button
          ><button @click="play"><Pause v-if="playing" /><Play v-else /></button
          ><button
            title="下一帧"
            @click="seek(Math.min(info.ms / 1000, tick + 1 / (info.fps || 24)))"
          >
            <StepForward />
          </button>
          <select v-model.number="speed" @change="stop">
            <option v-for="n in [0.25, 0.5, 1]" :value="n">
              {{ n }}× 速度
            </option></select
          ><select v-model.number="zoom">
            <option v-for="n in [1, 2, 3, 4]" :value="n">
              {{ n }}× 放大
            </option></select
          ><small>点击画面定位</small>
        </div>
        <div class="row">
          {{ tick.toFixed(2) }} s<input
            aria-label="播放位置"
            type="range"
            min="0"
            :max="info.ms / 1000"
            step=".01"
            :value="tick"
            @input="seek(+($event.target as any).value)"
          />
        </div>
        <div class="row" v-for="k in ['start', 'end']">
          {{ k === "start" ? "起点" : "终点"
          }}<input
            type="range"
            :max="info.ms / 1000"
            min="0"
            step=".01"
            v-model.number="p[k]"
            @input="seek(p[k])"
          /><input
            class="short"
            type="number"
            min="0"
            step=".01"
            v-model.number="p[k]"
            @change="seek(p[k])"
          />
        </div>
        <div class="row">
          <small
            >已选 {{ (p.end - p.start).toFixed(2) }} 秒 ·
            {{ result ? "结果" : "原片" }}</small
          ><button class="btn" @click="annotate">叠字 / 贴纸</button
          ><button class="btn" v-if="output" @click="selectResult">
            {{ result ? "切回原片" : "编辑结果" }}</button
          ><button v-if="overlay" @click="overlay = ''">移除叠加层</button>
        </div>
        <details>
          <summary>裁剪画面 · 比例</summary>
          <div class="row" v-for="(label, i) in ['左', '上', '宽', '高']">
            {{ label
            }}<input
              type="range"
              min="0"
              max="1"
              step=".01"
              v-model.number="p.crop[i]"
            />{{ Math.round(p.crop[i] * 100) }}%
          </div>
        </details>
      </template>
      <div class="job" v-if="active">
        <b>{{ active.params.mode.toUpperCase() }} · {{ active.state }}</b
        ><small>请求号 {{ active.id }}<br />{{ active.remote || "" }}</small
        ><small v-if="!['完成', '失败'].includes(active.state)"
          >已等待
          {{ Math.max(0, Math.floor(clock - active.created)) }} 秒</small
        >
        <template v-if="active.price?.provider"
          ><small
            >最近查询 {{ stamp(active.last) }} ·
            {{
              active.price.actual != null
                ? "本次实际消耗 " + active.price.actual + " 积分"
                : "估算 " + active.price.credits + " 积分，实际结算未提供"
            }}</small
          ><small v-if="active.state === '取回视频'"
            >视频已生成，正在取回原文件。</small
          >
          <small
            v-else-if="
              active.params.mode === 'remix' &&
              ['排队', '生成中'].includes(active.state)
            "
            >{{ active.details?.stage || "服务商未提供" }} ·
            {{
              active.details?.progress != null
                ? active.details.progress + "%"
                : "服务商未提供"
            }}</small
          ><small v-else-if="active.state === '排队' && !active.readyAt"
            >排位 {{ active.details?.queue_position ?? "服务商未提供" }} ·
            预计等待（秒）
            {{
              active.details?.estimated_wait_seconds ?? "服务商未提供"
            }}</small
          ></template
        >
        <p v-if="active.error">{{ active.error }}</p>
        <button v-if="active.state === '待恢复'" @click="recover" class="btn">
          继续查询
        </button>
        <template v-if="active.result"
          ><img
            class="full"
            v-if="active.resultInfo.format === 'gif'"
            :src="url(active.result)"
          /><small>{{ stampInfo(active.resultInfo) }}</small>
          <p
            v-if="
              active.params.mode === 'gif' &&
              active.params.target &&
              active.resultInfo.bytes > active.params.target * 1048576
            "
          >
            超出目标，请降低长边或帧率，再尝试缩短片段。
          </p>
          <div class="row">
            <button
              class="primary"
              @click="download(active.result, active.resultInfo.format)"
            >
              <Download />下载
              {{ active.resultInfo.format.toUpperCase() }}</button
            ><button
              class="btn"
              v-if="active.resultInfo.format === 'gif'"
              @click="emit('gif', { ...active.resultInfo, id: active.result })"
            >
              回工坊配字
            </button>
          </div>
        </template>
      </div>
    </section>
    <aside class="box props">
      <h3>替换视频中的人物</h3>
      <select v-model="p.mode" :disabled="result">
        <option v-for="(x, k) in s.modes" :value="k">{{ x[3] }}</option>
        <option value="gif">仅截取动图 · 免费</option>
        <option value="mp4">裁剪 MP4 · 免费</option>
      </select>
      <template v-if="paid"
        ><small
          >Viggle · {{ s.modes?.[p.mode]?.[0] }}–{{ s.modes?.[p.mode]?.[1] }} 秒
          · 每秒 {{ s.modes?.[p.mode]?.[2] }} 积分</small
        >
        <label class="btn"
          ><Upload />上传一个角色<input
            hidden
            type="file"
            accept="image/png,image/jpeg,image/webp"
            @change="pick($event, false)" /></label
        ><img class="poster" v-if="character" :src="url(character.id)" />
        <textarea
          v-if="p.mode === 'agent'"
          v-model="p.prompt"
          placeholder="描述要替换的人，以及要保留的背景、其他人物"
        ></textarea
        ><small v-else>本模式不指定目标人物，请尽量裁成单人镜头。</small>
        <p>
          拍摄建议：避免遮挡、快速转身、多人同框及体型差异过大。只上传有权使用的角色和视频。
        </p>
      </template>
      <template v-else-if="p.mode === 'gif'"
        ><div class="row">
          长边
          <select v-model.number="p.edge">
            <option v-for="n in [240, 360, 480, 640]" :value="n">
              {{ n }}
            </option></select
          ><input
            type="number"
            min="120"
            max="800"
            class="short"
            v-model.number="p.edge"
          />px
        </div>
        <div class="row">
          帧率<select v-model.number="p.fps">
            <option v-for="n in [8, 12, 16, 24]" :value="n">
              {{ n }}
            </option></select
          ><label><input type="checkbox" v-model="p.loop" />循环</label>
        </div>
        <label
          >目标大小
          <input
            type="number"
            class="short"
            min="0"
            max="100"
            v-model.number="p.target"
          />
          MB</label
        ><small>按原比例输出，完成后按实测体积给出建议。</small>
      </template>
      <button class="primary" @click="submit" :disabled="!base || !!busy">
        {{ busy || (paid ? "裁剪并预估费用" : "本地编码") }}
      </button>
      <h3>历史版本</h3>
      <button class="btn" @click="poll(true)"><RefreshCw />刷新任务</button>
      <div class="row">
        <input v-model="find" placeholder="本账户任务号" /><button
          @click="locate"
        >
          找回
        </button>
      </div>
      <button
        v-for="x in (base ? versions : videoJobs).slice(0, 12)"
        @click="restore(x)"
        class="tag"
      >
        {{ x.params.mode }} · {{ x.state }} · {{ stamp(x.ts) }}
      </button>
    </aside>
    <div class="veil" v-if="quote">
      <div class="pop signin">
        <button class="cross" @click="quote = null"><X /></button>
        <h2>确认付费生成</h2>
        <p>Viggle · {{ quote.price.label }}</p>
        <div class="row">
          <img class="poster" :src="url(quote.params.character)" /><video
            style="max-height: 126px"
            controls
            :src="url(quote.params.clip)"
          ></video>
        </div>
        <p>
          将上传角色图 character.{{ quote.params.ext }} 和裁剪后视频
          clip.mp4（{{ quote.price.seconds }} 秒）
        </p>
        <b>预估 {{ quote.price.credits }} 积分 · US$ {{ quote.price.usd }}</b
        ><small>最终结算由服务商决定。确认后会向外部发送这两个文件。</small
        ><button class="primary" @click="pay" :disabled="!!busy">
          已获授权，确认付费
        </button>
      </div>
    </div>
  </div>
</template>
