import { ref, reactive, computed, onMounted, onUnmounted, nextTick, watch } from "vue";
import { Clapperboard, PersonStanding, ArrowRight, WandSparkles } from "lucide-vue-next";
import { state as s, api, desk, need, reload, notify, art } from "./state";
import { type GuideAction, guidePages, profilePages } from "./guide";
import { previewDraft } from "./canvas";

export class AppController {
  readonly photos = ref<any[]>([]);
  readonly intent = ref([]);
  readonly total = ref(0);
  readonly studio = ref<any>();
  readonly modal = ref<any>();
  readonly work = ref<any>();
  readonly workDialog = ref<HTMLDialogElement>();
  readonly draftCanvas = ref<HTMLCanvasElement>();
  readonly previewIssue = ref("");
  readonly choice = ref<any>();
  readonly picker = ref<HTMLDialogElement>();
  readonly playing = ref("");
  readonly busy = ref(false);
  readonly more = ref(false);
  readonly sub = ref("作品");
  private readonly selected = ref();
  readonly err = ref("");
  readonly spin = ref(false);
  readonly server = ref("");
  readonly destinations = [
    { tool: "GIF 制作", label: "图片动起来", hint: "描述一个动作，让这张图动起来", icon: WandSparkles },
    { tool: "视频换角色", label: "视频换人", hint: "用图中的角色替换视频里的人物", icon: Clapperboard },
    { tool: "动作跟拍", label: "动作跟拍", hint: "让图中的角色模仿视频里的动作", icon: PersonStanding },
  ];
  readonly fields = {
    role: "角色",
    topic: "主题",
    fmt: "格式",
    tag: "标签",
  };
  readonly f = reactive({
    q: "",
    role: "",
    topic: "",
    fmt: "",
    tag: "",
    shuffle: 0,
  });
  readonly account = reactive({
    name: "",
    password: "",
    old: "",
    nick: "",
    avatar: "",
  });
  readonly roles = {
    奶蛙: "frog",
    小奶蛙: "little",
    奶蛋: "egg",
    奶鼠: "mouse",
    奶豆: "bean",
  };
  private seq = 0;
  private top = 0;
  private index = 0;
  private sourceList: any[] = [];
  readonly filtered = computed(() => Object.values(this.f).some(Boolean));
  readonly guidePage = computed(() => {
    if (s.tab === "home") return "gallery";
    if (s.tab === "me") return Object.keys(profilePages).find(k => profilePages[k] === this.sub.value) || "works";
    return s.tool === "GIF 制作" ? "motion" : s.tool === "动作跟拍" ? "transfer" : "replace";
  });

  constructor() {
    watch(
      () => s.login,
      () => (this.err.value = ""),
    );
    watch(
      () => !!(this.modal.value || this.choice.value || s.login),
      (v) => (document.body.style.overflow = v ? "hidden" : ""),
    );
    onMounted(() => {
      this.boot();
      window.addEventListener("hashchange", this.shortcut);
      window.addEventListener("keydown", this.keys);
      window.addEventListener("scroll", this.scroll);
      if (desk) desk.server().then((v) => (this.server.value = v));
    });
    onUnmounted(() => {
      window.removeEventListener("keydown", this.keys);
      window.removeEventListener("hashchange", this.shortcut);
      window.removeEventListener("scroll", this.scroll);
    });
  }

  readonly search = async (append = false) => {
    const n = ++this.seq;
    this.busy.value = true;
    try {
      const r = await api(
        "browse?" +
          new URLSearchParams({
            ...this.f,
            shuffle: String(this.f.shuffle),
            skip: String(append ? this.photos.value.length : 0),
          }),
      );
      if (n === this.seq) {
        this.photos.value = append ? [...this.photos.value, ...r.list] : r.list;
        this.total.value = r.count;
        this.intent.value = r.intent;
      }
    } finally {
      if (n === this.seq) this.busy.value = false;
    }
  };

  readonly reset = (q = "") => {
    Object.assign(this.f, {
      q,
      role: "",
      topic: "",
      fmt: "",
      tag: "",
      shuffle: 0,
    });
    return this.search();
  };

  readonly filter = (k: string, v: string) => {
    this.f[k] = this.f[k] === v ? "" : v;
    this.f.shuffle = 0;
    this.search();
  };

  readonly boot = async () => {
    const entry = !s.ready && location.hash;
    try {
      await reload();
      await this.search();
      if (entry) await this.shortcut();
    } catch (e) {
      s.net = true;
    }
  };

  private readonly shortcut = async () => {
    const target = location.hash.slice(1);
    if (target === "gallery" || Object.hasOwn(profilePages, target)) {
      await this.guideAction({ target, value: "" });
      return;
    }
    const name = {
      "#gif": "GIF 制作",
      "#edit": "GIF 制作",
      "#replace": "视频换角色",
      "#transfer": "动作跟拍",
    }[location.hash];
    if (!name) return;
    await this.go("studio");
    await this.studio.value?.chooseMode(name);
  };

