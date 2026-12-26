import { confirmation, polishQuote } from "./state";
import { ref, computed, onUnmounted, watch } from "vue";
import { api, state as s, upload, need, notify, nonce, size, reload } from "./state";
import { loadImg, frame, freshDoc, generationFile, referenceFiles } from "./canvas";

export class MotionController {
  readonly source = ref("");
  readonly title = ref("");
  readonly prompt = ref("");
  readonly seconds = ref(5);
  readonly choices = ref<any[]>([]);
  readonly task = ref<any>();
  readonly quote = ref<any>();
  readonly rights = ref(false);
  readonly working = ref("");
  readonly issue = ref("");
  readonly showOriginal = ref(false);
  readonly references = ref<string[]>([]);
  readonly addingRefs = ref(false);
  readonly polishScope = ref("visual");
  readonly usePolish = ref(false);
  readonly scope = computed(() => s.configured?.AGDR ? this.polishScope.value : "off");
  readonly input = ref<HTMLInputElement>();
  readonly textBox = ref<HTMLTextAreaElement>();
  readonly preview = ref<HTMLDivElement>();
  readonly clock = ref(Date.now() / 1000);
  readonly examples = [
    "慢慢握紧拳头，抬头看向前方",
    "朝镜头眨眨眼，笑着挥手",
    "左右摇头，再回到起始姿势",
  ];
  readonly recent = computed(() =>
    s.jobs.filter((x: any) => x.params.mode === "h3"),
  );
  readonly result = computed(() => this.task.value?.result);
  readonly output = computed(() =>
    this.result.value && !this.showOriginal.value ? this.result.value : this.source.value,
  );
  readonly pending = computed(
    () =>
      this.task.value &&
      !["完成", "失败", "待恢复", "提交状态未知", "转码待重试"].includes(
        this.task.value.state,
      ),
  );
  readonly locked = computed(() => !!this.working.value || this.pending.value || this.addingRefs.value);
  private seq = 0;
  private readonly timer = setInterval(() => {
    if (this.props.visible) this.clock.value = Date.now() / 1000;
  }, 1000);

  constructor(private readonly props: { readonly visible: boolean }) {
    onUnmounted(() => clearInterval(this.timer));
    watch(
      () => s.jobs,
      (jobs) => {
        if (this.task.value) this.task.value = jobs.find((j: any) => j.id === this.task.value.id);
      },
    );
    watch(
      () => this.props.visible,
      async (v) => {
        if (!v) {
          this.quote.value = null;
          return;
        }
        if (!this.source.value && !this.working.value) {
          const last = this.recent.value.find(
            (j: any) => !["完成", "失败"].includes(j.state),
          );
          if (last) this.restore(last);
        }
        if (!this.choices.value.length) await this.shuffle();
      },
    );
  }

  readonly shuffle = async () => {
    const seed = crypto.getRandomValues(new Uint32Array(1))[0] || 1;
    this.choices.value = (
      await api("browse?fmt=" + encodeURIComponent("静态图") + "&shuffle=" + seed)
    ).list
      .filter((x: any) => !x.ms)
      .slice(0, 12);
  };

  readonly reset = () => {
    this.seq++;
    this.references.value = [];
    this.addingRefs.value = false;
    this.working.value =
      this.source.value =
      this.title.value =
      this.prompt.value =
      this.issue.value =
        "";
    this.task.value = this.quote.value = null;
    this.seconds.value = 5;
    this.showOriginal.value = false;
  };

  readonly pick = (id: string, label: string) => {
    if (this.locked.value) return;
    if (this.source.value !== id) this.references.value = [];
    this.source.value = id;
    this.title.value = label;
    this.task.value = this.quote.value = null;
    this.issue.value = "";
    this.showOriginal.value = false;
  };

  private readonly run = async (label: string, fn: (id: number) => Promise<void>) => {
    if (this.working.value) return;
    const id = ++this.seq;
    this.issue.value = "";
    this.working.value = label;
    try {
      await fn(id);
    } catch (e: any) {
      if (this.seq === id) this.issue.value = e.message || "操作未完成，请重试";
    } finally {
      if (this.seq === id) this.working.value = "";
    }
  };

