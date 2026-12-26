const RAW_API_BASE = import.meta.env.VITE_API_BASE ?? '/api'

export const API_BASE =
  RAW_API_BASE === '/' ? '' : RAW_API_BASE.replace(/\/+$/, '')

const NETWORK_ERROR =
  '网络连接失败，请确认后端服务已启动后重试。'
const STREAM_BROKEN =
  '网络连接中断，回复未完整接收，请稍后重试。'

const STATUS_FALLBACK = {
  400: '请求参数不合法。',
  404: '请求的资源不存在，可能已被删除。',
  422: '请求参数格式不正确。',
  502: '模型或搜索服务暂时不可用，请稍后重试。',
  503: '服务暂时不可用，请确认后端配置后重试。',
}

export class ApiError extends Error {
  constructor(message, { status = 0, detail = '' } = {}) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.detail = detail
  }
}

export function apiUrl(path) {
  const normalized = path.startsWith('/') ? path : `/${path}`
  return `${API_BASE}${normalized}`
}

function describeHttpError(status, detail) {
  const text = typeof detail === 'string' ? detail.trim() : ''
  if (text && status === 502 && !text.includes('重试')) {
    return `${text}，请稍后重试。`
  }
  if (text && status === 503 && !text.includes('重试')) {
    return `${text}，请检查后端配置后重试。`
  }
  const message = text || STATUS_FALLBACK[status] || `请求失败（HTTP ${status}）。`
  return /[。.!?！？]$/.test(message) ? message : `${message}。`
}

function httpError(response, payload) {
  const detail =
    payload && typeof payload === 'object' && typeof payload.detail === 'string'
      ? payload.detail
      : ''
  return new ApiError(describeHttpError(response.status, detail), {
    status: response.status,
    detail,
  })
}

async function readPayload(response) {
  if (response.status === 204) return null
  const contentType = response.headers.get('content-type') || ''
  if (contentType.includes('application/json')) {
    try {
      return await response.json()
    } catch {
      return null
    }
  }
  const text = await response.text()
  return text || null
}

async function readErrorPayload(response) {
  try {
    return await readPayload(response)
  } catch {
    return null
  }
}

async function request(path, options = {}) {
  let response
  try {
    response = await fetch(apiUrl(path), options)
  } catch (error) {
    if (error?.name === 'AbortError') throw error
    throw new ApiError(NETWORK_ERROR)
  }
  let payload
  try {
    payload = await readPayload(response)
  } catch (error) {
    if (error?.name === 'AbortError') throw error
    throw new ApiError(NETWORK_ERROR)
  }
  if (!response.ok) throw httpError(response, payload)
  return payload
}

function jsonOptions(method, payload, signal) {
  return {
    method,
    headers: {
      Accept: 'application/json',
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(payload),
    signal,
  }
}

function sessionMessagesPath(sessionId, keyword) {
  const encoded = encodeURIComponent(sessionId)
  const params = new URLSearchParams()
  const term = typeof keyword === 'string' ? keyword.trim() : ''
  if (term) params.set('keyword', term)
  const query = params.toString()
  return `/sessions/${encoded}/messages${query ? `?${query}` : ''}`
}

export async function getSessions() {
  const data = await request('/sessions')
  return Array.isArray(data?.sessions) ? data.sessions : []
}

export async function getMessages(sessionId, keyword = '') {
  const data = await request(sessionMessagesPath(sessionId, keyword))
  return Array.isArray(data?.messages) ? data.messages : []
}

export function deleteSession(sessionId) {
  return request(`/sessions/${encodeURIComponent(sessionId)}`, {
    method: 'DELETE',
    headers: { Accept: 'application/json' },
  })
}

export function postChat(payload) {
  return request('/chat', jsonOptions('POST', payload))
}

export function postAgent(payload) {
  return request('/agent', jsonOptions('POST', payload))
}

export async function streamChat(payload, { onChunk, signal } = {}) {
  let response
  try {
    response = await fetch(
      apiUrl('/chat/stream'),
      jsonOptions('POST', payload, signal),
    )
  } catch (error) {
    if (error?.name === 'AbortError') throw error
    throw new ApiError(NETWORK_ERROR)
  }

  if (!response.ok) {
    throw httpError(response, await readErrorPayload(response))
  }

  let full = ''
  const emit = (chunk) => {
    if (!chunk) return
    full += chunk
    onChunk?.(chunk)
  }

  if (!response.body) {
    try {
      emit(await response.text())
    } catch (error) {
      if (error?.name === 'AbortError') throw error
      throw new ApiError(STREAM_BROKEN)
    }
    return full
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder('utf-8')
  try {
    while (true) {
      const { value, done } = await reader.read()
      if (done) break
      emit(decoder.decode(value, { stream: true }))
    }
    emit(decoder.decode())
    return full
  } catch (error) {
    if (error?.name === 'AbortError') throw error
    throw new ApiError(STREAM_BROKEN)
  } finally {
    try {
      reader.releaseLock()
    } catch {
      // 浏览器可能在流已出错或已关闭时拒绝释放；无需额外处理。
    }
  }
}
