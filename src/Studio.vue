<script setup lang="ts">
import { computed, nextTick, ref } from "vue";
import { FolderOpen } from "lucide-vue-next";
import { state as s } from "./state";
import { clearImages } from "./canvas";
import Video from "./Video.vue";
import Motion from "./Motion.vue";

const emit = defineEmits(["library"]);

class StudioController {
  readonly tools = {
    "GIF 制作": "图片动起来",
    视频换角色: "视频换人",
    动作跟拍: "动作跟拍",
  };
  readonly single = computed(() => s.tool === "GIF 制作");
  readonly motion = ref<InstanceType<typeof Motion>>();
  readonly video = ref<InstanceType<typeof Video>>();

  readonly chooseMode = (tool: string) => {
    s.tool = tool;
  };

  readonly clear = () => {
    clearImages();
    this.video.value?.clear();
    this.motion.value?.reset();
  };

  readonly job = (x: any) => {
    if (x.params.mode === "h3") {
      this.chooseMode("GIF 制作");
      this.motion.value?.restore(x);
      return;
    }
    this.chooseMode(x.params.mode === "transfer" ? "动作跟拍" : "视频换角色");
    nextTick(() => this.video.value?.restore(x));
  };

  readonly startWithPhoto = (x: any, tool: string) => {
    this.chooseMode(tool);
    if (this.single.value) {
      this.motion.value?.reset();
      this.motion.value?.pick(x.id, x.title);
    } else {
      this.video.value?.startWithPhoto(x);
    }
  };

  readonly openFromGuide = async (tool: string, draft?: string, trim?: "gif" | "mp4") => {
    this.chooseMode(tool);
    await nextTick();
    if (draft) this.motion.value?.applyDraft(draft);
    if (!this.single.value) this.video.value?.selectMode(trim);
  };
}

const {
  tools, single, motion, video, chooseMode, clear, job, startWithPhoto,
  openFromGuide
} = new StudioController();
defineExpose({ clear, job, chooseMode, startWithPhoto, openFromGuide });
</script>
<template>
  <main class="wrap workshop">
    <div class="toolhead row">
      <h1>奶娃创意工坊</h1>
      <div class="row tabs">
        <button
          v-for="(label, v) in tools"
          :key="v"
          :class="{ active: s.tool === v }"
          @click="chooseMode(v)"
        >
          {{ label }}
        </button>
      </div>
      <button class="btn push" @click="emit('library')">
        <FolderOpen />作品库
      </button>
    </div>
    <Video v-show="!single" ref="video" />
    <Motion v-show="single" :visible="single && s.tab === 'studio'" ref="motion" />
  </main>
</template>
