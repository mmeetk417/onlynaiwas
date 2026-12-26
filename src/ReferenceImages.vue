<script setup lang="ts">
import { ref, computed, onUnmounted, watch } from "vue";
import { Images, Plus, X, Check, Search, ChevronLeft } from "lucide-vue-next";
import { state as s, upload, thumb } from "./state";

type CharacterTemplate = { name: string; views: string[] };
const props = defineProps<{ primary: string; disabled: boolean }>();
const ids = defineModel<string[]>({ required: true });
const uploading = defineModel<boolean>("uploading", { required: true });

class ReferencePicker {
  readonly angles = ["正面", "侧面", "背面"];
  readonly limit = computed(() => s.motion.maxReferences);
  readonly blocked = computed(() => props.disabled || uploading.value || ids.value.length >= this.limit.value);
  readonly fileInput = ref<HTMLInputElement>();
  readonly dialog = ref<HTMLDialogElement>();
  readonly query = ref("");
  readonly message = ref("");
  readonly templates = computed<CharacterTemplate[]>(() => s.templates || []);
  readonly filtered = computed(() => {
    const q = this.query.value.trim().replaceAll("奶娃", "奶蛙");
    return this.templates.value.filter(t => t.name.includes(q));
  });
  readonly active = ref<CharacterTemplate>();
  readonly draft = ref<string[]>([]);
  private readonly local = computed(() => ids.value.filter(id => !id.startsWith("ui-")));
  readonly capacity = computed(() => this.limit.value - this.local.value.length);
  readonly current = computed(() => this.templates.value.find(t => t.views.some(v => ids.value.includes(v))));
  readonly selectable = computed(() => this.active.value?.views.filter(v => v !== props.primary) || []);
  readonly allSelected = computed(() => this.draft.value.length === this.selectable.value.length);
  private version = 0;

  constructor() {
    onUnmounted(this.cancel);
    watch(() => props.primary, this.cancel);
  }

  readonly label = (id: string) => {
    const t = this.templates.value.find(t => t.views.includes(id));
    return t ? t.name + " · " + this.angles[t.views.indexOf(id)] : "";
  };

  readonly openTemplates = () => {
    this.message.value = this.query.value = "";
    this.active.value = undefined;
    this.dialog.value?.showModal();
  };

  readonly choose = (t: CharacterTemplate) => {
    this.active.value = t;
    this.draft.value = this.selectable.value.filter(v => ids.value.includes(v));
  };

  readonly toggle = (id: string) => {
    if (this.draft.value.includes(id)) this.draft.value = this.draft.value.filter(v => v !== id);
    else if (this.draft.value.length < this.capacity.value && id !== props.primary) this.draft.value.push(id);
  };

  readonly apply = () => {
    if (props.disabled || uploading.value || !this.draft.value.length || this.draft.value.length > this.capacity.value) return;
    ids.value = [...this.local.value, ...this.selectable.value.filter(v => this.draft.value.includes(v))];
    this.dialog.value?.close();
  };

  private readonly cancel = () => {
    this.version++;
    uploading.value = false;
    this.dialog.value?.close();
    this.message.value = "";
  };

  readonly addFiles = async (event: Event) => {
    const input = event.target as HTMLInputElement;
    const files = Array.from(input.files || []);
    input.value = "";
    if (!files.length || this.blocked.value) return;
    const token = ++this.version;
    uploading.value = true;
    this.message.value = "";
    const issues = new Set<string>();
    try {
      for (const file of files) {
        if (ids.value.length >= this.limit.value) {
          issues.add("已达到参考图上限，其余图片未添加。");
          break;
        }
        if (file.size > s.motion.maxBytes || !["image/jpeg","image/png","image/webp"].includes(file.type)) {
          issues.add("仅支持 20 MiB 以内的 JPG、PNG、WebP 静态图。");
          continue;
        }
        const item = await upload(file);
        if (token !== this.version) return;
        if (item.frames !== 1 || !["jpeg","png","webp"].includes(item.format)) {
          issues.add("请使用静态图片。");
        } else if (item.id === props.primary || ids.value.includes(item.id)) {
          issues.add("已跳过重复图片。");
        } else {
          ids.value = [...ids.value, item.id];
        }
      }
    } catch (error: any) {
      issues.add(error.message || "图片上传失败，请重试。");
    } finally {
      if (token === this.version) {
        this.message.value = [...issues].join(" ");
        uploading.value = false;
      }
    }
  };
}

const {
  angles, limit, blocked, fileInput, dialog, query, message, templates,
  filtered, active, draft, capacity, current, selectable, allSelected, label,
  openTemplates, choose, toggle, apply, addFiles
} = new ReferencePicker();
</script>

