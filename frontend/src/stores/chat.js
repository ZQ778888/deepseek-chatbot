import { defineStore } from 'pinia'
import { ref } from 'vue'

import {
  ApiError,
  deleteSession as deleteSessionApi,
  getMessages,
  getSessions,
  postAgent,
  postChat,
  streamChat,
} from '../api/client'

function newSessionId() {
  if (typeof globalThis.crypto?.randomUUID === 'function') {
    return globalThis.crypto.randomUUID()
  }
  return `session-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`
}

function errorText(error) {
  return error instanceof ApiError
    ? error.message
    : '操作失败，请稍后重试。'
}

function lastAssistant(messages) {
  for (let index = messages.length - 1; index >= 0; index -= 1) {
    if (messages[index].role === 'assistant') return messages[index]
  }
  return null
}

export const useChatStore = defineStore('chat', () => {
  const sessions = ref([])
  const activeId = ref(null)
  const messages = ref([])
  const loading = ref(false)
  const error = ref('')
  const steps = ref([])
  const sources = ref([])
  const streaming = ref(false)
  const isDraft = ref(false)

  let temporarySequence = 0
  let messageRequestSequence = 0

  function applyLoadedMessages(loaded) {
    messages.value = Array.isArray(loaded) ? loaded : []
    const assistant = lastAssistant(messages.value)
    steps.value = Array.isArray(assistant?.steps) ? [...assistant.steps] : []
    sources.value = Array.isArray(assistant?.sources)
      ? [...assistant.sources]
      : []
  }

  function resetConversation() {
    messageRequestSequence += 1
    activeId.value = null
    messages.value = []
    steps.value = []
    sources.value = []
    error.value = ''
    loading.value = false
    streaming.value = false
    isDraft.value = false
  }

  function createSession() {
    resetConversation()
    const id = newSessionId()
    activeId.value = id
    isDraft.value = true
    return id
  }

  async function loadSessions() {
    loading.value = true
    error.value = ''
    try {
      sessions.value = await getSessions()
      return true
    } catch (caught) {
      error.value = errorText(caught)
      return false
    } finally {
      loading.value = false
    }
  }

  async function loadMessages(sessionId, keyword = '') {
    if (!sessionId) return false
    const sequence = ++messageRequestSequence
    activeId.value = sessionId
    isDraft.value = false
    messages.value = []
    steps.value = []
    sources.value = []
    error.value = ''
    loading.value = true
    try {
      const loaded = await getMessages(sessionId, keyword)
      if (sequence !== messageRequestSequence) return false
      applyLoadedMessages(loaded)
      return true
    } catch (caught) {
      if (sequence !== messageRequestSequence) return false
      messages.value = []
      steps.value = []
      sources.value = []
      error.value = errorText(caught)
      return false
    } finally {
      if (sequence === messageRequestSequence) loading.value = false
    }
  }

  async function send(content, { useAgent = false, useStream = true } = {}) {
    const text = String(content ?? '').trim()
    if (!text) {
      error.value = '消息不能为空，请输入内容后再发送。'
      return false
    }
    if (!activeId.value) createSession()
    const sessionId = activeId.value
    isDraft.value = false
    error.value = ''
    steps.value = []
    sources.value = []
    loading.value = true
    temporarySequence += 1
    const localId = `local-${Date.now()}-${temporarySequence}`
    const payload = { session_id: sessionId, message: text }

    messages.value.push({
      id: `${localId}-user`,
      session_id: sessionId,
      role: 'user',
      content: text,
      steps: [],
      sources: [],
      created_at: new Date().toISOString(),
    })
    let streamedAssistant = null

    try {
      if (useAgent) {
        const data = await postAgent(payload)
        const resultSteps = Array.isArray(data.steps) ? data.steps : []
        const resultSources = Array.isArray(data.sources) ? data.sources : []
        messages.value.push({
          id: `${localId}-assistant`,
          session_id: sessionId,
          role: 'assistant',
          content: data.reply,
          steps: resultSteps,
          sources: resultSources,
          created_at: new Date().toISOString(),
        })
        steps.value = [...resultSteps]
        sources.value = [...resultSources]
      } else if (useStream) {
        streaming.value = true
        messages.value.push({
          id: `${localId}-assistant`,
          session_id: sessionId,
          role: 'assistant',
          content: '',
          steps: [],
          sources: [],
          created_at: new Date().toISOString(),
          streaming: true,
        })
        streamedAssistant = messages.value[messages.value.length - 1]
        const reply = await streamChat(payload, {
          onChunk(chunk) {
            streamedAssistant.content += chunk
          },
        })
        streamedAssistant.content = reply
        streamedAssistant.streaming = false
      } else {
        const data = await postChat(payload)
        messages.value.push({
          id: `${localId}-assistant`,
          session_id: sessionId,
          role: 'assistant',
          content: data.reply,
          steps: [],
          sources: [],
          created_at: new Date().toISOString(),
        })
      }
      await loadSessions()
      return true
    } catch (caught) {
      if (streamedAssistant) streamedAssistant.streaming = false
      const failure = errorText(caught)
      await loadMessages(sessionId)
      error.value = failure
      return false
    } finally {
      streaming.value = false
      loading.value = false
    }
  }

  async function removeSession(sessionId) {
    loading.value = true
    error.value = ''
    try {
      await deleteSessionApi(sessionId)
      sessions.value = sessions.value.filter((item) => item.id !== sessionId)
      if (activeId.value === sessionId) resetConversation()
      return true
    } catch (caught) {
      error.value = errorText(caught)
      return false
    } finally {
      loading.value = false
    }
  }

  return {
    sessions,
    activeId,
    messages,
    loading,
    error,
    steps,
    sources,
    streaming,
    isDraft,
    createSession,
    loadSessions,
    loadMessages,
    send,
    removeSession,
    resetConversation,
  }
})
