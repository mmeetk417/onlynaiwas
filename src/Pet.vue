<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch } from "vue";
import { parseGIF, decompressFrame } from "gifuct-js";
import { MessageCircleMore } from "lucide-vue-next";
import gif from "./assets/pet.gif";

const props = defineProps<{ phase: "idle" | "thinking" | "answered" }>();

class PetPlayer {
  readonly canvas = ref<HTMLCanvasElement>();
  readonly loaded = ref(false);
  private timer: number;
  private play: () => void;

  constructor() {
    onMounted(async () => {
      try {
        const file = parseGIF(await (await fetch(gif)).arrayBuffer());
        const frames = file.frames.filter(f => "image" in f);
        const ctx = this.canvas.value?.getContext("2d");
        if (!ctx) return;
        // All 51 frames of pet.gif are opaque full frames. Decode only as needed.
        const paint = (i: number) => {
          const frame = decompressFrame(frames[i], file.gct, true);
          const data = ctx.createImageData(frame.dims.width, frame.dims.height);
          data.data.set(frame.patch);
          ctx.putImageData(data, 0, 0);
          ctx.canvas.dataset.frame = String(i);
          // 41 is the blink before the eyes open. Loop the pensive poses only.
          if (props.phase === "thinking")
            this.timer = window.setTimeout(() => paint(i === 40 ? 16 : i + 1), frame.delay);
          else if (props.phase === "answered" && i < frames.length - 1)
            this.timer = window.setTimeout(() => paint(i + 1), frame.delay);
        };
        this.play = () => {
          clearTimeout(this.timer);
          paint(props.phase === "answered" ? 41 : 0);
        };
        this.play();
        this.loaded.value = true;
      } catch {
        // Keep the chat launcher usable even if the asset failed to load.
        this.loaded.value = false;
      }
    });
    watch(() => props.phase, () => this.play?.());
    onUnmounted(() => clearTimeout(this.timer));
  }
}

const {
  canvas, loaded
} = new PetPlayer();
</script>
<template>
  <canvas v-show="loaded" ref="canvas" width="224" height="196" aria-hidden="true" />
  <MessageCircleMore v-if="!loaded" />
</template>
<style scoped>
canvas { width: 100%; height: 100%; object-fit: cover; border-radius: 50%; }
</style>
