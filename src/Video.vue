<script setup lang="ts">
import PolishOptions from "./PolishOptions.vue";
import ReferenceImages from "./ReferenceImages.vue";
import PromptReview from "./PromptReview.vue";
import CropPreview from "./CropPreview.vue";
import { Pause, Play, StepForward, StepBack, Upload, Download, RefreshCw, X, Scissors } from "lucide-vue-next";
import { state as s, download, size, url, stamp } from "./state";
import { VideoController } from "./VideoController";

const {
  base, character, a, b, active, quote, busy, clock, find, result, zoom,
  speed, tick, playing, flow, consent, references, addingRefs, polishScope,
  usePolish, scope, transfer, label, p, paid, output, videoJobs, versions,
  info, stampInfo, poster, master, duration, fullPlayer, fullVideo,
  movieStyle, clear, startWithPhoto, previewResult, stop, position, seek,
  setBound, play, sync, ready, focusPoint, pick, submit, pay, poll, restore,
  selectResult, failed, recover, locate, selectMode
} = new VideoController();
defineExpose({ clear, restore, startWithPhoto, selectMode });
</script>
<template>
  <div class="videoGrid">
    <section class="box videos">
      <div class="row">
        <h2 class="step">
          <i>1</i>{{ transfer ? "选择动作视频" : "选择原视频" }}
        </h2>
        <label class="btn push"
          ><Upload />{{ base ? "更换视频" : "上传视频"
          }}<input
            id="clip-upload"
            :disabled="addingRefs || !!busy"
            type="file"
            hidden
            accept="video/mp4,video/webm,video/quicktime"
            @change="pick($event, true)" /></label
        ><small>MP4 / MOV / WebM · 最大 100 MiB</small>
      </div>
      <div v-if="base?.ms" class="row">
        <img class="poster" v-if="poster" :src="poster" /><small>{{
          stampInfo(base)
        }}</small>
      </div>
      <div class="movies" :class="{ split: !!output }" v-if="base">
        <div @click="focusPoint">
          <video ref="a" :key="base.id" :src="url(base.id)" :style="movieStyle"
            playsinline muted @error="failed" @loadeddata="ready" @ended="sync" @timeupdate="sync" />
          <span>原片</span>
        </div>
        <div v-if="output" @click="focusPoint">
          <video ref="b" :key="output.result" :src="url(output.result)" :style="movieStyle"
            playsinline muted @error="failed" @loadeddata="ready" @ended="sync" @timeupdate="sync" />
          <span>结果</span>
        </div>
      </div>
      <label v-else for="clip-upload" class="empty clip-pick">
        <Scissors /><b>{{
          transfer ? "上传一段想模仿的动作" : "上传一段想换人的视频"
        }}</b>
        <span>{{
          transfer
            ? "尽量选全身入镜、动作清楚的片段"
            : "尽量选单人出镜、脸部清楚的片段"
        }}</span>
      </label>
      <template v-if="base">
        <div class="row controls">
          <button
            title="上一帧"
            @click="seek(Math.max(0, tick - 1 / (info.fps || 24)))"
          >
            <StepBack /></button
          ><button :aria-label="playing ? '暂停' : '播放'" @click="play"><Pause v-if="playing" /><Play v-else /></button
          ><button
            title="下一帧"
            @click="seek(Math.min(duration, tick + 1 / (info.fps || 24)))"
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
          <button v-if="output" class="primary push" @click="previewResult">
            <Play />播放结果
          </button>
        </div>
        <div class="row">
          {{ tick.toFixed(2) }} s<input
            aria-label="播放位置"
            type="range"
            min="0"
            :max="duration"
            step=".01"
            :value="tick"
            @input="seek(+($event.target as any).value)"
          />
        </div>
        <div class="row" v-for="k in ['start', 'end']">
          {{ k === "start" ? "起点" : "终点"
          }}<input
            type="range"
            :max="duration"
            min="0"
            step=".01"
            :aria-label="k === 'start' ? '片段起点' : '片段终点'"
            :value="p[k]"
            @input="setBound(k, $event)"
          /><input
            class="short"
            type="number"
            min="0"
            step=".01"
            :max="duration"
            :aria-label="k === 'start' ? '起点秒数' : '终点秒数'"
            :value="p[k]"
            @change="setBound(k, $event)"
          />
        </div>
        <div class="row">
          <small
            >已选 {{ (p.end - p.start).toFixed(2) }} 秒 ·
            {{ result ? "结果" : "原片" }}</small
          ><button class="btn" v-if="output" @click="selectResult">
            {{ result ? "切回原片" : "截取结果" }}</button
          >
        </div>
        <CropPreview v-model="p.crop" :video="master" :playing="playing" :result="result"
          :visible="s.tab === 'studio' && ['视频换角色','动作跟拍'].includes(s.tool)" @play="play" />
      </template>
      <div class="job" v-if="active">
        <b
          >{{ s.modes?.[active.params.mode]?.label || active.params.mode.toUpperCase() }} ·
          {{ active.state }}</b
        ><small>请求号 {{ active.id }}<br />{{ active.remote || "" }}</small
        ><small v-if="!['完成', '失败'].includes(active.state)"
          >已等待
          {{ Math.max(0, Math.floor(clock - active.created)) }} 秒</small
        >
        <template v-if="s.modes?.[active.params.mode]"
          ><small
            >最近查询 {{ stamp(active.last) }}</small
          ><small v-if="active.state === '取回视频'"
            >视频已生成，正在取回原文件。</small
          >
        </template>
        <details v-if="active.usedPolish">
          <summary>采用的润色稿</summary>
          <p>{{ active.suggestion.prompt }}</p>
        </details>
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
            >
          </div>
        </template>
      </div>
    </section>
    <aside class="box props">
      <template v-if="paid">
        <h2 class="step">
          <i>2</i>{{ transfer ? "谁来跟着动？" : "换成谁？" }}
        </h2>
        <label class="role-pick">
          <img v-if="character" :src="url(character.id)" alt="角色图" />
          <span><Upload />{{ character ? "更换角色图" : "上传角色图片" }}</span>
          <small>PNG、JPG、WebP · 最大 20 MiB</small>
          <input
            hidden
            type="file"
            accept="image/png,image/jpeg,image/webp"
            :disabled="addingRefs || !!busy"
            @change="pick($event, false)"
          />
        </label>
        <ReferenceImages v-if="character && s.motion?.maxReferences"
          :key="character.id" :primary="character.id" :disabled="!!busy"
          v-model="references" v-model:uploading="addingRefs" />
        <b>{{
          transfer
            ? "让图片里的角色跟着视频做动作"
            : "替换视频主角，尽量保留原场景"
        }}</b>
        <small
          >{{
            transfer
              ? "保留图片中的外形、画风和环境，动作和表情跟随原片。"
              : "参考视频中的镜头、动作和背景，角色外观取自图片。"
          }}
          多人或遮挡可能影响结果。</small
        >
        <label class="direction"
          >{{ transfer ? "动作要求" : "换人要求" }}<small> · 可选</small>
          <textarea
            v-model="p.prompt"
            rows="3"
            maxlength="800"
            :placeholder="
              transfer
                ? '例如，跟着视频里的舞步跳，保留图片背景'
                : '例如，只替换左边穿白衣的人，保留其他人和背景'
            "
          />
        </label>
        <small
          >选取 4–15 秒的视频片段，输出分辨率为 768P。</small
        >
        <PolishOptions v-if="s.configured?.AGDR" v-model="polishScope" video :disabled="!!busy" :count="references.length" />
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
      <button class="primary" @click="submit" :disabled="!base || !!busy || addingRefs">
        {{
          busy ||
          (paid
            ? scope === "off" ? "核对生成内容" : scope === "timeline" ? "按原片润色并预览" : "润色并预览指令"
            : "本地编码")
        }}
      </button>
      <select v-model="p.mode" aria-label="输出方式">
        <option :value="flow" :disabled="result">
          {{ label }}
        </option>
        <option value="gif">仅截取动图</option>
        <option value="mp4">裁剪 MP4</option>
      </select>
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
        {{ s.modes?.[x.params.mode]?.label || x.params.mode.toUpperCase() }} · {{ x.state }} ·
        {{ stamp(x.ts) }}
      </button>
    </aside>
    <dialog v-if="output" ref="fullPlayer" class="pop result-player" aria-label="播放生成结果"
      @click.self="fullPlayer?.close()" @close="fullVideo?.pause()">
      <div class="row">
        <strong>生成结果</strong>
        <button class="push" aria-label="关闭播放" @click="fullPlayer?.close()"><X /></button>
      </div>
      <video ref="fullVideo" controls playsinline preload="none" :src="url(output.result)" @error="failed" />
    </dialog>
    <div class="veil" v-if="quote">
      <div class="pop signin video-confirm">
        <button class="cross" @click="quote = null"><X /></button>
        <h2>确认{{ label }}</h2>
        <div class="row">
          <img class="poster" :src="url(quote.params.character)" /><video
            style="max-height: 126px"
            controls
            :src="url(quote.params.clip)"
          ></video>
        </div>
        <p>
          使用角色图片和 {{
            quote.params.clipSeconds
          }}
          秒视频片段，生成 {{ quote.params.seconds }} 秒视频
          · {{ quote.params.aspect_ratio }} · 768P
        </p>
        <PromptReview :quote="quote" v-model="usePolish" :disabled="!!busy"
          @update:model-value="consent = false" />
        <label
          ><input type="checkbox" v-model="consent" />
          我有权使用以上素材，同意将素材和指令发送给外部生成服务。</label
        >
        <button class="primary" @click="pay" :disabled="!!busy || !consent">
          确认生成
        </button>
        <button :disabled="!!busy" @click="quote = null">取消</button>
      </div>
    </div>
  </div>
