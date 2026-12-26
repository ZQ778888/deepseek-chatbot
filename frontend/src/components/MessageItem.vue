<script setup>
defineProps({
  message: {
    type: Object,
    required: true,
  },
})
</script>

<template>
  <article
    class="message-row"
    :class="message.role"
    :aria-label="message.role === 'user' ? '你的消息' : 'DeepSeek 回复'"
  >
    <div class="avatar" aria-hidden="true">
      {{ message.role === 'user' ? '你' : 'D' }}
    </div>

    <div class="message-body">
      <div class="message-meta">
        <span class="role-name">
          {{ message.role === 'user' ? '你' : 'DeepSeek' }}
        </span>
        <span
          v-if="message.role === 'assistant' && (message.steps?.length || message.sources?.length)"
          class="agent-badge"
        >
          AGENT
        </span>
      </div>

      <div class="bubble">
        <span
          v-if="!message.content && message.streaming"
          class="typing"
          aria-label="正在生成回复"
        >
          <i></i><i></i><i></i>
        </span>
        <span v-else class="content">{{ message.content }}</span>
        <span
          v-if="message.streaming && message.content"
          class="cursor"
          aria-hidden="true"
        ></span>
      </div>
    </div>
  </article>
</template>

<style scoped>
.message-row {
  display: flex;
  align-items: flex-start;
  gap: 11px;
  animation: fade-up 220ms ease both;
}

.message-row.user {
  flex-direction: row-reverse;
}

.avatar {
  width: 33px;
  height: 33px;
  flex: 0 0 auto;
  display: grid;
  place-items: center;
  margin-top: 19px;
  border-radius: 11px;
  color: #fff;
  font-family: var(--font-display);
  font-size: 14px;
  font-weight: 700;
  background: linear-gradient(145deg, #5b83ff, #253f9d);
  box-shadow: 0 6px 14px rgba(49, 86, 217, 0.2);
}

.message-row.user .avatar {
  color: var(--ink-soft);
  font-family: var(--font-sans);
  font-size: 12px;
  background: #fff;
  border: 1px solid var(--line-strong);
  box-shadow: 0 5px 12px rgba(23, 34, 59, 0.06);
}

.message-body {
  max-width: min(78%, 760px);
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.message-row.user .message-body {
  align-items: flex-end;
}

.message-meta {
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 0 3px;
  color: #7b879d;
  font-size: 11px;
}

.role-name {
  font-weight: 650;
  letter-spacing: 0.02em;
}

.agent-badge {
  padding: 2px 6px;
  border: 1px solid #cfdbfb;
  border-radius: 999px;
  color: var(--accent-strong);
  font-size: 8px;
  font-weight: 800;
  letter-spacing: 0.12em;
  background: #f0f4ff;
}

.bubble {
  max-width: 100%;
  padding: 12px 16px;
  border: 1px solid #e4e9f3;
  border-radius: 6px 17px 17px 17px;
  color: var(--ink-soft);
  line-height: 1.75;
  word-break: break-word;
  background: #f7f9fd;
  box-shadow: 0 5px 16px rgba(27, 42, 79, 0.045);
}

.message-row.user .bubble {
  border-color: transparent;
  border-radius: 17px 6px 17px 17px;
  color: #fff;
  background: linear-gradient(135deg, #4269e7, #2a48bd);
  box-shadow: 0 9px 22px rgba(49, 86, 217, 0.2);
}

.content {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.cursor {
  display: inline-block;
  width: 2px;
  height: 1.1em;
  margin-left: 3px;
  vertical-align: -0.16em;
  border-radius: 2px;
  background: var(--accent);
  animation: blink 0.9s steps(1, end) infinite;
}

.typing {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  height: 1.4em;
  padding: 0 2px;
}

.typing i {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: #7f91c7;
  animation: blink 1.1s ease-in-out infinite;
}

.typing i:nth-child(2) {
  animation-delay: 0.16s;
}

.typing i:nth-child(3) {
  animation-delay: 0.32s;
}

@media (max-width: 620px) {
  .message-body {
    max-width: 86%;
  }

  .avatar {
    width: 29px;
    height: 29px;
    border-radius: 10px;
  }

  .bubble {
    padding: 10px 13px;
    font-size: 14px;
  }
}
</style>