<template>
  <section class="references" aria-label="角色参考图">
    <div class="row">
      <strong>角色参考图</strong>
      <small>可选 · {{ ids.length }}/{{ limit }}</small>
    </div>
    <small>可选角色三视图，也可以上传同一造型的其他角度。</small>
    <div class="ref-strip" v-if="ids.length">
      <div v-for="(id, i) in ids" :key="id">
        <img :src="thumb(id)" :title="label(id)" :alt="label(id) || '参考图 ' + (i+1)" />
        <button :aria-label="'移除参考图 ' + (i+1)" :disabled="disabled || uploading" @click="ids = ids.filter(v => v !== id)"><X /></button>
      </div>
    </div>
    <div class="row">
      <input ref="fileInput" type="file" hidden multiple accept="image/png,image/jpeg,image/webp" @change="addFiles" />
      <button class="btn" :disabled="blocked" @click="fileInput?.click()">
        <Plus />{{ uploading ? "添加中…" : "本地上传" }}
      </button>
      <button class="btn" :disabled="disabled || uploading || !capacity" @click="openTemplates"><Images />从模板选</button>
    </div>
    <small v-if="message" role="status">{{ message }}</small>
    <dialog ref="dialog" aria-label="选择角色模板" @click.self="dialog?.close()">
      <div class="ref-panel">
        <div class="row">
          <button v-if="active" class="back" aria-label="返回角色列表" @click="active = undefined"><ChevronLeft /></button>
          <strong>{{ active ? active.name + " · 三视图" : "选择角色模板" }}</strong>
          <button class="push close" aria-label="关闭" @click="dialog?.close()"><X /></button>
        </div>
        <template v-if="!active">
          <label class="find-role">
            <Search />
            <input v-model="query" type="search" placeholder="搜索角色，如奶蛙、奶蛋" maxlength="32" aria-label="搜索角色模板" />
          </label>
          <div class="ref-roles">
            <button v-for="t in filtered" :key="t.views[0]" :aria-pressed="current === t" @click="choose(t)">
              <img :src="thumb(t.views[0])" alt="" loading="lazy" />
              {{ t.name }}
            </button>
            <small v-if="!filtered.length">{{ templates.length ? "没有找到这个角色，换个名字试试。" : "暂无可用的三视图模板。" }}</small>
          </div>
        </template>
        <template v-else>
          <div class="row">
            <small>选择参考角度，可多选</small>
            <button class="push select-all" :disabled="selectable.length > capacity"
              @click="draft = allSelected ? [] : [...selectable]">{{ allSelected ? "取消全选" : "全选三视图" }}</button>
          </div>
          <div class="ref-grid">
            <button v-for="(id, i) in active.views" :key="id" :aria-pressed="draft.includes(id)"
              :disabled="id === primary || (draft.length >= capacity && !draft.includes(id))"
              @click="toggle(id)">
              <img :src="thumb(id)" alt="" />
              <span class="mark"><Check v-if="draft.includes(id)" /></span>
              {{ angles[i] }}{{ id === primary ? "（主图）" : "" }}
            </button>
          </div>
          <small v-if="capacity < selectable.length">还可添加 {{ capacity }} 张，请单独勾选需要的角度。</small>
          <small v-if="current && current !== active">确认后将替换{{ current.name }}模板，保留本地上传的图片。</small>
          <div class="row">
            <small>已选 {{ draft.length }} 张</small>
            <button class="primary push" :disabled="!draft.length || disabled || uploading" @click="apply">完成</button>
          </div>
        </template>
      </div>
    </dialog>
  </section>
</template>

<style scoped>
.references, .ref-panel {display:grid; gap:10px}
.references {background:var(--cream);padding:13px;border:1px solid var(--line);border-radius:16px}
.references .btn {font-size:13px;padding:7px 11px;gap:5px}
.references .btn svg {width:16px}
.ref-strip {display:grid;grid-template-columns:repeat(auto-fill,minmax(52px,1fr));gap:9px}
.ref-strip div {position:relative;background:white;border:1px solid var(--line);border-radius:10px}
.ref-strip img {aspect-ratio:1;width:100%;border-radius:10px;object-fit:contain}
.ref-strip button {position:absolute;top:-5px;right:-5px;padding:3px;border-radius:12px;background:white;border:1px solid var(--ink)}
.ref-strip svg,.mark svg {width:14px;height:14px;display:block}
dialog {width:min(618px,94vw);max-width:94vw;max-height:90dvh;padding:0;border:2px solid var(--ink);border-radius:20px;background:var(--cream);color:inherit;box-shadow:var(--shadow)}
dialog::backdrop {background:#28231483;backdrop-filter:blur(4px)}
.ref-panel {padding:clamp(12px,3vw,22px);gap:14px}
.ref-panel strong {font-size:18px}
.close,.back {width:32px;height:32px;border:1px solid var(--line);border-radius:50%;background:white}
.find-role {position:relative}
.find-role svg {position:absolute;left:12px;top:50%;transform:translateY(-50%);color:var(--muted)}
.find-role input {width:100%;padding-left:40px}
.ref-roles,.ref-grid {display:grid;gap:10px}
.ref-roles {grid-template-columns:repeat(6,1fr);max-height:55dvh;overflow:auto;overscroll-behavior:contain;padding:3px}
.ref-roles small {grid-column:1/-1}
.ref-grid {grid-template-columns:repeat(3,1fr)}
.ref-roles button,.ref-grid button {position:relative;flex-direction:column;gap:6px;background:white;border:1px solid var(--line);border-radius:14px;padding:9px 4px;font-size:13px}
.ref-roles img,.ref-grid img {width:100%;object-fit:contain;aspect-ratio:1}
.ref-roles img {max-width:56px}
.ref-grid img {max-width:152px}
.ref-panel button:hover:not(:disabled),.ref-panel button[aria-pressed=true] {background:#fff3b8;border-color:var(--ink)}
.ref-panel button[aria-pressed=true] {box-shadow:inset 0 0 0 2px var(--sun)}
.mark {position:absolute;top:6px;right:6px;display:grid;place-items:center;width:20px;height:20px;border-radius:50%;border:1px solid var(--line);background:white}
[aria-pressed=true] .mark {background:var(--sun);border-color:var(--ink)}
.select-all {font-size:13px;text-decoration:underline;text-underline-offset:4px}
@media(max-width:560px){
  .ref-roles {grid-template-columns:repeat(4,1fr)}
  .ref-grid,.ref-roles {gap:7px}
  .ref-grid button {padding-top:22px}
  .ref-roles button {font-size:12px}
}
@media(max-width:390px){.ref-roles {grid-template-columns:repeat(3,1fr)}}
</style>
