<script setup lang="ts">
import { Sparkles } from "lucide-vue-next";
defineProps<{ video?: boolean; disabled: boolean; count: number }>();
const scope = defineModel<string>({ required: true });
</script>

<template>
  <div class="polish-options">
    <label>
      <Sparkles :size="16" />提示词润色
      <select v-model="scope" :disabled="disabled" aria-label="提示词润色">
        <option v-if="video" value="timeline">原片优先</option>
        <option value="visual">{{ video ? "快速润色（3 帧）" : "结合素材" }}</option>
        <option value="text">仅用文字</option>
        <option value="off">关闭</option>
      </select>
    </label>
    <small v-if="video && scope === 'timeline'">动作、节奏和停顿跟随原片。只补充人物和表情细节，保留你的原话。</small>
    <small v-if="scope !== 'off'">
      <template v-if="scope === 'text'">仅发送文字给外部润色服务。确认生成时仍会使用所选素材。</template>
      <template v-else>点击润色即确认有权向外部服务发送描述和主图缩略图<template v-if="count">、{{ count }} 张参考图缩略图</template><template v-if="video">、所选片段的{{ scope === 'timeline' ? '截图（最多 18 张）' : '三张截图' }}。润色不传音频或完整视频</template>。</template>
    </small>
    <small v-else>跳过润色，直接使用原文。</small>
  </div>
</template>

<style scoped>
.polish-options {
  background: #fff7d8;
  padding: 10px 12px;
  border-radius: 14px;
  display: grid;
  gap: 6px;
}
.polish-options label {
  display: flex;
  align-items: center;
  gap: 5px;
  font-weight: 700;
  flex-wrap: wrap;
}
.polish-options select {
  width: auto;
  margin-left: auto;
  padding: 5px 8px;
  font-size: 13px;
}
.polish-options small { line-height: 1.5; }
</style>
