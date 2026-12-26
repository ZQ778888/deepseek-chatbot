<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import AgentSteps from '../components/AgentSteps.vue'
import MessageInput from '../components/MessageInput.vue'
import MessageList from '../components/MessageList.vue'
import SessionList from '../components/SessionList.vue'
import { useChatStore } from '../stores/chat'

const store = useChatStore()
const route = useRoute()
const router = useRouter()

const draft = ref('')
const keyword = ref('')
const agentMode = ref(false)

const inputDisabled = computed(() => store.loading || store.streaming)
const hasAgentDetails = computed(
  () => store.steps.length > 0 || store.sources.length > 0,
)
const waitingForReply = computed(() => {
  if (!store.loading || store.streaming || !store.messages.length) return false
  return store.messages[store.messages.length - 1].role === 'user'
})
const emptyText = computed(() =>
  keyword.value.trim()
    ? '当前会话没有匹配的消息。'
    : '还没有消息，输入问题开始对话。',
)
const heading = computed(() => {
  if (!store.activeId || store.isDraft) return '新会话'
  const id = store.activeId
  return id.length > 16 ? `会话 ${id.slice(0, 8)}…` : `会话 ${id}`
})

async function syncFromRoute(rawId) {
  const sessionId = typeof rawId === 'string' ? rawId : ''
  keyword.value = ''
  if (!sessionId) {
    if (store.activeId !== null || store.messages.length || store.isDraft) {
      store.resetConversation()
    }
    return
  }
  if (
    store.activeId === sessionId &&
    (store.isDraft || store.messages.length > 0)
  ) {
    return
  }
  await store.loadMessages(sessionId)
}

watch(
  () => route.params.sessionId,
  (sessionId) => {
    if (route.name === 'chat') void syncFromRoute(sessionId)
  },
  { immediate: true },
)

onMounted(() => {
  void store.loadSessions()
})

async function handleCreate() {
  draft.value = ''
  keyword.value = ''
  const id = store.createSession()
  await router.push({ name: 'chat', params: { sessionId: id } })
}

async function handleSelect(sessionId) {
  draft.value = ''
  keyword.value = ''
  if (route.params.sessionId === sessionId) {
    await store.loadMessages(sessionId)
    return
  }
  await router.push({ name: 'chat', params: { sessionId } })
}

async function handleDelete(sessionId) {
  if (!window.confirm('确定删除这个会话及全部消息吗？此操作无法撤销。')) return
  const wasActive =
    store.activeId === sessionId || route.params.sessionId === sessionId
  const ok = await store.removeSession(sessionId)
  if (ok && wasActive) {
    draft.value = ''
    keyword.value = ''
    await router.push({ name: 'chat' })
  }
}

async function handleSend(text) {
  if (!text || inputDisabled.value) return
  draft.value = ''
  keyword.value = ''
  await store.send(text, { useAgent: agentMode.value })
  const sessionId = store.activeId
  if (
    sessionId &&
    route.params.sessionId !== sessionId &&
    store.messages.length > 0
  ) {
    await router.push({ name: 'chat', params: { sessionId } })
  }
}

async function handleSearch() {
  if (!store.activeId || store.isDraft) return
  await store.loadMessages(store.activeId, keyword.value)
}

async function clearSearch() {
  if (!keyword.value) return
  keyword.value = ''
  if (store.activeId && !store.isDraft) {
    await store.loadMessages(store.activeId)
  }
}

async function handleRetry() {
  if (store.activeId && !store.isDraft) {
    await store.loadMessages(store.activeId, keyword.value)
  } else {
    await store.loadSessions()
  }
}
</script>

