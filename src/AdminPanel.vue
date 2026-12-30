<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { api, notify, reload, thumb } from "./state";

const emit = defineEmits(["changed"]);
type Member = { name: string; nick: string; enabled: boolean };
type Asset = { id: string; title: string; public: boolean };
const users = ref<Member[]>([]), assets = ref<Asset[]>([]);
const query = ref(""), name = ref(""), hidden = ref(false), busy = ref(false);
const count = ref(0), offset = ref(0);
const filtered = computed(() => users.value.filter(u =>
  (u.name + " " + u.nick).toLowerCase().includes(name.value.trim().toLowerCase())
));

async function perform(task: () => Promise<void>) {
  if (busy.value) return;
  busy.value = true;
  try { await task(); }
  catch (e: any) { notify(e.message); }
  finally { busy.value = false; }
}

async function load(skip = 0) {
  const p = new URLSearchParams({ q: query.value, hidden: String(hidden.value), skip: String(skip) });
  const page = await api("admin/gallery?" + p);
  if (skip && !page.list.length) return load(0);
  offset.value = skip;
  count.value = page.count;
  assets.value = page.list;
}

function refresh() {
  return perform(async () => {
    users.value = await api("admin/users");
    await load();
  });
}
onMounted(refresh);

function access(u: Member) {
  const label = u.enabled ? "撤销创作权限" : "授予创作权限";
  if (!confirm("确定为账号 " + u.name + " " + label + "？")) return;
  perform(async () => {
    const result = await api("admin/access", { name: u.name, enabled: !u.enabled });
    u.enabled = result.enabled;
    notify(label + "成功");
  });
}

function publish(x: Asset) {
  const label = x.public ? "下架" : "上架";
  if (!confirm("确定" + label + "《" + x.title + "》？")) return;
  perform(async () => {
    await api("admin/gallery/" + encodeURIComponent(x.id), { public: !x.public });
    notify("已" + label);
    emit("changed");
    await load(offset.value);
    await reload();
  });
}
</script>
<template>
  <section class="manage">
    <div class="row">
      <h2>创作权限</h2>
      <input v-model="name" placeholder="搜索账号或昵称" />
      <button class="btn" :disabled="busy" @click="refresh">刷新列表</button>
    </div>
    <div class="people">
      <div class="row" v-for="u in filtered" :key="u.name">
        <b>{{ u.name }}</b><small>{{ u.nick }}</small>
        <button class="btn push" :disabled="busy" @click="access(u)">
          {{ u.enabled ? "撤销创作权限" : "授予创作权限" }}
        </button>
      </div>
      <p v-if="!filtered.length && !busy">没有匹配的账号</p>
    </div>
    <form class="row" @submit.prevent="perform(() => load())">
      <h2>图库管理</h2>
      <input v-model="query" maxlength="180" placeholder="搜索标题、标签或编号" />
      <label><input type="checkbox" v-model="hidden" :disabled="busy" @change="perform(() => load())" /> 只看已下架</label>
      <button class="primary" :disabled="busy">搜索</button>
    </form>
    <div class="row">
      共 {{ count }} 张
      <button class="btn" :disabled="busy || !offset" @click="perform(() => load(offset - 24))">上一页</button>
      {{ offset / 24 + 1 }} / {{ Math.max(1, Math.ceil(count / 24)) }}
      <button class="btn" :disabled="busy || offset + 24 >= count" @click="perform(() => load(offset + 24))">下一页</button>
    </div>
    <div class="grid">
      <article class="card" v-for="x in assets" :key="x.id">
        <img v-if="x.public" loading="lazy" :src="thumb(x.id)" :alt="x.title" />
        <small v-else>已下架</small>
        <strong>{{ x.title }}</strong><small>{{ x.id }}</small>
        <button class="btn" :disabled="busy" @click="publish(x)">{{ x.public ? "下架" : "重新上架" }}</button>
      </article>
    </div>
  </section>
</template>
<style scoped>
.manage .row { flex-wrap: wrap; margin: 12px 0; gap: 12px; overflow-wrap: anywhere }
.manage input:not([type=checkbox]) { padding: 10px 14px; border: 1px solid #e3dcd1; border-radius: 14px; max-width: 100% }
.people { max-height: 280px; overflow-y: auto; padding: 0 12px; }
.manage img { width: 100%; height: 110px; object-fit: contain }
.manage label { display: flex; align-items: center; gap: 6px }
.manage input[type=checkbox] { width: auto }
.manage .card { overflow-wrap: anywhere }
</style>
