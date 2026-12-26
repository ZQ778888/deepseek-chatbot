<script setup>
import { onMounted } from 'vue'
import { useRouter } from 'vue-router'

import SessionList from '../components/SessionList.vue'
import { useChatStore } from '../stores/chat'

const store = useChatStore()
const router = useRouter()

onMounted(() => {
  void store.loadSessions()
})

function openSession(sessionId) {
  router.push({ name: 'chat', params: { sessionId } })
}

async function createSession() {
  const id = store.createSession()
  await router.push({ name: 'chat', params: { sessionId: id } })
}

async function deleteSession(sessionId) {
  if (!window.confirm('确定删除这个会话及全部消息吗？此操作无法撤销。')) return
  await store.removeSession(sessionId)
}
</script>

<template>
  <div class="sessions-page">
    <section class="sessions-hero">
      <div>
        <p class="eyebrow">Session library</p>
        <h1>会话管理</h1>
        <p class="hero-copy">
          每一次提问都会归入对应会话。最近活跃的会话排在前面，删除会话会同时移除其中的全部消息。
        </p>
      </div>
      <button
        type="button"
        class="primary-button hero-action"
        :disabled="store.loading"
        @click="createSession"
      >
        <span aria-hidden="true">＋</span>
        新建会话
      </button>
    </section>

    <div v-if="store.error" class="sessions-error" role="alert">
      <span class="error-mark" aria-hidden="true">!</span>
      <span>{{ store.error }}</span>
      <button
        type="button"
        class="ghost-button"
        @click="store.loadSessions"
      >
        重试
      </button>
    </div>

    <section class="sessions-card">
      <SessionList
        :sessions="store.sessions"
        :active-id="store.activeId"
        :loading="store.loading"
        @select="openSession"
        @create="createSession"
        @delete="deleteSession"
      />
    </section>
  </div>
</template>

<style scoped>
.sessions-page {
  width: min(920px, 100%);
  margin: 0 auto;
  padding: 14px 0 30px;
}

.sessions-hero {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 28px;
  padding: 14px 8px 26px;
}

.eyebrow {
  margin: 0 0 6px;
  color: #7d8aa5;
  font-size: 10px;
  font-weight: 750;
  letter-spacing: 0.18em;
  text-transform: uppercase;
}

.sessions-hero h1 {
  margin: 0;
  font-family: var(--font-display);
  font-size: clamp(31px, 4vw, 46px);
  line-height: 1.1;
  letter-spacing: -0.035em;
}

.hero-copy {
  max-width: 580px;
  margin: 12px 0 0;
  color: var(--ink-muted);
  font-size: 13px;
  line-height: 1.85;
}

.hero-action {
  flex: 0 0 auto;
  margin-bottom: 3px;
}

.sessions-error {
  display: flex;
  align-items: center;
  gap: 10px;
  margin: 0 2px 14px;
  padding: 10px 13px;
  border: 1px solid #f2d3d3;
  border-radius: 14px;
  color: #8f3434;
  font-size: 12.5px;
  background: var(--danger-soft);
}

.sessions-error > span:nth-child(2) {
  flex: 1;
}

.error-mark {
  width: 20px;
  height: 20px;
  display: grid;
  place-items: center;
  border-radius: 50%;
  color: #fff;
  font-size: 12px;
  font-weight: 800;
  background: #c65a5a;
}

.sessions-card {
  overflow: hidden;
  border: 1px solid rgba(23, 34, 59, 0.065);
  border-radius: var(--radius-xl);
  background: rgba(255, 255, 255, 0.93);
  box-shadow: var(--shadow-card);
}

.sessions-card :deep(.session-list) {
  padding: 28px 26px 24px;
}

.sessions-card :deep(.session-items) {
  max-height: 54vh;
  gap: 8px;
  padding-top: 4px;
}

.sessions-card :deep(.session-row) {
  padding: 2px 2px 2px 0;
  border-color: #edf0f6;
  background: rgba(250, 251, 254, 0.56);
}

.sessions-card :deep(.session-row:hover) {
  background: #f6f9ff;
}

.sessions-card :deep(.session-row.active) {
  border-color: #dce5fb;
  background: var(--accent-soft);
}

.sessions-card :deep(.session-open) {
  padding: 13px 13px 13px 15px;
}

.sessions-card :deep(.session-copy strong) {
  font-size: 12.5px;
}

.sessions-card :deep(.session-copy small) {
  font-size: 11px;
}

.sessions-card :deep(.session-delete) {
  opacity: 0.8;
}

@media (max-width: 640px) {
  .sessions-page {
    padding-top: 4px;
  }

  .sessions-hero {
    align-items: flex-start;
    flex-direction: column;
    gap: 16px;
    padding: 8px 4px 20px;
  }

  .sessions-card :deep(.session-list) {
    padding: 20px 14px 16px;
  }
}
</style>
