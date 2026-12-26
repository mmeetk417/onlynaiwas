import { confirmation, polishQuote } from "./state";
import { generationFile, referenceFiles } from "./canvas";
import { ref, reactive, computed, onMounted, onUnmounted, watch, nextTick } from "vue";
import { state as s, api, need, notify, upload, nonce, size } from "./state";

export class VideoController {
  readonly base = ref<any>();
  readonly character = ref<any>();
  readonly a = ref<HTMLVideoElement>();
  readonly b = ref<HTMLVideoElement>();
  readonly active = ref<any>();
  readonly quote = ref<any>();
  readonly busy = ref("");
  readonly clock = ref(Date.now() / 1000);
  readonly find = ref("");
  readonly result = ref(false);
  readonly zoom = ref(1);
  readonly speed = ref(1);
  readonly tick = ref(0);
  readonly playing = ref(false);
  private readonly focus = ref("50% 50%");
  readonly flow = ref(s.tool === "动作跟拍" ? "transfer" : "replace");
  readonly consent = ref(false);
  private readonly notes: Record<string, string> = { replace: "", transfer: "" };
  readonly references = ref<string[]>([]);
  readonly addingRefs = ref(false);
  readonly polishScope = ref("timeline");
  readonly usePolish = ref(false);
  readonly scope = computed(() => s.configured?.AGDR ? this.polishScope.value : "off");
  readonly transfer = computed(() => this.flow.value === "transfer");
  readonly label = computed(() => (this.transfer.value ? "动作跟拍" : "视频换人"));
  readonly p = reactive({
    mode: this.flow.value,
    start: 0,
    end: 0,
    edge: 360,
    fps: 12,
    loop: true,
    target: 5,
    prompt: "",
    crop: [0, 0, 1, 1],
  });
  readonly paid = computed(() => !["gif", "mp4"].includes(this.p.mode));
  readonly output = computed(() =>
    this.active.value?.resultInfo?.fps ? this.active.value : null,
  );
  readonly videoJobs = computed(() =>
    s.jobs.filter(
      (j) =>
        j.params.mode !== "h3" &&
        (!["replace", "transfer"].includes(j.params.mode) ||
          j.params.mode === this.flow.value),
    ),
  );
  readonly versions = computed(() =>
    this.videoJobs.value.filter((j) => j.params.video === this.base.value?.id),
  );
  readonly info = computed(() =>
    this.result.value && this.output.value ? this.output.value.resultInfo : this.base.value,
  );
  private readonly selected = computed(() =>
    this.result.value && this.output.value ? this.output.value.result : this.base.value?.id,
  );
  private readonly origin = () => this.output.value?.params.start || 0;
  readonly stampInfo = (x: any) =>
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
  readonly poster = ref("");
  private timer: any;
  readonly master = computed(() => this.result.value && this.output.value ? this.b.value : this.a.value);
  readonly duration = computed(() => (this.info.value?.ms || 0) / 1000);
  readonly fullPlayer = ref<HTMLDialogElement>();
  readonly fullVideo = ref<HTMLVideoElement>();
  private session = 0;
  readonly movieStyle = computed(() => ({
    transform: "scale(" + this.zoom.value + ")",
    transformOrigin: this.focus.value,
  }));

  constructor() {
    watch(
      () => s.tool,
      (tool) => {
        this.quote.value = null;
        if (tool !== "视频换角色" && tool !== "动作跟拍") return;
        const next = tool === "动作跟拍" ? "transfer" : "replace";
        if (this.flow.value === next) return;
        this.notes[this.flow.value] = this.p.prompt;
        this.flow.value = next;
        this.p.prompt = this.notes[next];
        this.p.mode = next;
        if (this.result.value) {
          this.p.start = 0;
          this.p.end = Math.min(15, (this.base.value?.ms || 0) / 1000);
          this.p.crop = [0, 0, 1, 1];
        }
        this.result.value = false;
        this.active.value = null;
        this.seek(this.p.start);
      },
    );
    onMounted(() => (this.timer = setInterval(() => this.poll(), 4500)));
    onUnmounted(() => clearInterval(this.timer));
    watch([() => s.tab, () => s.tool], () => {
      this.stop();
      this.fullPlayer.value?.close();
    });
    watch(() => this.output.value?.result, () => {
      this.fullPlayer.value?.close();
      if (this.output.value) this.seek(this.p.start);
    });
  }

