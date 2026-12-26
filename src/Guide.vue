<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from "vue";
import {
  ArrowUp, ArrowUpRight, ChevronRight, MessageCircleMore, MessageSquarePlus,
  Sparkles, X, Lightbulb, Search, WandSparkles, Scissors, History,
} from "lucide-vue-next";
import { api, state as s } from "./state";
import { type GuideAction, guidePages, link } from "./guide";
import Pet from "./Pet.vue";

const props = defineProps<{ page: string }>();
const emit = defineEmits<{ action: [action: GuideAction] }>();
type Turn = {
  question: string;
  answer?: string;
  actions?: GuideAction[];
  source?: "local" | "ai";
  error?: string;
};

class GuideController {
  readonly turns = ref<Turn[]>([]);
  readonly draft = ref("");
  readonly opened = ref(false);
  readonly phase = ref<"idle" | "thinking" | "answered">("idle");
  readonly thinking = computed(() => this.phase.value === "thinking");
  readonly ai = computed(() => !!(s.configured?.AGDR && s.user?.daily));
  readonly field = ref<HTMLTextAreaElement>();
  readonly chat = ref<HTMLElement>();
  readonly launcher = ref<HTMLButtonElement>();
  readonly prompts = [
    { icon: WandSparkles, text: "怎样让图片动起来？" },
    { icon: Scissors, text: "怎么把视频截成 GIF？" },
    { icon: History, text: "在哪里找回生成的作品？" },
  ];
  private session = 0;

  constructor() {
    watch(() => s.user?.name, this.reset);
    onMounted(() => window.addEventListener("keydown", this.escape));
    onUnmounted(() => {
      this.session++;
      window.removeEventListener("keydown", this.escape);
    });
  }

  readonly reset = () => {
    this.session++;
    this.phase.value = "idle";
    this.turns.value = [];
    this.draft.value = "";
  };

  readonly toggle = () => {
    this.opened.value = !this.opened.value;
    if (this.opened.value) {
      nextTick(() => {
        if (matchMedia("(pointer: fine)").matches) this.field.value?.focus();
        this.scroll();
      });
    } else this.launcher.value?.focus({ preventScroll: true });
  };

  private readonly escape = (event: KeyboardEvent) => {
    if (event.key === "Escape" && this.opened.value && !s.login &&
        !document.querySelector(".veil, dialog[open]") && !event.isComposing) this.toggle();
  };

  private readonly scroll = () => {
    nextTick(() => {
      if (this.chat.value) this.chat.value.scrollTop = this.chat.value.scrollHeight;
    });
  };

  readonly prepare = (text: string) => {
    this.draft.value = text;
    this.field.value?.focus();
  };

  readonly action = (a: GuideAction) => {
    this.opened.value = false;
    emit("action", a);
  };

  readonly enter = (e: KeyboardEvent) => {
    if (e.isComposing || e.shiftKey) return;
    e.preventDefault();
    this.send();
  };

  readonly send = async () => {
    const question = this.draft.value.trim();
    if (!question || this.thinking.value || !s.ready) return;
    const id = this.session;
    const history = this.turns.value.filter(t => t.source === "ai").slice(-4)
      .map(({ question, answer }) => ({ question, answer }));
    this.turns.value.push({ question });
    const turn = this.turns.value.at(-1);
    this.draft.value = "";
    this.phase.value = "thinking";
    this.scroll();
    try {
      const [result] = await Promise.all([
        api("guide", { page: props.page, question, history: this.ai.value ? history : [], useAI: this.ai.value }),
        new Promise(resolve => setTimeout(resolve, 600)),
      ]);
      if (id !== this.session) return;
      if (!result.answer) throw Error("未收到回答，请稍后再试");
      turn.answer = result.answer;
      turn.source = result.source;
      turn.actions = result.actions.filter((a: GuideAction) => Object.hasOwn(guidePages, a.target));
      this.phase.value = "answered";
    } catch (e: any) {
      if (id !== this.session) return;
      turn.error = e.message;
      this.phase.value = "idle";
    }
    this.scroll();
  };
}

