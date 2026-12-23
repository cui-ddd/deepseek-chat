import { useEffect, useRef, useState } from 'react'
import { api, auth, streamChat } from '../api'
import MarkdownStream from './MarkdownStream'
import ThinkingBlock from './ThinkingBlock'
import Sources from './Sources'

const MODELS = [
  { id: 'deepseek-flash', label: 'DeepSeek-V4-Flash', search: true },
  { id: 'deepseek-v4-pro', label: 'DeepSeek-V4-Pro', search: false },
]

export default function ChatApp({ username, onLogout }) {
  const [conversations, setConversations] = useState([])
  const [activeId, setActiveId] = useState(null)
  const [messages, setMessages] = useState([])
  const [input, setInput] = useState('')
  const [thinking, setThinking] = useState(true)
  const [webSearch, setWebSearch] = useState(false)
  const [model, setModel] = useState('deepseek-flash')
  const [streaming, setStreaming] = useState(false)
  const [error, setError] = useState('')
  const [editingId, setEditingId] = useState(null)
  const [editTitle, setEditTitle] = useState('')
  const [sidebarOpen, setSidebarOpen] = useState(false)

  const abortRef = useRef(null)
  const scrollRef = useRef(null)
  const textareaRef = useRef(null)

  const activeConv = conversations.find((c) => c.id === activeId)
  const modelInfo = MODELS.find((m) => m.id === model) || MODELS[0]

  useEffect(() => {
    loadConversations()
  }, [])

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight
    }
  }, [messages])

  useEffect(() => {
    if (activeConv?.model && activeConv.model !== model) setModel(activeConv.model)
    // 仅在切换会话时同步模型
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeId])

  useEffect(() => {
    if (!modelInfo.search) setWebSearch(false)
  }, [modelInfo.search])

  async function loadConversations() {
    try {
      const list = await api.listConversations()
      setConversations(list)
    } catch (e) {
      if (e.status === 401) return onLogout()
      setError(e.message)
    }
  }

  async function openConversation(id) {
    if (streaming) return
    setActiveId(id)
    setSidebarOpen(false)
    setError('')
    try {
      const msgs = await api.listMessages(id)
      setMessages(msgs.map((m) => ({
        id: m.id, role: m.role, content: m.content, reasoning: m.reasoning || '',
      })))
    } catch (e) {
      setError(e.message)
    }
  }

  async function newConversation() {
    if (streaming) return
    try {
      const conv = await api.createConversation(model)
      setConversations((prev) => [conv, ...prev])
      setActiveId(conv.id)
      setMessages([])
      setSidebarOpen(false)
      setError('')
      textareaRef.current?.focus()
    } catch (e) {
      setError(e.message)
    }
  }

  async function removeConversation(id, e) {
    e.stopPropagation()
    if (streaming) return
    if (!confirm('确定删除该会话？')) return
    try {
      await api.deleteConversation(id)
      setConversations((prev) => prev.filter((c) => c.id !== id))
      if (activeId === id) {
        setActiveId(null)
        setMessages([])
      }
    } catch (err) {
      setError(err.message)
    }
  }

  function beginRename(conv, e) {
    e.stopPropagation()
    setEditingId(conv.id)
    setEditTitle(conv.title)
  }

  async function commitRename(id) {
    const title = editTitle.trim()
    setEditingId(null)
    if (!title) return
    try {
      const updated = await api.renameConversation(id, title)
      setConversations((prev) => prev.map((c) => (c.id === id ? updated : c)))
    } catch (e) {
      setError(e.message)
    }
  }

  async function send() {
    const text = input.trim()
    if (!text || streaming) return
    setError('')

    let convId = activeId
    if (!convId) {
      try {
        const conv = await api.createConversation(model)
        setConversations((prev) => [conv, ...prev])
        convId = conv.id
        setActiveId(conv.id)
      } catch (e) {
        return setError(e.message)
      }
    }

    setInput('')
    setStreaming(true)
    const startedAt = Date.now()

    const userMessage = { id: `u-${Date.now()}`, role: 'user', content: text, reasoning: '' }
    const botId = `a-${Date.now()}`
    const botMessage = {
      id: botId, role: 'assistant', content: '', reasoning: '',
      sources: [], citations: [], queries: [], pending: true, seconds: 0,
    }
    setMessages((prev) => [...prev, userMessage, botMessage])

    const patch = (fn) =>
      setMessages((prev) => prev.map((m) => (m.id === botId ? fn(m) : m)))

    const controller = new AbortController()
    abortRef.current = controller

    streamChat(
      {
        conversation_id: convId,
        message: text,
        model,
        thinking,
        web_search: webSearch,
      },
      {
        onReasoning: (t) => patch((m) => ({ ...m, reasoning: m.reasoning + t })),
        onContent: (t) => patch((m) => ({ ...m, content: m.content + t })),
        onSearch: (d) =>
          patch((m) => ({
            ...m,
            queries: d.queries || m.queries,
            sources: d.sources || m.sources,
          })),
        onCitations: (c) => patch((m) => ({ ...m, citations: c })),
        onDone: (d) => {
          patch((m) => ({
            ...m,
            content: d.content ?? m.content,
            reasoning: d.reasoning ?? m.reasoning,
            sources: d.sources?.length ? d.sources : m.sources,
            citations: d.citations?.length ? d.citations : m.citations,
            pending: false,
            seconds: Math.round((Date.now() - startedAt) / 1000),
          }))
          setStreaming(false)
          loadConversations()
        },
        onError: (msg) => {
          patch((m) => ({ ...m, pending: false, error: msg }))
          setError(msg)
          setStreaming(false)
        },
      },
      controller.signal,
    )
  }

  function stop() {
    abortRef.current?.abort()
    setStreaming(false)
    setMessages((prev) => prev.map((m) => (m.pending ? { ...m, pending: false } : m)))
  }

  const onKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault()
      send()
    }
  }

  const closeSidebar = () => setSidebarOpen(false)

  return (
    <div className="app">
      <div className={`sidebar-backdrop ${sidebarOpen ? 'show' : ''}`} onClick={closeSidebar} />
      <aside className={`sidebar ${sidebarOpen ? 'open' : ''}`}>
        <div className="sidebar-head">
          <button className="new-chat" onClick={newConversation}>
            <span>＋</span> 新建对话
          </button>
        </div>
        <div className="conv-list">
          {conversations.length === 0 && <div className="empty-hint">还没有会话</div>}
          {conversations.map((c) => (
            <div
              key={c.id}
              className={`conv-item ${c.id === activeId ? 'active' : ''}`}
              onClick={() => openConversation(c.id)}
            >
              {editingId === c.id ? (
                <input
                  className="conv-rename-input"
                  value={editTitle}
                  autoFocus
                  onChange={(e) => setEditTitle(e.target.value)}
                  onBlur={() => commitRename(c.id)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') commitRename(c.id)
                    if (e.key === 'Escape') setEditingId(null)
                  }}
                  onClick={(e) => e.stopPropagation()}
                />
              ) : (
                <>
                  <span className="conv-title">{c.title}</span>
                  <span className="conv-actions">
                    <button title="重命名" onClick={(e) => beginRename(c, e)}>✎</button>
                    <button title="删除" onClick={(e) => removeConversation(c.id, e)}>🗑</button>
                  </span>
                </>
              )}
            </div>
          ))}
        </div>
        <div className="sidebar-foot">
          <div className="avatar">{username.slice(0, 1).toUpperCase()}</div>
          <span className="user-name">{username}</span>
          <button className="logout" onClick={onLogout}>退出</button>
        </div>
      </aside>

      <main className="main">
        <div className="mobile-topbar">
          <button title="打开会话列表" onClick={() => setSidebarOpen(true)}>☰</button>
          <span className="topbar-title">{activeConv?.title || '新对话'}</span>
        </div>
        <div className="messages" ref={scrollRef}>
          {messages.length === 0 && (
            <div className="welcome">
              <div className="welcome-mark">◈</div>
              <h2>有什么可以帮你？</h2>
              <p>支持深度思考、联网搜索与 Markdown 流式输出</p>
            </div>
          )}

          {messages.map((m) =>
            m.role === 'user' ? (
              <div key={m.id} className="msg user-msg">
                <div className="bubble">{m.content}</div>
              </div>
            ) : (
              <div key={m.id} className="msg bot-msg">
                {(m.queries?.length > 0 || m.sources?.length > 0) && (
                  <Sources queries={m.queries} sources={m.sources} />
                )}
                {(m.reasoning || (m.pending && thinking)) && (
                  <ThinkingBlock
                    text={m.reasoning}
                    streaming={m.pending && !m.content && thinking}
                    seconds={m.seconds}
                  />
                )}
                {m.content && <MarkdownStream text={m.content} streaming={m.pending} />}
                {m.pending && !m.content && !m.reasoning && (
                  <div className="typing"><span /><span /><span /></div>
                )}
                {m.error && <div className="msg-error">{m.error}</div>}
                {m.citations?.length > 0 && !m.pending && (
                  <div className="citations">
                    <div className="citations-title">参考来源</div>
                    <ol className="citations-list">
                      {m.citations.map((c, i) => (
                        <li key={c.url + i}>
                          <a href={c.url} target="_blank" rel="noreferrer">
                            {c.title || c.url}
                          </a>
                        </li>
                      ))}
                    </ol>
                  </div>
                )}
                {m.content && !m.pending && (
                  <div className="msg-actions">
                    <button onClick={() => navigator.clipboard.writeText(m.content)}>复制</button>
                  </div>
                )}
              </div>
            )
          )}
        </div>

        {error && <div className="banner-error">{error}</div>}

        <div className="composer">
          <div className="composer-box">
            <textarea
              ref={textareaRef}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={onKeyDown}
              placeholder="给 DeepSeek 发送消息"
              rows={1}
            />
            <div className="composer-tools">
              <button
                className={`pill ${thinking ? 'on' : ''}`}
                onClick={() => setThinking((v) => !v)}
              >
                <span className="dot" /> 深度思考
              </button>
              <button
                className={`pill ${webSearch ? 'on' : ''}`}
                disabled={!modelInfo.search}
                title={!modelInfo.search ? 'V4 Pro 不支持联网搜索' : ''}
                onClick={() => setWebSearch((v) => !v)}
              >
                <span className="dot" /> 联网搜索
              </button>
            </div>
            <div className="composer-right">
              <select value={model} onChange={(e) => setModel(e.target.value)} className="model-select">
                {MODELS.map((m) => (
                  <option key={m.id} value={m.id}>{m.label}</option>
                ))}
              </select>
              {streaming ? (
                <button className="send-btn stop" onClick={stop}>■</button>
              ) : (
                <button className="send-btn" onClick={send} disabled={!input.trim()}>↑</button>
              )}
            </div>
          </div>
          <div className="composer-tip">Enter 发送 · Shift + Enter 换行 · 内容由 AI 生成，请仔细甄别</div>
        </div>
      </main>
    </div>
  )
}