  readonly clear = () => {
    this.p.mode = this.flow.value;
    this.notes.replace = this.notes.transfer = this.p.prompt = "";
    this.consent.value = false;
    this.stop();
    this.fullPlayer.value?.close();
    this.tick.value = 0;
    this.base.value = null;
    this.character.value = null;
    this.references.value = [];
    this.addingRefs.value = false;
    this.active.value = null;
    this.result.value = false;
    this.quote.value = null;
    this.poster.value = "";
  };

  readonly startWithPhoto = (x: any) => {
    this.clear();
    this.character.value = { id: x.id };
  };

  readonly previewResult = () => {
    if (!this.output.value || !this.fullVideo.value) return;
    this.stop();
    this.fullPlayer.value?.showModal();
    const video = this.fullVideo.value;
    video.currentTime = 0;
    video.play().catch(() => {
      if (this.fullPlayer.value?.open) notify("请使用视频下方的播放控件重试");
    });
  };

  readonly stop = () => {
    this.session++;
    this.playing.value = false;
    this.a.value?.pause();
    this.b.value?.pause();
  };

  readonly position = (v: HTMLVideoElement, t: number) => {
    if (!v.readyState) return;
    const safe = Math.min(Math.max(0, t), v.duration);
    if (Number.isFinite(safe) && Math.abs(v.currentTime - safe) > 0.001) v.currentTime = safe;
  };

  private readonly offset = (v: HTMLVideoElement) => {
    if (v === this.a.value) return this.result.value ? this.origin() : 0;
    return this.result.value ? 0 : -this.origin();
  };

  readonly seek = (t: number) => {
    this.stop();
    if (!Number.isFinite(t)) return;
    this.tick.value = Math.max(0, Math.min(t, this.duration.value || t));
    for (const v of [this.a.value, this.b.value]) {
      if (v) this.position(v, this.tick.value + this.offset(v));
    }
  };

  readonly setBound = (key: string, event: Event) => {
    const value = (event.target as HTMLInputElement).valueAsNumber;
    if (!Number.isFinite(value)) return;
    const t = Math.max(0, Math.min(this.duration.value, value));
    if (key === "start") this.p.start = Math.min(t, Math.max(0, this.p.end - 0.01));
    else this.p.end = Math.min(this.duration.value, Math.max(t, this.p.start + 0.01));
    const adjusted = key === "start" ? this.p.start : this.p.end;
    (event.target as HTMLInputElement).value = String(adjusted);
    this.seek(adjusted);
  };

  private readonly startVideo = (el: HTMLVideoElement) => {
    const current = this.session;
    el.playbackRate = this.speed.value;
    el.play().catch(() => {
      if (this.session !== current || !this.playing.value) return;
      if (el === this.master.value) {
        this.stop();
        notify("视频暂时无法播放，请检查加载状态后重试");
      }
    });
  };

  readonly play = () => {
    if (this.playing.value) return this.stop();
    const v = this.master.value;
    if (!v || !this.duration.value) return notify("视频正在加载，请稍后再试");
    if (this.tick.value >= this.p.end - 0.005 || this.tick.value < this.p.start || v.ended) this.seek(this.p.start);
    this.session++;
    this.playing.value = true;
    this.startVideo(v);
    this.syncOther();
  };

  private readonly syncOther = () => {
    const other = this.result.value ? this.a.value : this.b.value;
    if (!other || !other.readyState || other.error) return;
    const t = this.tick.value + this.offset(other);
    const limit = other === this.a.value && this.output.value
      ? Math.min(other.duration, this.output.value.params.end) : other.duration;
    if (t < 0 || t >= limit) {
      other.pause();
      this.position(other, Math.min(limit, Math.max(t, 0)));
      return;
    }
    if (!other.seeking && Math.abs(other.currentTime - t) > 0.15) this.position(other, t);
    if (other.paused) this.startVideo(other);
  };