<template>
  <div class="chat-page">
    <aside class="chat-sidebar">
      <SessionList
        :sessions="store.sessions"
        :active-id="store.isDraft ? null : store.activeId"
        :loading="store.loading || store.streaming"
        @select="handleSelect"
        @create="handleCreate"
        @delete="handleDelete"
      />
    </aside>

    <section class="chat-panel" aria-label="当前对话">
      <header class="chat-header">
        <div>
          <p class="eyebrow">DeepSeek workspace</p>
          <h1>{{ heading }}</h1>
        </div>
        <span class="mode-pill" :class="{ agent: agentMode }">
          {{ agentMode ? 'Agent 模式' : '流式对话' }}
        </span>
      </header>

      <form
        v-if="store.activeId && !store.isDraft"
        class="history-search"
        role="search"
        @submit.prevent="handleSearch"
      >
        <label class="sr-only" for="history-keyword">筛选当前会话消息</label>
        <span class="search-icon" aria-hidden="true">⌕</span>
        <input
          id="history-keyword"
          v-model="keyword"
          type="search"
          placeholder="在当前会话中筛选关键词"
          :disabled="inputDisabled"
        />
        <button
          type="submit"
          class="ghost-button"
          :disabled="inputDisabled || !store.activeId"
        >
          筛选
        </button>
        <button
          v-if="keyword"
          type="button"
          class="text-button"
          :disabled="inputDisabled"
          @click="clearSearch"
        >
          清除
        </button>
      </form>

      <div v-if="store.error" class="error-banner" role="alert">
        <span class="error-symbol" aria-hidden="true">!</span>
        <span class="error-copy">{{ store.error }}</span>
        <button type="button" class="retry-button" @click="handleRetry">
          重试
        </button>
      </div>

      <MessageList
        :messages="store.messages"
        :loading="store.loading && !store.messages.length"
        :empty-text="emptyText"
      />

      <div v-if="waitingForReply" class="thinking-row" role="status">
        <span class="thinking-avatar" aria-hidden="true">D</span>
        <span class="thinking-bubble">
          <i></i><i></i><i></i>
          <span>
            {{ agentMode ? 'Agent 正在搜索并整理资料…' : '正在生成回复…' }}
          </span>
        </span>
      </div>

      <AgentSteps
        v-if="hasAgentDetails"
        :steps="store.steps"
        :sources="store.sources"
      />

      <div class="composer-area">
        <div class="composer-toolbar">
          <label class="agent-switch">
            <input
              v-model="agentMode"
              type="checkbox"
              :disabled="inputDisabled"
            />
            <span class="switch-track" aria-hidden="true"><i></i></span>
            <span>Agent 联网搜索</span>
          </label>
          <span class="mode-hint">
            {{
              agentMode
                ? '会先调用 search_web，再展示步骤与来源'
                : '普通对话，回答会以流式方式逐步出现'
            }}
          </span>
        </div>

        <MessageInput
          v-model="draft"
          :disabled="inputDisabled"
          :placeholder="
            agentMode
              ? '向 Agent 提问，例如：最近 DeepSeek 有什么新动态？'
              : '输入消息，开始一段新的对话…'
          "
          @send="handleSend"
        />
      </div>
    </section>
  </div>
</template>

<style scoped>
.chat-page {
  display: grid;
  grid-template-columns: 284px minmax(0, 1fr);
  gap: 20px;
  height: calc(100vh - var(--header-height) - 42px);
  min-height: 620px;
}

.chat-sidebar,
.chat-panel {
  min-width: 0;
  min-height: 0;
  overflow: hidden;
  border: 1px solid rgba(23, 34, 59, 0.065);
  border-radius: var(--radius-xl);
  background: rgba(255, 255, 255, 0.92);
  box-shadow: var(--shadow-card);
}

.chat-sidebar {
  display: flex;
  flex-direction: column;
}

.chat-sidebar :deep(.session-list) {
  height: 100%;
}

.chat-sidebar :deep(.session-items) {
  max-height: none;
}

.chat-panel {
  display: flex;
  flex-direction: column;
  background: var(--paper);
}

.chat-header {
  flex: 0 0 auto;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 18px;
  padding: 20px 28px 16px;
  border-bottom: 1px solid #eef1f6;
}

.eyebrow {
  margin: 0 0 3px;
  color: #8995ad;
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.16em;
  text-transform: uppercase;
}

.chat-header h1 {
  margin: 0;
  font-family: var(--font-display);
  font-size: clamp(21px, 2vw, 27px);
  line-height: 1.2;
  letter-spacing: -0.025em;
  overflow-wrap: anywhere;
}

.mode-pill {
  flex: 0 0 auto;
  padding: 5px 11px;
  border: 1px solid #dbe3f6;
  border-radius: 999px;
  color: #5d73a4;
  font-size: 10.5px;
  font-weight: 700;
  letter-spacing: 0.04em;
  background: #f6f8fe;
}

.mode-pill.agent {
  border-color: #c8d6fa;
  color: var(--accent-strong);
  background: var(--accent-soft);
}

.history-search {
  flex: 0 0 auto;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 24px;
  border-bottom: 1px solid #f1f3f8;
  background: #fcfcfe;
}

.search-icon {
  color: #8f9bb2;
  font-size: 20px;
  line-height: 1;
}

