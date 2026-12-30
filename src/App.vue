<script setup lang="ts">
import { Search, Download, Shuffle, Heart, Images, ArrowRight, SlidersHorizontal, ChevronLeft, ChevronRight, ChevronDown, X, WandSparkles, UserRound, Trash2, LogOut, RefreshCw, Eye, MonitorDown, Settings, Copy, Play } from "lucide-vue-next";
import { state as s, desk, reload, url, thumb, art, download, favorite, liked, stamp, workLog } from "./state";
import AdminPanel from "./AdminPanel.vue";
import Studio from "./Studio.vue";
import Guide from "./Guide.vue";
import { AppController } from "./AppController";

const {
  photos, intent, total, studio, modal, work, workDialog, draftCanvas,
  previewIssue, choice, picker, playing, busy, more, sub, err, spin, server,
  destinations, fields, f, account, roles, filtered, guidePage, search, reset,
  filter, boot, guideAction, go, show, move, chooseTool, startWithPhoto,
  previewWork, job, close, enter, changeServer, remove, failedImage
} = new AppController();
</script>
<template>
  <header>
    <div class="nav wrap">
      <button class="brand" @click="go('home')">
        <img src="./assets/laugh.gif" alt="" />Only奶娃s
      </button>
      <nav>
        <button :class="{ on: s.tab === 'home' }" @click="go('home')">
          <Images />奶娃表情包</button
        ><button v-if="s.user?.daily" :class="{ on: s.tab === 'studio' }" @click="go('studio')">
          <WandSparkles />奶娃创意工坊
        </button>
      </nav>
      <div class="actions">
        <a
          aria-label="下载 Windows 客户端"
          class="client"
          v-if="!desk"
          href="/download/OnlyNaiwas-1.1.0-x64.exe"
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
    连接暂时中断，请重新连接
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
              role.replace("奶蛙", "奶娃").replace("本体", "")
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
      <div class="row formats">
        <button
          v-for="(n, k) in s.facets.fmt"
          :class="{ chosen: f.fmt === String(k) }"
          @click="filter('fmt', String(k))"
        >
          {{ k }}
        </button>
        <button v-if="filtered" @click="reset()" class="text"><X />清空</button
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
            v-if="s.user" title="收藏"
            :class="{ red: liked(x.id) }"
            @click="favorite(x)"
          >
            <Heart />
          </button>
        </div>
        <button v-if="s.user?.daily && x.fmt === '静态图'" class="make" title="进入工坊" @click="chooseTool(x)">
          <WandSparkles />
        </button>
      </article>
    </div>
    <div class="empty" v-if="!photos.length && !busy && s.ready">
      <img :src="art('pink-crying')" />没找到匹配的表情
      <button class="btn" @click="reset()">清空筛选</button>
    </div>
    <button
      class="btn center"
      v-if="photos.length < total"
      :disabled="busy"
      @click="search(true)"
    >
      {{ busy ? "正在加载" : "再来一批" }}<ChevronDown />
    </button>
  </main>
  <Studio
    v-if="s.user?.daily" v-show="s.tab === 'studio'"
    ref="studio"
    @library="go('me')"
  />
  <main class="wrap profile" v-if="s.tab === 'me' && s.user">
    <div class="row">
      <img class="big" :src="thumb(s.user.avatar)" />
      <div>
        <h1>{{ s.user.nick }}</h1>
        <small>{{ s.user.name }} · {{ s.role === 'admin' ? '管理员' : s.user.daily ? '获授权用户' : '未开通创作权限' }}</small>
      </div>
      <button class="btn push" @click="enter('logout')"><LogOut />退出</button>
    </div>
    <div class="row tabs">
      <button
        v-for="t in [...(s.role === 'admin' ? ['管理中心'] : []), '作品', '收藏', '创作历史', '账号管理']"
        :class="{ active: t === sub }"
        @click="sub = t"
      >
        {{ t }}</button
      ><button title="刷新" @click="reload"><RefreshCw /></button>
    </div>
    <AdminPanel v-if="s.role === 'admin' && sub === '管理中心'" @changed="search()" />
    <div class="grid" v-if="sub === '收藏'">
      <article v-for="x in s.favs" class="card">
        <button @click="show(x, s.favs)"><img :src="thumb(x.id)" /></button>
        <div class="row">
          <button v-if="s.user?.daily && x.fmt === '静态图'" @click="chooseTool(x)">进入工坊</button
          ><button v-else @click="download(x.id, x.ext)"><Download />下载</button
          ><button class="red push" @click="favorite(x)"><Heart /></button>
        </div>
      </article>
    </div>
    <div class="grid" v-if="sub === '作品'">
      <article class="card" v-for="x in s.works">
        <button @click="previewWork(x)">
          <img :src="thumb(x.out || x.doc.frames[0].id)" /></button
        ><strong>{{ x.title }}</strong
        ><small
          >{{ x.out ? x.fmt.toUpperCase() : "草稿" }} · {{ stamp(x.ts) }}</small
        >
        <div class="row">
          <button class="btn" @click="previewWork(x)"><Eye />预览</button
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
        <button :disabled="!s.user.daily" @click="job(x)">
          {{
            x.params.mode === "h3"
              ? "图片动起来 · " + x.params.prompt.slice(0, 18)
              : s.modes?.[x.params.mode]?.label || x.params.mode.toUpperCase()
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
        <button @click="previewWork(x)">{{ x.title }} <ArrowRight /></button
        ><small
          >{{ stamp(x.ts) }} · {{ workLog(x.doc.log) }} →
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
  <dialog
    v-if="choice"
    ref="picker"
    class="tool-picker"
    aria-labelledby="tool-title"
    @close="choice = null"
    @click.self="picker.close()"
  >
    <section>
      <button class="cross" aria-label="关闭" @click="picker.close()"><X /></button>
      <div class="chosen-photo">
        <img :src="thumb(choice.id)" :alt="choice.title" />
        <div>
          <h2 id="tool-title">想用这张图做什么？</h2>
          <small>{{ choice.title }}</small>
        </div>
      </div>
      <button
        v-for="item in destinations"
        :key="item.tool"
        class="tool-choice"
        :aria-label="item.label"
        @click="startWithPhoto(item.tool)"
      >
        <span class="choice-icon"><component :is="item.icon" /></span>
        <span><strong>{{ item.label }}</strong><small>{{ item.hint }}</small></span>
        <ChevronRight />
      </button>
    </section>
  </dialog>
  <dialog ref="workDialog" class="pop work-preview" aria-label="作品预览"
    @click.self="workDialog?.close()" @close="work = null">
    <section v-if="work">
      <button class="cross" aria-label="关闭预览" @click="workDialog?.close()"><X /></button>
      <h2>{{ work.title }}</h2>
      <img v-if="work.out" class="full" :src="url(work.out)" :alt="work.title" />
      <template v-else>
        <small>{{ previewIssue || "草稿 · 首帧预览" }}</small>
        <canvas v-show="!previewIssue" ref="draftCanvas" class="full" />
      </template>
      <button v-if="work.out" class="primary" @click="download(work.out, work.fmt)">
        <Download />下载 {{ work.fmt.toUpperCase() }}
      </button>
    </section>
  </dialog>
  <div class="veil" v-if="modal" v-show="!choice" @click.self="close">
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
          <button v-if="s.user?.daily && modal.fmt === '静态图'" class="primary" @click="chooseTool(modal)">
            <WandSparkles />进入工坊</button
          ><button class="btn" @click="download(modal.id, modal.ext)">
            <Download />下载原图</button
          ><button v-if="s.user" :class="{ red: liked(modal.id) }" @click="favorite(modal)">
            <Heart /></button
          ><button
            v-if="desk && !modal.ms"
            @click="download(modal.id, modal.ext, true)"
          >
            <Copy />
          </button>
        </div>
        <small v-if="modal.author || modal.license">{{ [modal.author, modal.license].filter(Boolean).join(" · ") }}</small>
      </div>
    </div>
  </div>
  <div class="veil" v-if="s.login" @click.self="close">
    <form
      class="pop signin"
      @submit.prevent="s.login === 'server' ? changeServer() : enter()"
    >
      <button type="button" class="cross" @click="close"><X /></button>
      <template v-if="s.login === 'server'"
        ><h2>服务器地址</h2>
        <input v-model="server" required aria-label="服务器地址" />
        <small v-if="err">{{ err }}</small>
        <button type="button" @click="server = 'https://47.98.170.34'; err = ''">恢复杭州云服务器地址</button>
        <button class="primary">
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
          :minlength="s.login === 'register' ? 8 : 1"
          :placeholder="s.login === 'register' ? '密码，至少 8 位' : '密码'"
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
  <Guide :page="guidePage" @action="guideAction" />
  <div class="toast" v-if="s.notice">
    <img
      v-if="s.ready"
      :src="art(s.notice.includes('收藏') ? 'mouse' : 'bean')"
    />{{ s.notice }}
  </div>
</template>