  readonly sync = (event: Event) => {
    const v = this.master.value;
    if (!v || event.target !== v || !this.playing.value) return;
    this.tick.value = v.currentTime;
    if (v.ended || this.tick.value >= this.p.end) {
      this.seek(this.p.end);
      return;
    }
    this.syncOther();
  };

  readonly ready = (event: Event) => {
    const v = event.target as HTMLVideoElement;
    if (v !== this.a.value && v !== this.b.value) return;
    if (v === this.a.value) this.capturePoster(v);
    this.position(v, this.tick.value + this.offset(v));
    if (this.playing.value && v !== this.master.value) this.syncOther();
  };

  readonly focusPoint = (event: MouseEvent) => {
    const box = (event.currentTarget as HTMLElement).getBoundingClientRect();
    this.focus.value = ((event.clientX - box.left) / box.width) * 100 + "% " +
      ((event.clientY - box.top) / box.height) * 100 + "%";
  };

  readonly pick = async (e: any, isVideo: boolean) => {
    if (this.addingRefs.value || this.busy.value) return;
    const f = e.target.files[0];
    if (!f) return;
    e.target.value = "";
    this.busy.value = "上传并读取媒体信息…";
    try {
      const x = await upload(f, isVideo);
      if (isVideo) {
        const saved = this.character.value;
        const savedRefs = this.references.value;
        const previous = this.p.prompt;
        const selection = this.p.mode;
        this.clear();
        this.p.mode = selection;
        this.p.prompt = previous;
        this.character.value = saved;
        this.references.value = savedRefs;
        this.base.value = x;
        this.p.start = 0;
        this.p.end = this.paid.value ? Math.min(15, x.ms / 1000) : x.ms / 1000;
        this.tick.value = 0;
        this.p.crop = [0, 0, 1, 1];
      } else {
        if (this.character.value?.id !== x.id) this.references.value = [];
        this.character.value = x;
      }
    } finally {
      this.busy.value = "";
    }
  };

  readonly submit = async () => {
    if (this.busy.value || this.addingRefs.value) return;
    if (this.paid.value && !s.user) return need(() => notify("登录成功，请核对润色选项后继续"));
    const selectedScope = this.scope.value;
    if (this.paid.value && !s.configured?.JEEKMIND) throw Error("视频生成功能暂不可用");
    if (this.paid.value && (this.p.end - this.p.start < 4 || this.p.end - this.p.start > 15))
      throw Error("请选择 4 到 15 秒的视频片段");
    if (this.paid.value && !this.character.value) throw Error("请先选择角色图片");
    this.busy.value = this.paid.value ? "正在裁剪视频片段…" : "正在加入编码队列…";
    try {
      const d = {
        mode: this.p.mode,
        start: this.p.start,
        end: this.p.end,
        crop: this.p.crop,
        edge: this.p.edge,
        fps: this.p.fps,
        target: this.p.target,
        loop: this.p.loop,
        nonce: nonce(),
        video: this.selected.value,
        character: this.paid.value ? this.character.value.id : "",
        reference_images: [] as string[],
        prompt: this.paid.value ? this.p.prompt.trim() : "",
      };
      if (d.character) {
        const extra = [...this.references.value];
        d.character = await generationFile(d.character);
        d.reference_images = await referenceFiles(extra, d.character);
        if (d.mode !== this.flow.value || s.tab !== "studio") return;
      }
      const r = await api("jobs", d);
      if (r.state === "待确认") {
        if (d.mode !== this.flow.value || !["动作跟拍", "视频换角色"].includes(s.tool))
          return;
        if (selectedScope !== "off") this.busy.value = selectedScope === "timeline"
          ? "正在辨认原片中的人物和表情…" : "正在润色提示词…";
        this.usePolish.value = await polishQuote(r, selectedScope);
        if (d.mode !== this.flow.value || !["动作跟拍", "视频换角色"].includes(s.tool))
          return;
        this.consent.value = false;
        this.quote.value = r;
      } else {
        if (this.result.value) {
          this.base.value = { ...this.info.value, id: d.video };
          this.result.value = false;
        }
        this.active.value = r;
        await this.poll(true);
      }
    } finally {
      this.busy.value = "";
    }
  };