const {
  turns, draft, opened, phase, thinking, ai, field, chat, launcher, prompts,
  reset, toggle, prepare, action, enter, send
} = new GuideController();
</script>

<template>
  <div class="guide" :data-phase="phase">
    <section v-if="opened" id="pet-panel" role="dialog" aria-label="奶娃助手">
      <div class="cap">
        <MessageCircleMore /><strong>奶娃助手</strong>
        <span>{{ ai ? "AI 对话" : "本地帮助" }}</span>
        <button class="push" title="新对话" aria-label="新对话" :disabled="thinking || !turns.length" @click="reset">
          <MessageSquarePlus />
        </button>
        <button aria-label="收起对话" @click="toggle"><X /></button>
      </div>
      <div class="chat" ref="chat" role="log" aria-live="polite">
        <div v-if="!turns.length" class="start">
          <strong>嗨，有什么想问的？</strong>
          <p>{{ ai ? "我能带你找表情、写动作描述，也能教你用创意工坊。" : "我能介绍图库和创意工坊的用法，带你打开对应页面。" }}</p>
          <button v-for="p of prompts" :key="p.text" @click="prepare(p.text)">
            <component :is="p.icon" />{{ p.text }}<ChevronRight class="push" />
          </button>
        </div>
        <div v-for="(t,i) of turns" :key="i" class="turn">
          <p class="ask">{{ t.question }}</p>
          <template v-if="t.answer">
            <p class="answer">{{ t.answer }}</p>
            <div class="links" v-if="t.actions.length">
              <template v-for="(a,j) of t.actions" :key="j">
                <a v-if="link(a.target)" :href="link(a.target)" @click.prevent="action(a)">
                  {{ guidePages[a.target] }}<ArrowUpRight />
                </a>
                <button v-else @click="action(a)">
                  <Search v-if="a.target === 'search'" />
                  {{ a.target === "search" ? "搜索「" + a.value + "」" : guidePages[a.target] }}
                  <ArrowUpRight />
                </button>
              </template>
            </div>
          </template>
          <div v-else-if="t.error" role="alert">
            {{ t.error }}<button @click="prepare(t.question)">重新编辑</button>
          </div>
          <p v-else class="waiting"><Sparkles />奶娃正在思考<span>…</span></p>
        </div>
      </div>
      <form @submit.prevent="send">
        <div class="compose">
          <textarea v-model="draft" ref="field" aria-label="问问奶娃" rows="2" maxlength="800"
            placeholder="问问奶娃…" @keydown.enter="enter" />
          <button aria-label="发送问题" :disabled="!draft.trim() || thinking || !s.ready"><ArrowUp /></button>
        </div>
        <small v-if="ai">问题、最近 4 轮对话和页面名称会发给外部 AI</small>
        <small v-else-if="!s.user">登录已授权账号可使用 AI 对话 <button type="button" @click="s.login = 'login'">登录</button></small>
        <small v-else>{{ s.configured?.AGDR ? "开通 AI 对话请联系机主授权" : "AI 服务暂不可用，当前使用本地帮助" }}</small>
      </form>
    </section>
    <button ref="launcher" class="pet" :aria-expanded="opened" aria-controls="pet-panel"
      :aria-label="opened ? '收起奶娃助手' : '打开奶娃助手'" title="奶娃助手" @click="toggle">
      <Pet :phase="phase" />
      <span><Lightbulb v-if="phase === 'answered'" /><Sparkles v-else-if="thinking" /><MessageCircleMore v-else /></span>
    </button>
  </div>
</template>

