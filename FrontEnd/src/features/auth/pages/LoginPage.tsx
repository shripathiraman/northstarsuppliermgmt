import { useState } from 'react'
import type { FormEvent } from 'react'
import { signIn, type LoginResponse } from '../services/auth'
import './LoginPage.css'

interface LoginPageProps {
  onAuthenticated: (session: LoginResponse) => void
}

function LoginPage({ onAuthenticated }: LoginPageProps) {
  const [email, setEmail] = useState('meera.iyer@northstar.test')
  const [password, setPassword] = useState('')
  const [errorMessage, setErrorMessage] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setErrorMessage(null)
    setSubmitting(true)

    try {
      const session = await signIn(email, password)
      onAuthenticated(session)
    } catch (error) {
      setErrorMessage(
        error instanceof Error ? error.message : 'Sign-in could not be completed.',
      )
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <main className="login-page">
      <form className="login-card" onSubmit={handleSubmit}>
        <div className="login-brand">
          <span className="login-brand__star" aria-hidden="true">
            ✦
          </span>
          <span>Northstar Contracts</span>
        </div>
        <h1>Sign in</h1>
        <p className="login-intro">
          Sign in to view your contract workspace and current counts.
        </p>

        {errorMessage && (
          <div className="login-error" role="alert">
            {errorMessage}
          </div>
        )}

        <label className="login-label" htmlFor="email">
          Work email
        </label>
        <input
          autoComplete="username"
          className="login-input"
          id="email"
          onChange={(event) => setEmail(event.target.value)}
          required
          type="email"
          value={email}
        />

        <label className="login-label" htmlFor="password">
          Password
        </label>
        <input
          autoComplete="current-password"
          className="login-input"
          id="password"
          onChange={(event) => setPassword(event.target.value)}
          required
          type="password"
          value={password}
        />

        <button className="login-submit" disabled={submitting} type="submit">
          {submitting ? 'Signing in…' : 'Sign in'}
        </button>
        <p className="login-footnote">
          Use a seeded account. Your session lasts one hour.
        </p>
      </form>
    </main>
  )
}

export default LoginPage
