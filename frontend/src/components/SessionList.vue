<script setup>
defineProps({
  sessions: {
    type: Array,
    default: () => [],
  },
  activeId: {
    type: String,
    default: null,
  },
  loading: {
    type: Boolean,
    default: false,
  },
})

const emit = defineEmits(['select', 'create', 'delete'])

const timeFormatter = new Intl.DateTimeFormat('zh-CN', {
  month: '2-digit',
  day: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
  hour12: false,
})

function shortId(id = '') {
  return id.length > 14 ? `${id.slice(0, 8)}…${id.slice(-4)}` : id
}

function formatTime(value) {
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? '时间未知' : timeFormatter.format(date)
}
</script>

<template>
  <section class="session-list" aria-label="会话列表">
    <div class="list-heading">
      <div>
        <p class="eyebrow">Conversations</p>
        <h2>最近会话</h2>
      </div>
      <span class="count" :title="`共 ${sessions.length} 个会话`">
        {{ sessions.length }}
      </span>
    </div>

    <button
      type="button"
      class="new-chat"
      :disabled="loading"
      @click="emit('create')"
    >
      <span class="new-plus" aria-hidden="true">+</span>
      <span>新建会话</span>
    </button>

    <div v-if="sessions.length" class="session-items">
      <div
        v-for="session in sessions"
        :key="session.id"
        class="session-row"
        :class="{ active: session.id === activeId }"
      >
        <button
          type="button"
          class="session-open"
          :title="session.id"
          :aria-current="session.id === activeId ? 'true' : undefined"
          @click="emit('select', session.id)"
        >
          <span class="session-dot" aria-hidden="true"></span>
          <span class="session-copy">
            <strong>{{ shortId(session.id) }}</strong>
            <small>{{ formatTime(session.updated_at) }} 更新</small>
          </span>
        </button>
        <button
          type="button"
          class="session-delete"
          :disabled="loading"
          :aria-label="`删除会话 ${session.id}`"
          title="删除会话"
          @click="emit('delete', session.id)"
        >
          ×
        </button>
      </div>
    </div>

    <div v-else class="empty-list">
      <span class="empty-mark" aria-hidden="true">∅</span>
      <strong>暂无会话</strong>
      <small>发送第一条消息后会自动保存到这里</small>
    </div>
  </section>
</template>

<style scoped>
.session-list {
  display: flex;
  flex-direction: column;
  gap: 16px;
  height: 100%;
  min-height: 0;
  padding: 24px 18px 18px;
}

.list-heading {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  padding: 0 5px;
}

.eyebrow {
  margin: 0 0 4px;
  color: #8b96ad;
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.17em;
  text-transform: uppercase;
}

.list-heading h2 {
  margin: 0;
  font-family: var(--font-display);
  font-size: 21px;
  font-weight: 700;
  letter-spacing: -0.02em;
}

.count {
  min-width: 30px;
  height: 30px;
  display: grid;
  place-items: center;
  border: 1px solid var(--line);
  border-radius: 50%;
  color: var(--ink-muted);
  font-size: 12px;
  background: #fafbfe;
}

.new-chat {
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 9px;
  padding: 11px 14px;
  border: 1px solid #dbe3fb;
  border-radius: 14px;
  color: var(--accent-strong);
  font-weight: 700;
  background: linear-gradient(135deg, #f4f7ff, #eaf0ff);
  cursor: pointer;
  transition: transform 150ms ease, box-shadow 150ms ease, border-color 150ms ease;
}

.new-chat:hover:not(:disabled) {
  transform: translateY(-1px);
  border-color: #bfcef8;
  box-shadow: 0 8px 18px rgba(49, 86, 217, 0.1);
}

.new-plus {
  font-size: 19px;
  line-height: 1;
}

.session-items {
  flex: 1;
  min-height: 0;
  max-height: 58vh;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 5px;
  padding: 2px 2px 4px 0;
  scrollbar-width: thin;
  scrollbar-color: #d5dcec transparent;
}

.session-row {
  display: flex;
  align-items: center;
  gap: 2px;
  min-width: 0;
  border: 1px solid transparent;
  border-radius: 13px;
  transition: background 150ms ease, border-color 150ms ease;
}

.session-row:hover {
  background: #f7f9fe;
}

.session-row.active {
  border-color: #dce5fb;
  background: var(--accent-soft);
}

.session-open {
  flex: 1;
  min-width: 0;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 8px 10px 10px;
  border: 0;
  color: inherit;
  text-align: left;
  background: transparent;
  cursor: pointer;
}

.session-dot {
  width: 7px;
  height: 7px;
  flex: 0 0 auto;
  border-radius: 50%;
  background: #b6c0d4;
}

.session-row.active .session-dot {
  background: var(--accent);
  box-shadow: 0 0 0 4px rgba(49, 86, 217, 0.11);
}

.session-copy {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.session-copy strong {
  overflow: hidden;
  color: var(--ink-soft);
  font-family: ui-monospace, 'Cascadia Code', Consolas, monospace;
  font-size: 11.5px;
  font-weight: 650;
  letter-spacing: -0.02em;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.session-row.active .session-copy strong {
  color: var(--accent-strong);
}

.session-copy small {
  color: #8c97ac;
  font-size: 10.5px;
}

.session-delete {
  flex: 0 0 auto;
  width: 29px;
  height: 29px;
  display: grid;
  place-items: center;
  margin-right: 5px;
  border: 0;
  border-radius: 9px;
  color: #a4adbe;
  font-size: 18px;
  line-height: 1;
  background: transparent;
  cursor: pointer;
  opacity: 0.5;
  transition: opacity 150ms ease, color 150ms ease, background 150ms ease;
}

.session-row:hover .session-delete,
.session-delete:focus-visible {
  opacity: 1;
}

.session-delete:hover:not(:disabled) {
  color: var(--danger);
  background: var(--danger-soft);
}

.empty-list {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 6px;
  min-height: 160px;
  padding: 26px 12px;
  border: 1px dashed #dbe1ee;
  border-radius: 16px;
  color: var(--ink-muted);
  text-align: center;
  background: rgba(248, 250, 254, 0.55);
}

.empty-mark {
  width: 40px;
  height: 40px;
  display: grid;
  place-items: center;
  margin-bottom: 3px;
  border-radius: 14px;
  color: #7c90c4;
  font-size: 23px;
  background: #eef2fb;
}

.empty-list strong {
  color: var(--ink-soft);
  font-size: 13px;
}

.empty-list small {
  max-width: 180px;
  font-size: 11px;
  line-height: 1.55;
}

@media (max-width: 760px) {
  .session-list {
    padding: 18px 14px 12px;
  }

  .session-items {
    max-height: 190px;
  }
}
</style>