.history-search input {
  flex: 1;
  min-width: 0;
  padding: 7px 5px;
  border: 0;
  outline: 0;
  color: var(--ink-soft);
  font-size: 12.5px;
  background: transparent;
}

.history-search input::placeholder {
  color: #9da7ba;
}

.history-search .ghost-button {
  padding: 6px 12px;
  font-size: 11.5px;
}

.error-banner {
  flex: 0 0 auto;
  display: flex;
  align-items: center;
  gap: 9px;
  margin: 12px 24px 0;
  padding: 9px 12px;
  border: 1px solid #f2d3d3;
  border-radius: 12px;
  color: #8f3434;
  font-size: 12px;
  background: var(--danger-soft);
  animation: fade-up 180ms ease both;
}

.error-symbol {
  width: 19px;
  height: 19px;
  flex: 0 0 auto;
  display: grid;
  place-items: center;
  border-radius: 50%;
  color: #fff;
  font-size: 12px;
  font-weight: 800;
  background: #c65a5a;
}

.error-copy {
  flex: 1;
  min-width: 0;
  line-height: 1.5;
}

.retry-button {
  flex: 0 0 auto;
  padding: 3px 8px;
  border: 1px solid #e8bebe;
  border-radius: 999px;
  color: #8f3434;
  font-size: 11px;
  font-weight: 650;
  background: rgba(255, 255, 255, 0.65);
  cursor: pointer;
}

.thinking-row {
  flex: 0 0 auto;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 0 30px 12px;
  color: #7c8ba7;
  font-size: 11.5px;
  animation: fade-up 180ms ease both;
}

.thinking-avatar {
  width: 29px;
  height: 29px;
  display: grid;
  place-items: center;
  border-radius: 10px;
  color: #fff;
  font-family: var(--font-display);
  font-size: 13px;
  font-weight: 700;
  background: linear-gradient(145deg, #5b83ff, #253f9d);
}

.thinking-bubble {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 7px 12px;
  border: 1px solid #e2e8f4;
  border-radius: 4px 13px 13px 13px;
  background: #f7f9fd;
}

.thinking-bubble i {
  width: 4px;
  height: 4px;
  border-radius: 50%;
  background: #8194c8;
  animation: blink 1.1s ease-in-out infinite;
}

.thinking-bubble i:nth-child(2) {
  animation-delay: 0.15s;
}

.thinking-bubble i:nth-child(3) {
  animation-delay: 0.3s;
}

.thinking-bubble span {
  margin-left: 4px;
}

.composer-area {
  flex: 0 0 auto;
  padding: 10px 22px 16px;
  border-top: 1px solid #f0f2f7;
  background: #fff;
}

.composer-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin: 0 3px 8px;
}

.agent-switch {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  color: var(--ink-soft);
  font-size: 11.5px;
  font-weight: 650;
  cursor: pointer;
  user-select: none;
}

.agent-switch input {
  position: absolute;
  width: 1px;
  height: 1px;
  opacity: 0;
  pointer-events: none;
}

.switch-track {
  position: relative;
  width: 30px;
  height: 17px;
  border-radius: 999px;
  background: #ccd4e4;
  transition: background 160ms ease;
}

.switch-track i {
  position: absolute;
  top: 2px;
  left: 2px;
  width: 13px;
  height: 13px;
  border-radius: 50%;
  background: #fff;
  box-shadow: 0 1px 3px rgba(23, 34, 59, 0.22);
  transition: transform 160ms ease;
}

.agent-switch input:checked + .switch-track {
  background: var(--accent);
}

.agent-switch input:checked + .switch-track i {
  transform: translateX(13px);
}

.agent-switch input:focus-visible + .switch-track {
  outline: 3px solid rgba(49, 86, 217, 0.25);
  outline-offset: 2px;
}

.mode-hint {
  overflow: hidden;
  color: #929db2;
  font-size: 10.5px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

@media (max-width: 900px) {
  .chat-page {
    grid-template-columns: 1fr;
    height: auto;
    min-height: 0;
  }

  .chat-sidebar {
    max-height: 300px;
  }

  .chat-panel {
    height: min(78vh, 800px);
    min-height: 560px;
  }
}

@media (max-width: 620px) {
  .chat-header {
    padding: 16px 16px 12px;
  }

  .history-search {
    padding: 8px 12px;
  }

  .error-banner {
    margin: 10px 12px 0;
  }

  .thinking-row {
    padding: 0 16px 10px;
  }

  .composer-area {
    padding: 9px 12px 12px;
  }

  .mode-hint {
    display: none;
  }
}
</style>
