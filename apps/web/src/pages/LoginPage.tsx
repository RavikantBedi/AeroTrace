import { useState, type FormEvent } from 'react'
import { Orbit } from 'lucide-react'
import { Navigate, useNavigate } from 'react-router-dom'

import { Button, Card, ErrorState, Input } from '@/components/ui'
import { useAuth } from '@/lib/auth/AuthContext'

export function LoginPage(): JSX.Element {
  const { status, login } = useAuth()
  const navigate = useNavigate()
  const [email, setEmail] = useState('admin@aerotrace.local')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)

  if (status === 'authenticated') return <Navigate to="/dashboard" replace />

  async function onSubmit(event: FormEvent): Promise<void> {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await login(email, password)
      navigate('/dashboard')
    } catch (caught) {
      setError(caught)
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="grid min-h-screen lg:grid-cols-[minmax(300px,1fr)_1.35fr]">
      <div className="flex flex-col justify-between gap-8 bg-sidebar px-7 py-8 text-white sm:px-12 lg:p-14">
        <div className="flex items-center gap-3 text-xl font-semibold tracking-tight">
          <span className="brand-mark">
            <Orbit size={22} aria-hidden="true" />
          </span>
          AeroTrace
        </div>
        <div className="max-w-md">
          <p className="text-3xl font-semibold leading-tight tracking-tight sm:text-4xl">
            Engineering workspace
          </p>
          <p className="mt-3 text-sm leading-relaxed text-slate-300">
            Flight test, configuration records and quality evidence in one place.
          </p>
        </div>
        <p className="text-xs font-medium text-amber-200">
          Synthetic data only. For engineering demonstration.
        </p>
      </div>
      <div className="flex items-center justify-center p-6 sm:p-12">
        <Card className="w-full max-w-sm">
          <h1 className="mb-1 text-2xl font-semibold tracking-tight">Sign in</h1>
          <p className="mb-5 text-sm text-muted-foreground">
            Use your AeroTrace workspace account.
          </p>
          <form className="space-y-4" onSubmit={onSubmit}>
            <label className="block text-sm font-medium">
              Email
              <Input
                className="mt-1.5"
                type="email"
                value={email}
                autoComplete="username"
                onChange={(event) => setEmail(event.target.value)}
                required
              />
            </label>
            <label className="block text-sm font-medium">
              Password
              <Input
                className="mt-1.5"
                type="password"
                value={password}
                autoComplete="current-password"
                onChange={(event) => setPassword(event.target.value)}
                required
              />
            </label>
            {error !== null && <ErrorState error={error} />}
            <Button type="submit" className="w-full" disabled={busy}>
              {busy ? 'Signing in…' : 'Sign in'}
            </Button>
          </form>
        </Card>
      </div>
    </main>
  )
}
