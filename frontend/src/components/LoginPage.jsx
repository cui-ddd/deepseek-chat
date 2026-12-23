import { useState } from 'react'
import { api, auth } from '../api'

export default function LoginPage({ onAuthed }) {
  const [mode, setMode] = useState('login') // login | register
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  const submit = async (e) => {
    e.preventDefault()
    setError('')
    if (username.trim().length < 3) return setError('用户名至少 3 个字符')
    if (password.length < 6) return setError('密码至少 6 位')
    setLoading(true)
    try {
      const fn = mode === 'login' ? api.login : api.register
      const data = await fn(username.trim(), password)
      auth.save(data.access_token, data.username)
      onAuthed(data.username)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="login-wrap">
      <div className="login-card">
        <div className="brand">
          <span className="brand-mark">◈</span>
          <h1>DeepSeek</h1>
        </div>
        <p className="login-sub">{mode === 'login' ? '登录以继续你的对话' : '创建账号，开始探索'}</p>

        <form onSubmit={submit}>
          <label>
            用户名
            <input
              autoFocus
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="至少 3 个字符"
              autoComplete="username"
            />
          </label>
          <label>
            密码
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="至少 6 位"
              autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
            />
          </label>

          {error && <div className="form-error">{error}</div>}

          <button className="primary-btn" disabled={loading}>
            {loading ? '处理中…' : mode === 'login' ? '登录' : '注册并登录'}
          </button>
        </form>

        <div className="switch-line">
          {mode === 'login' ? '还没有账号？' : '已经有账号？'}
          <button
            type="button"
            className="link-btn"
            onClick={() => {
              setMode(mode === 'login' ? 'register' : 'login')
              setError('')
            }}
          >
            {mode === 'login' ? '注册' : '去登录'}
          </button>
        </div>
      </div>
    </div>
  )
}
