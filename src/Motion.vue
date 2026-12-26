<script setup lang="ts">
import PolishOptions from "./PolishOptions.vue";
import ReferenceImages from "./ReferenceImages.vue";
import PromptReview from "./PromptReview.vue";
import { Upload, Download, Images, X, WandSparkles, RefreshCw, Check, ImagePlus as ImagePlusIcon, Shuffle } from "lucide-vue-next";
import { state as s, thumb, url, download, size, stamp } from "./state";
import { MotionController } from "./MotionController";

const props = defineProps<{ visible: boolean }>();

const {
  source, title, prompt, seconds, choices, task, quote, rights, working,
  issue, showOriginal, references, addingRefs, polishScope, usePolish, scope,
  input, textBox, preview, clock, examples, recent, result, output, pending,
  locked, shuffle, reset, pick, chooseFile, gallery, restore, generate, pay,
  resume, save, applyDraft
} = new MotionController(props);
defineExpose({ reset, restore, pick, applyDraft });
</script>
<template>
  <div class="motion">
    <section class="box motion-pic">
      <div class="row">
        <h2><i>1</i>选择主图</h2>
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
      <ReferenceImages v-if="source && s.motion?.maxReferences"
        :key="source" :primary="source" :disabled="locked"
        v-model="references" v-model:uploading="addingRefs" />
      <div v-if="result" class="row downloads">
        <button class="primary" @click="download(result, 'gif')">
          <Download />下载 GIF
        </button>
        <button class="btn" @click="save" :disabled="locked">保存作品</button>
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
        >根据图片和描述生成视频，自动转为循环 GIF。</small
      >
      <PolishOptions v-if="s.configured?.AGDR" v-model="polishScope" :disabled="locked" :count="references.length" />
      <button class="primary generate" :disabled="locked" @click="generate">
        <WandSparkles />{{
          working ||
          (pending
            ? task.state + "…"
            : !source
              ? "先选一张图片"
              : scope === "off" ? "核对生成内容" : "润色并预览指令")
        }}
      </button>
      <p role="alert" v-if="issue && !quote">{{ issue }}</p>
      <small
        v-else-if="
          !pending && !result && s.user && !s.user.daily
        "
        >当前账号未开通 AI 动作，请联系机主授权。</small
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
          <RefreshCw />{{ task.mp4 ? "重试转 GIF" : "继续查询" }}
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
          <p v-if="task.usedPolish">采用的润色稿 · {{ task.suggestion.prompt }}</p>
          <small
            >{{ task.params.prompt }}<br />请求号 {{ task.id }}<br />{{
              task.remote
            }}</small
          >
        </details>
      </div>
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
        <small
          >{{ quote.params.seconds }} 秒
          · {{ quote.params.resolution }} ·
          {{ quote.params.aspect_ratio }}，自动转 GIF</small
        >
        <PromptReview :quote="quote" v-model="usePolish" :disabled="!!working"
          @update:model-value="rights = false" />
        <label
          ><input type="checkbox" v-model="rights" />
          我有权使用以上图片，同意将全部图片和指令发送给外部生成服务。</label
        >
        <p role="alert" v-if="issue">{{ issue }}</p>
        <button class="primary" :disabled="!!working || !rights" @click="pay">
          <Check />{{ working || "确认生成" }}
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
.motion-task {
  display: flex;
  flex-direction: column;
  gap: 15px;
}
.motion .box {
  padding: clamp(16px, 1.6vw, 27px);
}
.motion h2,
.motion-pic b {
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
