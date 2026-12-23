import { useState } from 'react'
import { auth } from './api'
import LoginPage from './components/LoginPage'
import ChatApp from './components/ChatApp'

export default function PromptApp() {
  const [user, setUser] = useState(() => (auth.token ? auth.username : null))

  const logout = () => {
    auth.clear()
    setUser(null)
  }

  return user ? (
    <ChatApp username={user} onLogout={logout} />
  ) : (
    <LoginPage onAuthed={(name) => setUser(name)} />
  )
}