  readonly chooseFile = async (e: Event) => {
    const target = e.target as HTMLInputElement,
      file = target.files?.[0];
    target.value = "";
    if (!file || this.locked.value) return;
    await this.run("读取图片…", async (id) => {
      if (file.size > s.motion.maxBytes)
        throw Error("请选择 20 MiB 以内的静态图片");
      const info = await upload(file);
      if (info.frames !== 1 || !["webp", "png", "jpeg"].includes(info.format))
        throw Error("请选择 JPG、PNG 或 WebP 静态图。");
      if (this.seq === id) {
        this.working.value = "";
        this.pick(info.id, file.name);
      }
    });
  };

  readonly gallery = async (x: any) => {
    if (this.locked.value) return;
    const id = ++this.seq;
    await loadImg(x.id);
    if (id === this.seq) this.pick(x.id, x.title);
  };

  readonly restore = (x: any) => {
    this.reset();
    this.task.value = x;
    this.source.value = x.params.image;
    this.references.value = [...(x.reference_sources || x.params.reference_images || [])];
    this.prompt.value = x.params.prompt;
    this.seconds.value = x.params.seconds;
    this.title.value = "历史首帧";
  };

  private readonly focusResult = () => {
    if (window.innerWidth < 850)
      this.preview.value?.scrollIntoView({ block: "center", behavior: "smooth" });
  };

  readonly generate = async () => {
    if (this.locked.value || this.quote.value) return;
    if (!this.source.value) {
      this.input.value?.click();
      return;
    }
    if (!this.prompt.value.trim()) {
      this.textBox.value?.focus();
      this.issue.value = "写一句动作描述，或点下方示例。";
      return;
    }
    if (!s.user) return need(() => notify("登录成功，请核对润色选项后继续"));
    const selectedScope = this.scope.value;
    await this.run("正在检查图片…", async (id) => {
      if (!s.configured?.JEEKMIND)
        throw Error("暂时无法生成动图，请稍后重试。");
      if (!s.user.daily) {
        await reload();
        if (!s.user?.daily)
          throw Error(
            "当前账号未开通 AI 动作，请联系机主授权。",
          );
      }
      const image = await generationFile(this.source.value);
      if (this.seq !== id || !this.props.visible) return;
      const reference_images = await referenceFiles(this.references.value, image);
      if (this.seq !== id || !this.props.visible) return;
      const q = await api("motion", {
        image,
        reference_images,
        prompt: this.prompt.value.trim(),
        seconds: this.seconds.value,
        nonce: nonce(),
      });
      if (this.seq !== id || !this.props.visible) return;
      if (selectedScope !== "off") this.working.value = "正在润色提示词…";
      this.usePolish.value = await polishQuote(q, selectedScope);
      if (this.seq !== id || !this.props.visible) return;
      this.rights.value = false;
      this.quote.value = q;
    });
  };

  readonly pay = async () => {
    const q = this.quote.value;
    if (!q || !this.rights.value || this.working.value) return;
    await this.run("登记任务…", async (id) => {
      const j = await api("confirm/" + q.id, confirmation(q, this.usePolish.value));
      if (this.seq !== id) return;
      this.quote.value = null;
      this.source.value = j.params.image;
      this.task.value = j;
      this.showOriginal.value = false;
      s.jobs = [j, ...s.jobs.filter((x: any) => x.id !== j.id)];
      this.focusResult();
    });
  };

  readonly resume = async () => {
    await this.run("恢复任务…", async (id) => {
      const j = await api("resume/" + this.task.value.id, {});
      if (this.seq === id) {
        this.task.value = j;
        s.jobs = [j, ...s.jobs.filter((x: any) => x.id !== j.id)];
      }
    });
  };

  readonly save = async () => {
    if (!s.user) return need(this.save);
    await this.run("保存中…", async (id) => {
      const x = await api("info/" + this.result.value);
      const doc = {
        ...freshDoc(),
        w: x.width,
        h: x.height,
        title: (this.task.value?.params.prompt || "我的动图").slice(0, 46),
        frames: [frame(x.id, x.width, x.height, x.ms)],
        log: ["图片动起来", "循环 GIF"],
      };
      await api("save", { doc, title: doc.title, out: x.id });
      await reload();
      if (this.seq === id) notify("动图已保存到我的作品");
    });
  };

  readonly applyDraft = (text: string) => {
    if (this.locked.value || this.quote.value) return notify("当前任务处理中，请稍后填入");
    if (this.prompt.value.trim() && this.prompt.value !== text && !confirm("替换已有的动作描述？")) return;
    this.prompt.value = text;
    this.issue.value = "";
    this.textBox.value?.focus();
  };
}