  readonly guideAction = async ({ target, value }: GuideAction) => {
    if (target === "search" || target === "gallery") {
      await this.go("home");
      if (target === "search") await this.reset(value);
      window.scrollTo(0, 0);
    } else if (Object.hasOwn(profilePages, target)) {
      this.sub.value = profilePages[target];
      await this.go("me");
    } else if (Object.hasOwn(guidePages, target)) {
      const trim = target === "trimGif" ? "gif" : target === "trimMp4" ? "mp4" : undefined;
      const tool = trim && s.tool === "动作跟拍" ? s.tool :
        target === "transfer" ? "动作跟拍" : target === "replace" || trim ? "视频换角色" : "GIF 制作";
      await this.go("studio");
      await this.studio.value?.openFromGuide(tool, target === "draft" ? value : "", trim);
    }
  };

  readonly go = async (tab: string) => {
    if (tab === "studio" && !s.user?.daily) {
      notify("请登录已获创作权限的账号");
      return;
    }
    if (tab === "me" && !s.user) {
      need(() => this.go("me"));
      return;
    }
    if (s.tab === "home") this.top = window.scrollY;
    this.picker.value?.close();
    this.choice.value = null;
    s.tab = tab;
    this.modal.value = null;
    if (tab === "me") {
      await reload();
      if (s.user) Object.assign(this.account, s.user);
    }
    await nextTick();
    window.scrollTo(0, tab === "home" ? this.top : 0);
  };

  readonly show = (x: any, list = this.photos.value) => {
    this.sourceList = list;
    this.index = list.findIndex((i) => i.id === x.id);
    this.modal.value = x;
  };

  readonly move = (delta: number) => {
    this.show(
      this.sourceList[(this.index + delta + this.sourceList.length) % this.sourceList.length],
      this.sourceList,
    );
  };

  readonly chooseTool = async (x: any) => {
    if (x.fmt !== "静态图") return;
    this.choice.value = x;
    await nextTick();
    this.picker.value?.showModal();
  };

  readonly startWithPhoto = (tool: string) => {
    if (!this.choice.value) return;
    this.studio.value.startWithPhoto(this.choice.value, tool);
    return this.go("studio");
  };

  readonly previewWork = async (x: any) => {
    this.work.value = x;
    this.previewIssue.value = "";
    await nextTick();
    this.workDialog.value?.showModal();
    if (!x.out && this.draftCanvas.value) {
      try {
        await previewDraft(this.draftCanvas.value, x.doc);
      } catch {
        if (this.work.value?.id === x.id) this.previewIssue.value = "草稿素材暂时无法加载";
      }
    }
  };

  readonly job = async (x: any) => {
    await this.go("studio");
    this.studio.value?.job(x);
  };

  readonly close = () => {
    if (s.login) {
      s.login = "";
      s.pending = null;
    } else this.modal.value = null;
  };

  readonly changeServer = async () => {
    try {
      await desk.setServer(this.server.value.trim());
    } catch {
      this.err.value = "请使用 https://onlynaiwas.top 或受信任的私网地址";
    }
  };

  readonly enter = async (action = s.login) => {
    if (this.spin.value) return;
    this.spin.value = true;
    this.err.value = "";
    try {
      await api("account/" + action, this.account);
      this.account.password = this.account.old = "";
      s.login = "";
      if (action === "logout") {
        this.studio.value?.clear();
        s.tab = "home";
        this.sub.value = "作品";
      }
      await reload();
      if (s.user) Object.assign(this.account, s.user);
      if (s.role === "admin" && action === "login") {
        this.sub.value = "管理中心";
        await this.go("me");
      }
      const task = s.pending;
      s.pending = null;
      if (task) {
        await task();
        return;
      }
      notify(
        action === "logout"
          ? "已退出"
          : action === "password" || action === "profile"
            ? "已更新"
            : "登录成功",
      );
    } catch (e: any) {
      this.err.value = e.message;
      notify(e.message);
    } finally {
      this.spin.value = false;
    }
  };

  readonly remove = async (x: any) => {
    if (confirm("确定删除此记录？删除后无法恢复。")) {
      await api("item/" + x.id, {}, "DELETE");
      await reload();
    }
  };

  private readonly keys = (e: KeyboardEvent) => {
    if (this.choice.value) return;
    if (e.key === "Escape") this.close();
    if (this.modal.value && !s.login) {
      if (e.key === "ArrowRight") this.move(1);
      if (e.key === "ArrowLeft") this.move(-1);
    }
  };

  private readonly scroll = () => {
    this.playing.value = "";
  };

  readonly failedImage = (e: Event) => {
    const img = e.target as HTMLImageElement;
    if (!img.dataset.fallback) {
      img.dataset.fallback = "1";
      img.src = art("pink-crying");
      s.net = true;
    }
  };
}
