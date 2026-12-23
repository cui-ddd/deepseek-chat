const TOKEN_KEY = 'ds_token'
const USER_KEY = 'ds_user'

export const auth = {
  get token() {
    return localStorage.getItem(TOKEN_KEY)
  },
  get username() {
    return localStorage.getItem(USER_KEY) || ''
  },
  save(token, username) {
    localStorage.setItem(TOKEN_KEY, token)
    localStorage.setItem(USER_KEY, username)
  },
  clear() {
    localStorage.removeItem(TOKEN_KEY)
    localStorage.removeItem(USER_KEY)
  },
  headers() {
    const h = { 'Content-Type': 'application/json' }
    if (this.token) h.Authorization = `Bearer ${this.token}`
    return h
  },
}

async function request(path, options = {}) {
  const res = await fetch(`/api${path}`, { headers: auth.headers(), ...options })
  if (res.status === 204) return null
  const text = await res.text()
  let data = null
  try {
    data = text ? JSON.parse(text) : null
  } catch {
    data = { detail: text }
  }
  if (!res.ok) {
    const msg = data?.detail || `请求失败（${res.status}）`
    const err = new Error(typeof msg === 'string' ? msg : JSON.stringify(msg))
    err.status = res.status
    throw err
  }
  return data
}

export const api = {
  register: (username, password) =>
    request('/auth/register', { method: 'POST', body: JSON.stringify({ username, password }) }),
  login: (username, password) =>
    request('/auth/login', { method: 'POST', body: JSON.stringify({ username, password }) }),

  listConversations: () => request('/conversations'),
  createConversation: (model) =>
    request('/conversations', { method: 'POST', body: JSON.stringify({ model }) }),
  renameConversation: (id, title) =>
    request(`/conversations/${id}`, { method: 'PATCH', body: JSON.stringify({ title }) }),
  deleteConversation: (id) => request(`/conversations/${id}`, { method: 'DELETE' }),
  listMessages: (id) => request(`/conversations/${id}/messages`),
}

/**
 * 发起流式对话。返回一个可中断的控制器。
 * 回调：onReasoning / onContent / onSearch / onCitations / onDone / onError
 */
export function streamChat(payload, handlers, signal) {
  ;(async () => {
    try {
      const res = await fetch('/api/chat', {
        method: 'POST',
        headers: auth.headers(),
        body: JSON.stringify(payload),
        signal,
      })
      if (!res.ok) {
        let detail = `请求失败（${res.status}）`
        try {
          const j = await res.json()
          detail = j.detail || detail
        } catch {}
        throw new Error(detail)
      }

      const reader = res.body.getReader()
      const decoder = new TextDecoder('utf-8')
      let buffer = ''

      while (true) {
        const { done, value } = await reader.read()
        if (done) break
        buffer += decoder.decode(value, { stream: true })

        // SSE 以空行分隔事件
        const blocks = buffer.split('\n\n')
        buffer = blocks.pop() || ''
        for (const block of blocks) {
          let event = 'message'
          const dataLines = []
          for (const line of block.split('\n')) {
            if (line.startsWith('event:')) event = line.slice(6).trim()
            else if (line.startsWith('data:')) dataLines.push(line.slice(5).trimStart())
          }
          if (!dataLines.length) continue
          let data
          try {
            data = JSON.parse(dataLines.join('\n'))
          } catch {
            continue
          }
          const map = {
            reasoning: () => handlers.onReasoning?.(data.text),
            content: () => handlers.onContent?.(data.text),
            search: () => handlers.onSearch?.(data),
            citations: () => handlers.onCitations?.(data.citations),
            done: () => handlers.onDone?.(data),
            error: () => handlers.onError?.(data.message),
          }
          map[event]?.()
        }
      }
    } catch (e) {
      if (e.name === 'AbortError') return
      handlers.onError?.(e.message || '网络异常')
    }
  })()
}