<style scoped>
.guide {
  --gap: max(18px, env(safe-area-inset-bottom));
  --pet: 80px;
  position: fixed;
  z-index: 10;
  right: max(22px, env(safe-area-inset-right));
  bottom: var(--gap);
  font-size: 14px;
}
.pet {
  position: relative;
  width: var(--pet);
  aspect-ratio: 1;
  border: 2px solid var(--ink);
  border-radius: 50%;
  padding: 3px;
  background: white;
  box-shadow: 2px 3px 0 var(--ink), 0 6px 22px #48290020;
}
.pet:hover { transform: translateY(-2px); }
.pet span {
  position: absolute;
  right: -6px;
  top: -6px;
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  border-radius: 50%;
  background: var(--sun);
  border: 2px solid var(--ink);
}
.pet svg { width: 17px; height: 17px; }
section {
  position: absolute;
  bottom: calc(100% + 16px);
  right: 0;
  display: flex;
  flex-direction: column;
  width: min(370px, calc(100vw - 32px));
  height: min(494px, calc(100dvh - var(--pet) - var(--gap) - 32px));
  overflow: hidden;
  background: var(--cream);
  border: 2px solid;
  border-radius: 23px;
  box-shadow: 4px 5px var(--ink), 0 12px 40px #432b1029;
}
.cap, .compose, .waiting, small, .links { display: flex; align-items: center; gap: 7px; }
.cap {
  background: var(--sun);
  border-bottom: 2px solid;
  padding: 10px 12px 10px 17px;
  gap: 5px;
}
.cap strong { font-size: 17px; }
.cap span { font-size: 12px; margin-left: 3px; }
.cap button { border-radius: 50%; width: 32px; height: 32px; }
.cap button:hover:not(:disabled) { background: #ffffff85; }
.chat {
  flex: 1;
  min-height: 0;
  padding: 18px 16px 8px;
  overflow-y: auto;
  overscroll-behavior: contain;
  scrollbar-width: thin;
}
.start strong { font-size: 19px; }
.start p { color: #665b4b; margin: 6px 0 18px; }
.start button {
  background: white;
  border: 1px solid var(--line);
  border-radius: 13px;
  width: 100%;
  margin-top: 8px;
  padding: 11px;
  text-align: left;
}
.start button:hover, .links > :hover { border-color: var(--ink); background: #fff1b7; }
.start svg, .links svg { width: 16px; height: 16px; }
.turn + .turn { margin-top: 18px; }
.turn p { white-space: pre-wrap; padding: 10px 13px; width: fit-content; line-height: 1.65; }
.ask { background: var(--sun); border-radius: 16px 16px 4px 16px; margin: 0 0 12px auto; max-width: 88%; }
.answer, .waiting { background: white; border: 1px solid var(--line); border-radius: 4px 16px 16px; }
.waiting { gap: 4px; color: var(--muted); }
.links { margin-top: 8px; flex-wrap: wrap; }
.links > * {
  text-align: left;
  padding: 6px 10px;
  border: 1px solid #ceac43;
  font-size: 13px;
  background: #fff4c6;
  border-radius: 12px;
  gap: 4px;
}
form { padding: 10px 14px 12px; }
.compose { background: white; border: 1.5px solid; border-radius: 16px; padding: 9px; align-items: end; }
.compose:focus-within { box-shadow: 0 0 0 2px var(--sun); }
textarea, textarea:focus { flex: 1; border: 0; box-shadow: none; padding: 2px 4px; resize: none; }
.compose button { border-radius: 50%; background: var(--sun); border: 1.5px solid; width: 36px; height: 36px; }
small { color: #746958; justify-content: center; margin-top: 9px; font-size: 12px; }
small button, [role="alert"] button { text-decoration: underline; color: var(--ink); }
@media (max-width: 600px), (max-height: 600px) {
  .guide { --pet: 60px; --gap: max(13px, env(safe-area-inset-bottom)); right: 14px; }
  .pet span { width: 24px; height: 24px; }
  .pet svg { width: 14px; height: 14px; }
  textarea { font-size: 16px; }
}
@media (max-height: 450px) {
  .cap { padding-block: 3px; }
  form { padding-block: 4px; }
  .compose { padding: 4px; }
  textarea { height: 36px; }
}
</style>
