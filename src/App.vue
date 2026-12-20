<script setup lang="ts">
import {
  ref,
  reactive,
  computed,
  onMounted,
  onUnmounted,
  nextTick,
  watch,
} from "vue";
import {
  Search,
  Download,
  Shuffle,
  Heart,
  Images,
  Clapperboard,
  ArrowRight,
  SlidersHorizontal,
  ChevronLeft,
  ChevronRight,
  ChevronDown,
  X,
  WandSparkles,
  UserRound,
  Trash2,
  LogOut,
  RefreshCw,
  ArrowDownToLine,
  PenLine,
  MonitorDown,
  Sparkles,
  Settings,
  Star,
  Check,
  Copy,
  Play,
} from "lucide-vue-next";
import {
  state as s,
  api,
  desk,
  need,
  reload,
  notify,
  url,
  thumb,
  art,
  download,
  favorite,
  liked,
  stamp,
} from "./state";
import Studio from "./Studio.vue";
const photos = ref<any[]>([]),
  intent = ref([]),
  total = ref(0),
  studio = ref<any>(),
  modal = ref<any>(),
  source = ref<any>(),
  playing = ref(""),
  busy = ref(false),
  more = ref(false),
  sub = ref("作品"),
  selected = ref(),
  err = ref(""),
  spin = ref(false),
  server = ref("");
const fields = {
  role: "角色",
  topic: "主题",
  mood: "情绪",
  fmt: "格式",
  tag: "标签",
};
const f = reactive({
  q: "",
  role: "",
  mood: "",
  topic: "",
  fmt: "",
  tag: "",
  shuffle: 0,
});
const account = reactive({
  name: "",
  password: "",
  old: "",
  nick: "",
  avatar: "",
});
const roles = {
  奶蛙: "frog",
  小奶蛙: "little",
  奶蛋: "egg",
  奶鼠: "mouse",
  奶豆: "bean",
  奶屎: "poo",
  奶龙本体: "dragon",
};
let seq = 0,
  top = 0,
  index = 0,
  sourceList: any[] = [],
  previewSeq = 0;
