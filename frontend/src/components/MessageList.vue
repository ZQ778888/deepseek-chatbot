<script setup>
import { nextTick, ref, watch } from 'vue'

import MessageItem from './MessageItem.vue'

const props = defineProps({
  messages: {
    type: Array,
    default: () => [],
  },
  loading: {
    type: Boolean,
    default: false,
  },
  emptyText: {
    type: String,
    default: '还没有消息，输入问题开始对话。',
  },
})

const scroller = ref(null)

function scrollToBottom() {
  const element = scroller.value
  if (element) element.scrollTop = element.scrollHeight
}

watch(
  () =>
    props.messages
      .map(
        (message) =>
          `${message.id}:${message.content?.length ?? 0}:${message.streaming ? 1 : 0}`,
      )
      .join('|'),
  async () => {
    await nextTick()
    scrollToBottom()
  },
  { immediate: true },
)
</script>

<template>
  <div
    ref="scroller"
    class="message-list"
    aria-live="polite"
    aria-label="消息记录"
  >
    <div v-if="!messages.length" class="message-empty">
      <div class="empty-illustration" aria-hidden="true">
        <svg viewBox="0 0 96 80" fill="none">
          <rect x="10" y="11" width="76" height="52" rx="17" fill="#edf2ff" stroke="#cbd8fa" />
          <path d="M31 63 27 73l15-10" fill="#edf2ff" stroke="#cbd8fa" stroke-linejoin="round" />
          <circle cx="35" cy="37" r="4" fill="#6687e8" />
          <circle cx="48" cy="37" r="4" fill="#6687e8" />
          <circle cx="61" cy="37" r="4" fill="#6687e8" />
          <path d="M70 10v11M64.5 15.5h11" stroke="#94abeb" stroke-width="2.4" stroke-linecap="round" />
        </svg>
      </div>
      <p v-if="loading" class="empty-title">正在加载消息…</p>
      <template v-else>
        <p class="empty-title">{{ emptyText }}</p>
        <p class="empty-hint">
          普通模式边生成边显示；开启 Agent 后可搜索网页并查看来源。
        </p>
      </template>
    </div>

    <TransitionGroup v-else name="bubble" tag="div" class="message-stack">
      <MessageItem
        v-for="message in messages"
        :key="message.id"
        :message="message"
      />
    </TransitionGroup>
  </div>
</template>

<style scoped>
.message-list {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 26px 30px 18px;
  background:
    linear-gradient(rgba(255, 255, 255, 0.84), rgba(255, 255, 255, 0.98)),
    radial-gradient(circle at 20% 0%, #eaf0ff, transparent 45%);
  scrollbar-width: thin;
  scrollbar-color: #d5dcec transparent;
}

.message-stack {
  display: flex;
  flex-direction: column;
  gap: 20px;
  max-width: 1000px;
  margin: 0 auto;
}

.message-empty {
  min-height: 100%;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 34px 20px;
  text-align: center;
}

.empty-illustration {
  width: 96px;
  height: 80px;
  margin-bottom: 14px;
  filter: drop-shadow(0 12px 18px rgba(49, 86, 217, 0.12));
}

.empty-illustration svg {
  width: 100%;
  height: 100%;
}

.empty-title {
  margin: 0;
  color: var(--ink-soft);
  font-family: var(--font-display);
  font-size: 20px;
  font-weight: 700;
  letter-spacing: -0.02em;
}

.empty-hint {
  max-width: 390px;
  margin: 8px 0 0;
  color: var(--ink-muted);
  font-size: 12.5px;
  line-height: 1.8;
}

.bubble-enter-active,
.bubble-leave-active {
  transition: opacity 180ms ease, transform 180ms ease;
}

.bubble-enter-from,
.bubble-leave-to {
  opacity: 0;
  transform: translateY(8px);
}

@media (max-width: 620px) {
  .message-list {
    padding: 18px 14px 12px;
  }
}
</style>
