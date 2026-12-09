'use client'

import { useState, type FormEvent } from 'react'
import { BrandMark } from '@/components/hisn/brand-mark'
import { Spinner } from '@/components/hisn/spinner'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { IS_SAMPLE_MODE, login, type HisnSession } from '@/lib/hisn-api'

type LoginFormProps = {
  notice: string | null
  onSignedIn: (session: HisnSession) => void
}

export function LoginForm({ notice, onSignedIn }: LoginFormProps) {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const trimmedUsername = username.trim()
    if (!trimmedUsername || !password) {
      setError('Enter your username and password.')
      return
    }

    setPending(true)
    setError(null)
    try {
      const response = await login(trimmedUsername, password)
      onSignedIn({
        token: response.access_token,
        username: trimmedUsername,
        expiresAt: Date.now() + response.expires_in * 1000,
      })
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : 'Sign-in failed. Try again.')
      setPending(false)
    }
  }

  return (
    <main className="flex min-h-dvh flex-col">
      <section className="bg-primary text-primary-foreground">
        <div className="mx-auto flex w-full max-w-sm flex-col gap-5 px-6 pt-16 pb-28">
          <BrandMark className="size-14 rounded-2xl bg-accent text-2xl text-accent-foreground shadow-none animate-pop" />
          <h1 className="flex animate-rise flex-col">
            <span lang="ar" dir="rtl" className="text-6xl leading-none font-semibold">
              حصن
            </span>
            <span className="mt-2 text-lg font-medium opacity-90">Hisn</span>
          </h1>
          <p className="animate-rise text-base leading-relaxed opacity-90" style={{ animationDelay: '120ms' }}>
            Ask your documents anything in English or Arabic, and get answers with page citations.
          </p>
        </div>
      </section>

      <div className="mx-auto -mt-16 w-full max-w-sm px-4 pb-12">
        <div className="flex animate-rise flex-col gap-4" style={{ animationDelay: '200ms' }}>
          {IS_SAMPLE_MODE && (
            <Alert>
              <AlertDescription>
                Preview mode: any username and password will sign in, and answers come from sample data. The Hisn backend is not connected.
              </AlertDescription>
            </Alert>
          )}

          {notice && (
            <Alert>
              <AlertDescription>{notice}</AlertDescription>
            </Alert>
          )}

          <form
            onSubmit={handleSubmit}
            noValidate
            className="flex flex-col gap-5 rounded-2xl border bg-card p-6 shadow-xl shadow-primary/10"
          >
            <h2 className="text-xl font-semibold tracking-tight">Sign in</h2>

            <div className="flex flex-col gap-2">
              <Label htmlFor="login-username">Username</Label>
              <Input
                id="login-username"
                name="username"
                type="text"
                autoComplete="username"
                value={username}
                onChange={(event) => setUsername(event.target.value)}
                aria-invalid={error ? true : undefined}
                className="h-11"
              />
            </div>

            <div className="flex flex-col gap-2">
              <Label htmlFor="login-password">Password</Label>
              <Input
                id="login-password"
                name="password"
                type="password"
                autoComplete="current-password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                aria-invalid={error ? true : undefined}
                className="h-11"
              />
            </div>

            {error && (
              <Alert variant="destructive">
                <AlertDescription>{error}</AlertDescription>
              </Alert>
            )}

            <Button type="submit" size="lg" className="h-11 w-full" disabled={pending}>
              {pending && <Spinner />}
              {pending ? 'Signing in…' : 'Sign in'}
            </Button>
          </form>
        </div>
      </div>
    </main>
  )
}