const filtered = computed(() => Object.values(f).some(Boolean));
async function search(append = false) {
  const n = ++seq;
  busy.value = true;
  try {
    const r = await api(
      "browse?" +
        new URLSearchParams({
          ...f,
          shuffle: String(f.shuffle),
          skip: String(append ? photos.value.length : 0),
        }),
    );
    if (n === seq) {
      photos.value = append ? [...photos.value, ...r.list] : r.list;
      total.value = r.count;
      intent.value = r.intent;
    }
  } finally {
    if (n === seq) busy.value = false;
  }
}
function reset() {
  Object.assign(f, {
    q: "",
    role: "",
    mood: "",
    topic: "",
    fmt: "",
    tag: "",
    shuffle: 0,
  });
  search();
}
function filter(k: string, v: string) {
  f[k] = f[k] === v ? "" : v;
  f.shuffle = 0;
  search();
}
async function boot() {
  const entry = !s.ready && location.hash;
  try {
    await reload();
    await search();
    if (entry) await shortcut();
  } catch (e) {
    s.net = true;
  }
}
async function shortcut() {
  const name = {
    "#gif": "GIF 制作",
    "#edit": "图片编辑",
    "#replace": "视频换角色",
  }[location.hash];
  if (!name) return;
  await go("studio");
  await studio.value.chooseMode(name);
}
async function go(tab: string) {
  if (tab === "me" && !s.user) {
    need(() => go("me"));
    return;
  }
  if (s.tab === "home") top = window.scrollY;
  s.tab = tab;
  modal.value = null;
  if (tab === "me") {
    await reload();
    if (s.user) Object.assign(account, s.user);
  }
  await nextTick();
  window.scrollTo(0, tab === "home" ? top : 0);
}
async function show(x: any, list = photos.value) {
  sourceList = list;
  index = list.findIndex((i) => i.id === x.id);
  modal.value = x;
  source.value = null;
  const n = ++previewSeq;
  const r = await api("source/" + x.id);
  if (n === previewSeq) source.value = r;
}
function move(delta: number) {
  show(
    sourceList[(index + delta + sourceList.length) % sourceList.length],
    sourceList,
  );
}
async function edit(x: any) {
  modal.value = null;
  await go("studio");
  await studio.value.open(x);
}
async function resume(x: any) {
  await go("studio");
  await studio.value.restore(x);
}
async function job(x: any) {
  await go("studio");
  studio.value.job(x);
}
function close() {
  if (s.login) {
    s.login = "";
    s.pending = null;
  } else modal.value = null;
}
async function enter(action = s.login) {
  if (spin.value) return;
  spin.value = true;
  err.value = "";
  try {
    await api("account/" + action, account);
    account.password = account.old = "";
    s.login = "";
    if (action === "logout") {
      studio.value.clear();
      s.tab = "home";
      sub.value = "作品";
    }
    await reload();
    if (s.user) Object.assign(account, s.user);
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
    err.value = e.message;
    notify(e.message);
  } finally {
    spin.value = false;
  }
}
async function remove(x: any) {
  if (confirm("确定删除此记录？删除后无法恢复。")) {
    await api("item/" + x.id, {}, "DELETE");
    await reload();
  }
}
function keys(e: KeyboardEvent) {
  if (e.key === "Escape") close();
  if (modal.value && !s.login) {
    if (e.key === "ArrowRight") move(1);
    if (e.key === "ArrowLeft") move(-1);
  }
}
watch(
  () => s.login,
  () => (err.value = ""),
);
watch(
  () => !!(modal.value || s.login),
  (v) => (document.body.style.overflow = v ? "hidden" : ""),
);
function scroll() {
  playing.value = "";
}
function failedImage(e: Event) {
  const img = e.target as HTMLImageElement;
  if (!img.dataset.fallback) {
    img.dataset.fallback = "1";
    img.src = art("pink-crying");
    s.net = true;
  }
}
onMounted(() => {
  boot();
  window.addEventListener("hashchange", shortcut);
  window.addEventListener("keydown", keys);
  window.addEventListener("scroll", scroll);
  if (desk) desk.server().then((v) => (server.value = v));
});
onUnmounted(() => {
  window.removeEventListener("keydown", keys);
  window.removeEventListener("hashchange", shortcut);
  window.removeEventListener("scroll", scroll);
});
</script>
<template>
  <header>
    <div class="nav wrap">
      <button class="brand" @click="go('home')">
        <img src="/icon.svg" />Only奶娃s
      </button>
      <nav>
        <button :class="{ on: s.tab === 'home' }" @click="go('home')">
          <Images />奶娃表情包</button
        ><button :class="{ on: s.tab === 'studio' }" @click="go('studio')">
          <WandSparkles />奶娃创意工坊
        </button>
      </nav>
      <div class="actions">
        <a
          aria-label="下载 Windows 客户端"
          class="client"
          v-if="!desk"
          href="/download/OnlyNaiwas-1.0.0-x64.exe"
          download
          ><MonitorDown /><span>Windows 客户端</span></a
        >
        <button v-else title="服务器地址" @click="s.login = 'server'">
          <Settings />
        </button>
        <button class="login" v-if="!s.user" @click="s.login = 'login'">
          <UserRound />登录
        </button>
        <button v-else class="avatar" :title="s.user.nick" @click="go('me')">
          <img :src="thumb(s.user.avatar)" />
        </button>
      </div>
    </div>
  </header>
  <div class="network" v-if="s.net">
    连接没跟上，画布还在本页
    <button class="btn" @click="boot"><RefreshCw />重新连接</button>
  </div>
  <main class="wrap home" v-show="s.tab === 'home'">
    <section class="hero">
      <div class="headline">
        <h1>奶娃表情包<span class="burst">✳</span></h1>
        <p>这里只有奶娃。</p>
      </div>
      <form
        class="search"
        @submit.prevent="
          f.shuffle = 0;
          search();
        "
      >
        <img v-if="s.ready" :src="art('frog')" class="peep" /><Search /><input
          v-model="f.q"
          maxlength="180"
          placeholder="想发什么？试试「生气又不敢说话」"
          aria-label="搜索表情包"
        /><button
          type="button"
          v-if="f.q"
          @click="
            f.q = '';
            search();
          "
        >
          <X /></button
        ><button class="primary">搜索</button>
      </form>
      <button
        aria-label="随机来点"
        class="shuffle btn"
        @click="
          f.shuffle = Math.floor(Math.random() * 1e8) + 1;
          search();
        "
      >
        <Shuffle />随机来点
      </button>
    </section>
    <section class="filters">
      <div class="strip">
        <button :class="{ active: !f.role }" @click="filter('role', '')">
          <Images />全部角色</button
        ><template v-for="(key, role) in roles"
          ><button
            v-if="s.facets.role?.[role]"
            :class="{ active: f.role === role }"
            @click="filter('role', role)"
          >
            <img :src="art(key)" />{{
              role === "奶蛙" ? "奶娃" : role.replace("本体", "")
            }}
          </button></template
        >
        <button class="more" @click="more = !more">
          <SlidersHorizontal />更多筛选<ChevronDown />
        </button>
      </div>
      <div class="row selects" v-if="more">
        <label v-for="(label, k) in fields"
          >{{ label
          }}<select v-model="f[k]" @change="search()">
            <option value="">全部</option>
            <option
              v-for="(v, t) in s.facets[k === 'tag' ? 'tags' : k]"
              :value="t"
            >
              {{ t }} ({{ v }})
            </option>
          </select></label
        >
      </div>
      <div class="row moods">
        <button :class="{ chosen: !f.mood }" @click="filter('mood', '')">
          全部情绪</button
        ><button
          v-for="(n, k) in s.facets.mood"
          :class="{ chosen: f.mood === String(k) }"
          @click="filter('mood', String(k))"
        >
          {{ k }}</button
        ><i></i
        ><button
          v-for="(n, k) in s.facets.fmt"
          :class="{ chosen: f.fmt === String(k) }"
          @click="filter('fmt', String(k))"
        >
          {{ k }}
        </button>
        <button v-if="filtered" @click="reset" class="text"><X />清空</button
        ><small class="push">{{
          busy ? "正在翻找…" : total + " 个表情"
        }}</small>
      </div>
    </section>
    <p v-if="intent.length" class="hint">
      识别到 {{ intent.join(" · ") }}　按匹配度排序
    </p>
    <div class="wall">
      <article
        v-for="x in photos"
        :key="x.id"
        class="tile"
        @mouseenter="playing = x.id"
        @mouseleave="playing = ''"
      >
        <button class="pic" @click="show(x)" :aria-label="x.title">
          <img
            loading="lazy"
            :style="{ aspectRatio: x.w + '/' + x.h }"
            :src="x.ms && playing === x.id ? url(x.id) : thumb(x.id)"
            @error="failedImage"
          /><b v-if="x.ms"><Play />{{ x.fmt }}</b>
        </button>
        <div class="caption">
          <button @click="show(x)">{{ x.title }}</button
          ><button
            title="收藏"
            :class="{ red: liked(x.id) }"
            @click="favorite(x)"
          >
            <Heart />
          </button>
        </div>
        <button class="make" title="进入工坊" @click="edit(x)">
          <WandSparkles />
        </button>
      </article>
    </div>
    <div class="empty" v-if="!photos.length && !busy && s.ready">
      <img :src="art('pink-crying')" />没翻到，换个心情试试
      <div class="row">
        <button class="btn" @click="reset">清空筛选</button
        ><button
          class="btn"
          @click="
            Object.assign(f, {
              role: '',
              topic: '',
              fmt: '',
              tag: '',
              q: '',
              mood: '开心',
            });
            search();
          "
        >
          看看开心的
        </button>
      </div>
    </div>
    <button
      class="btn center"
      v-if="photos.length < total"
      :disabled="busy"
      @click="search(true)"
    >
      {{ busy ? "正在加载" : "再来一批" }}<ChevronDown />
    </button>
    <footer>
      私网素材库 · 来源 NaiwaHub　权利归原作者，使用前请查看单项来源与许可
    </footer>
  </main>
  <Studio
    v-show="s.tab === 'studio'"
    ref="studio"
    @home="go('home')"
    @library="go('me')"
  />
  <main class="wrap profile" v-if="s.tab === 'me' && s.user">
    <div class="row">
      <img class="big" :src="thumb(s.user.avatar)" />
      <div>
        <h1>{{ s.user.nick }}</h1>
        <small>{{ s.user.name }}</small>
      </div>
      <button class="btn push" @click="enter('logout')"><LogOut />退出</button>
    </div>
    <div class="row tabs">
      <button
        v-for="t in ['作品', '收藏', '创作历史', '账号管理']"
        :class="{ active: t === sub }"
        @click="sub = t"
      >
        {{ t }}</button
      ><button title="刷新" @click="reload"><RefreshCw /></button>
    </div>
    <div class="grid" v-if="sub === '收藏'">
      <article v-for="x in s.favs" class="card">
        <button @click="show(x, s.favs)"><img :src="thumb(x.id)" /></button>
        <div class="row">
          <button @click="edit(x)">进入工坊</button
          ><button class="red push" @click="favorite(x)"><Heart /></button>
        </div>
      </article>
    </div>
    <div class="grid" v-if="sub === '作品'">
      <article class="card" v-for="x in s.works">
        <button @click="resume(x)">
          <img :src="thumb(x.out || x.doc.frames[0].id)" /></button
        ><strong>{{ x.title }}</strong
        ><small
          >{{ x.out ? x.fmt.toUpperCase() : "草稿" }} · {{ stamp(x.ts) }}</small
        >
        <div class="row">
          <button class="btn" @click="resume(x)"><PenLine />继续编辑</button
          ><button v-if="x.out" title="下载" @click="download(x.out, x.fmt)">
            <Download /></button
          ><button title="删除" class="push" @click="remove(x)">
            <Trash2 />
          </button>
        </div>
      </article>
    </div>
    <div v-if="sub === '创作历史'">
      <div class="history row" v-for="x in s.jobs">
        <button @click="job(x)">
          {{
            x.params.mode === "h3"
              ? "AI 动图 · " + x.params.prompt.slice(0, 18)
              : x.params.mode.toUpperCase()
          }}
          · {{ x.state }} <ArrowRight /></button
        ><small>{{ stamp(x.ts) }} {{ x.id.slice(-8) }}</small
        ><button
          v-if="x.result"
          @click="download(x.result, x.resultInfo.format)"
        >
          <Download /></button
        ><button
          class="push"
          v-if="['完成', '失败', '转码待重试'].includes(x.state)"
          @click="remove(x)"
        >
          <Trash2 />
        </button>
      </div>
      <div class="history row" v-for="x in s.works">
        <button @click="resume(x)">{{ x.title }} <ArrowRight /></button
        ><small
          >{{ stamp(x.ts) }} · {{ x.doc.log?.join(" → ") || "手动编辑" }} →
          保存成功</small
        >
      </div>
    </div>
    <div v-if="sub === '账号管理'" class="account">
      <h2>挑一个头像</h2>
      <div class="stickers">
        <button
          v-for="x in s.stickers"
          :class="{ active: x.id === account.avatar }"
          @click="account.avatar = x.id"
        >
          <img :src="thumb(x.id)" :title="x.title" />
        </button>
      </div>
      <input v-model="account.nick" placeholder="昵称" /><button
        class="primary"
        @click="enter('profile')"
      >
        保存资料
      </button>
      <h2>修改密码</h2>
      <input
        type="password"
        v-model="account.old"
        placeholder="当前密码"
      /><input
        type="password"
        v-model="account.password"
        placeholder="新密码，至少 8 位"
      /><button class="btn" @click="enter('password')">更新密码</button>
    </div>
    <div
      class="empty"
      v-if="
        (sub === '收藏' && !s.favs.length) ||
        (sub === '作品' && !s.works.length) ||
        (sub === '创作历史' && !s.jobs.length && !s.works.length)
      "
    >
      <img :src="art('little')" />还空着呢<button
        class="btn"
        @click="go('home')"
      >
        去挑表情包
      </button>
    </div>
  </main>
  <div class="veil" v-if="modal" @click.self="close">
    <div class="pop detail">
      <button class="cross" @click="close"><X /></button>
      <div class="viewer">
        <button @click="move(-1)"><ChevronLeft /></button
        ><img :src="url(modal.id)" /><button @click="move(1)">
          <ChevronRight />
        </button>
      </div>
      <div class="meta">
        <h2>{{ modal.title }}</h2>
        <small
          >{{ modal.w }} × {{ modal.h }} · {{ modal.ext.toUpperCase() }}
          {{ modal.ms ? modal.ms / 1000 + " 秒" : "" }}</small
        >
        <p>{{ modal.desc }}</p>
        <div class="row">
          <button
            class="tag"
            v-for="t in modal.tags"
            @click="
              close();
              go('home');
              filter('tag', t);
            "
          >
            # {{ t }}
          </button>
        </div>
        <div class="row">
          <button class="primary" @click="edit(modal)">
            <WandSparkles />进入工坊</button
          ><button class="btn" @click="download(modal.id, modal.ext)">
            <Download />原图</button
          ><button :class="{ red: liked(modal.id) }" @click="favorite(modal)">
            <Heart /></button
          ><button
            v-if="desk && !modal.ms"
            @click="download(modal.id, modal.ext, true)"
          >
            <Copy />
          </button>
        </div>
        <details open v-if="source">
          <summary>来源与用途</summary>
          <small v-if="source.rights?.sourceNotes?.zh">{{
            source.rights.sourceNotes.zh
          }}</small>
          <small v-if="source.rights?.attributionURL">{{
            source.rights.attributionURL
          }}</small>
          <small
            >{{ source.creator?.name || source.creator || "作者待核验" }} ·
            {{ source.rights?.license || "权利待核验"
            }}<br />仅供私网查阅。编辑前请确认已获得相应用途授权。<br /><a
              v-if="modal.src"
              :href="modal.src"
              target="_blank"
              rel="noreferrer"
              >NaiwaHub 原页 ↗</a
            >　<a :href="'/api/source/' + modal.id" target="_blank"
              >完整署名记录</a
            ></small
          >
        </details>
      </div>
    </div>
  </div>
  <div class="veil" v-if="s.login" @click.self="close">
    <form
      class="pop signin"
      @submit.prevent="s.login === 'server' ? desk.setServer(server) : enter()"
    >
      <button type="button" class="cross" @click="close"><X /></button>
      <template v-if="s.login === 'server'"
        ><h2>服务器地址</h2>
        <input v-model="server" required /><button class="primary">
          保存并重连
        </button></template
      >
      <template v-else
        ><img v-if="s.ready" :src="art('egg')" />
        <h2>{{ s.login === "login" ? "登录 Only奶娃s" : "注册新账号" }}</h2>
        <input
          v-model="account.name"
          placeholder="账号"
          required
          autocomplete="username"
        /><input
          v-model="account.password"
          type="password"
          minlength="8"
          placeholder="密码，至少 8 位"
          required
        /><small v-if="err">{{ err }}</small>
        <button class="primary" :disabled="spin">
          {{ s.login === "login" ? "登录" : "注册并登录" }}</button
        ><button
          type="button"
          @click="s.login = s.login === 'login' ? 'register' : 'login'"
        >
          {{ s.login === "login" ? "没有账号？去注册" : "已有账号，去登录" }}
        </button></template
      >
    </form>
  </div>
  <div class="toast" v-if="s.notice">
    <img
      v-if="s.ready"
      :src="art(s.notice.includes('收藏') ? 'mouse' : 'bean')"
    />{{ s.notice }}
  </div>
</template>
