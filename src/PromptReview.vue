<script setup lang="ts">
import { url } from "./state";
defineProps<{ quote: any; disabled: boolean }>();
const usePolish = defineModel<boolean>({ required: true });
</script>

<template>
  <div class="prompt-review">
    <template v-if="quote.params.reference_images?.length">
      <strong>角色参考图 · {{ quote.params.reference_images.length }} 张</strong>
      <div class="review-images">
        <img v-for="(id, i) in quote.params.reference_images" :key="id"
          :src="url(id)" :alt="'参考图 ' + (Number(i) + 1)" />
      </div>
    </template>
    <div v-if="quote.suggestion" class="row">
      <strong>{{ usePolish ? (quote.suggestion.frameCount ? "原片优先 · 补充提示" : "AI 润色稿") : "原始描述" }}</strong>
      <button type="button" class="tag" :disabled="disabled"
        @click="usePolish = !usePolish">
        {{ usePolish ? "改用原文" : "采用润色稿" }}
      </button>
    </div>
    <small v-if="quote.polishError" role="status">{{ quote.polishError }}</small>
    <small v-if="quote.originalMotion">未补充额外指令，将按原片和你的要求生成。</small>
    <p v-if="quote.suggestion || quote.params.prompt">{{
      usePolish ? quote.suggestion.prompt : quote.params.prompt || "仅使用基础指令"
    }}</p>
    <details :open="quote.params.mode !== 'h3' && !quote.suggestion">
      <summary>查看完整生成指令</summary>
      <p>{{ usePolish ? quote.suggestion.instruction : quote.instruction }}</p>
    </details>
  </div>
</template>

<style scoped>
.prompt-review {
  background: white;
  border-radius: 14px;
  padding: 12px;
  display: grid;
  gap: 8px;
  font-size: 14px;
  line-height: 1.55;
  overflow-wrap: anywhere;
}
.prompt-review p { white-space: pre-wrap; margin: 0; }
.prompt-review summary { cursor: pointer; font-size: 13px; }
.prompt-review small { color: #903510; }
.review-images { display: flex; flex-wrap: wrap; gap: 6px; }
.review-images img { width: 58px; height: 58px; border: 1px solid var(--line); border-radius: 10px; }
</style>
