'use client'

import { useEffect } from 'react'
import { useRouter } from 'next/navigation'
import { AskPanel } from '@/components/hisn/ask-panel'
import { LoginForm } from '@/components/hisn/login-form'
import { UploadPanel } from '@/components/hisn/upload-panel'
import { useSession } from '@/components/hisn/session-provider'
import { SESSION_ENDED_MESSAGE } from '@/lib/hisn-api'

export function LoginRoute() {
  const { session, notice, startSession } = useSession()
  const router = useRouter()

  useEffect(() => {
    if (session) router.replace('/ask')
  }, [session, router])

  if (session) return null
  return <LoginForm notice={notice} onSignedIn={startSession} />
}

export function AskRoute() {
  const { session, endSession } = useSession()
  if (!session) return null

  return (
    <>
      <header className="mb-6 flex animate-rise flex-col gap-1">
        <p className="text-xs font-semibold tracking-wider text-primary uppercase">Your documents</p>
        <h1 className="text-3xl font-semibold tracking-tight text-balance">Ask a question</h1>
      </header>
      <AskPanel token={session.token} onSessionExpired={() => endSession(SESSION_ENDED_MESSAGE)} />
    </>
  )
}

export function UploadRoute() {
  const { session, endSession } = useSession()
  if (!session) return null

  return (
    <>
      <header className="mb-6 flex animate-rise flex-col gap-1">
        <p className="text-xs font-semibold tracking-wider text-primary uppercase">Your library</p>
        <h1 className="text-3xl font-semibold tracking-tight text-balance">Upload a PDF</h1>
      </header>
      <UploadPanel token={session.token} onSessionExpired={() => endSession(SESSION_ENDED_MESSAGE)} />
    </>
  )
}