</template>
<style scoped>
.result-player { position: fixed; inset: 0; margin: auto; padding: 16px; max-width: 94vw; }
.result-player::backdrop { background: #181612c9; }
.result-player video { display: block; width: 100%; max-height: 72dvh; margin-top: 12px; border-radius: 12px; background: #111; }
.controls .primary { padding: 7px 12px; font-size: 14px; }
.step {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 19px;
}
.step i,
.clip-pick > svg {
  font: 800 16px/1 sans-serif;
  background: var(--sun);
  display: grid;
  place-items: center;
  border: 1.6px solid var(--ink);
  box-shadow: 2px 2px var(--ink);
  width: 30px;
  height: 30px;
  border-radius: 11px;
  transform: rotate(-6deg);
}
.clip-pick {
  height: clamp(245px, 46vh, 530px);
  cursor: pointer;
  border-radius: 16px;
  background:
    radial-gradient(#dcd4c6 0.88px, transparent 1px) 0 0/16px 16px,
    #f8f6ed;
}
.clip-pick > svg {
  width: 60px;
  height: 60px;
  border-radius: 17px;
  padding: 13px;
  margin-bottom: 6px;
}
.clip-pick b {
  font-size: 17px;
}
.role-pick {
  border: 1.5px dashed #c4b896;
  border-radius: 15px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  cursor: pointer;
  padding: 18px;
  background: var(--cream);
}
.role-pick img {
  max-height: 160px;
}
.role-pick span {
  font-weight: 700;
  display: flex;
  align-items: center;
  gap: 7px;
}
.role-pick:hover,
.clip-pick:hover {
  background-color: #fff5c7;
}
.videos .row > label.btn {
  padding: 9px 13px;
}
.props label.direction {
  display: block;
  font-weight: 700;
}
.direction textarea {
  display: block;
  width: 100%;
  font-weight: 400;
  margin-top: 8px;
}
.video-confirm {
  max-width: 490px;
  text-align: left;
}
.video-confirm video,
.video-confirm .poster {
  width: 45%;
  max-width: 45%;
  height: 116px;
}
@media (max-width: 540px) {
  .step {
    font-size: 16px;
  }
  .clip-pick {
    height: 215px;
  }
}
</style>