  readonly pay = async () => {
    if (!this.quote.value || this.busy.value || !this.consent.value) return;
    this.busy.value = "正在登记…";
    try {
      const q = this.quote.value;
      this.active.value = await api("confirm/" + q.id, confirmation(q, this.usePolish.value));
      this.quote.value = null;
      await this.poll(true);
    } finally {
      this.busy.value = "";
    }
  };

  readonly poll = async (force = false) => {
    this.clock.value = Date.now() / 1000;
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
      if (this.active.value)
        this.active.value =
          s.jobs.find((j) => j.id === this.active.value.id) || this.active.value;
    } catch {}
  };

  readonly restore = async (x: any) => {
    const previous = this.base.value;
    const previousPoster = this.poster.value;
    this.clear();
    this.active.value = x;
    if (previous?.id === x.params.video) {
      this.base.value = previous;
      this.poster.value = previousPoster;
    } else {
      this.base.value = { id: x.params.video };
    }
    Object.assign(this.p, { ...x.params, crop: [...x.params.crop] });
    if (!["mp4", "gif"].includes(this.p.mode)) this.p.mode = this.flow.value;
    if (x.params.character) this.character.value = { id: x.params.character };
    this.references.value = [...(x.reference_sources || x.params.reference_images || [])];
    await nextTick();
    if (this.active.value?.id !== x.id) return;
    for (const v of [this.a.value, this.b.value]) if (v?.error) v.load();
    this.seek(this.p.start);
    // History needs a timeline even if the browser defers loading the video.
    const source = this.base.value;
    if (source?.id && !source.ms) {
      const details = await api("info/" + source.id);
      if (this.base.value === source) this.base.value = { ...details, id: source.id };
    }
  };

  private readonly capturePoster = (v: HTMLVideoElement) => {
    const c = document.createElement("canvas");
    c.width = 180;
    c.height = Math.round((v.videoHeight / v.videoWidth) * 180);
    const capture = () => {
      if (v !== this.a.value || v.readyState < 2 || !v.videoWidth) return;
      c.getContext("2d")?.drawImage(v, 0, 0, c.width, c.height);
      this.poster.value = c.toDataURL();
    };
    capture();
    if (v.requestVideoFrameCallback) v.requestVideoFrameCallback(capture);
  };

  readonly selectResult = () => {
    if (this.result.value && !this.base.value?.ms) return notify("原片还在加载，请稍后再试");
    this.stop();
    this.result.value = !this.result.value;
    this.p.mode = "gif";
    this.p.start = 0;
    this.p.end = this.info.value.ms / 1000;
    this.p.crop = [0, 0, 1, 1];
    this.seek(0);
  };

  readonly failed = (event: Event) => {
    if (event.target === this.master.value) this.stop();
    notify("视频加载失败，请检查连接后从历史版本重新打开");
  };

  readonly recover = async () => {
    await api("resume/" + this.active.value.id, {});
    await this.poll(true);
  };

  readonly locate = () => {
    const j = this.videoJobs.value.find(
      (j) => j.id === this.find.value.trim() || j.remote === this.find.value.trim(),
    );
    if (j) this.restore(j);
    else notify("本账户没有这个任务");
  };

  readonly selectMode = (mode?: "gif" | "mp4") => {
    if (this.busy.value || this.addingRefs.value || this.quote.value) return notify("请等当前操作完成");
    if (!mode && this.result.value) return notify("请先切回原片");
    this.p.mode = mode || this.flow.value;
  };
}
