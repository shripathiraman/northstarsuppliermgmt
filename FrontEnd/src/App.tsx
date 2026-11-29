import { useCallback, useState } from 'react'
import LoginPage from './features/auth/pages/LoginPage'
import type { LoginResponse } from './features/auth/services/auth'
import WorkspacePage from './features/workspace/pages/WorkspacePage'

function App() {
  const [session, setSession] = useState<LoginResponse | null>(null)
  const clearSession = useCallback(() => setSession(null), [])

  if (!session) {
    return <LoginPage onAuthenticated={setSession} />
  }

  return (
    <WorkspacePage
      accessToken={session.access_token}
      onUnauthorized={clearSession}
      user={session.user}
    />
  )
}

export default App
