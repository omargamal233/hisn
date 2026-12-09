'use client'

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'
import { SESSION_ENDED_MESSAGE, type HisnSession } from '@/lib/hisn-api'

type SessionContextValue = {
  session: HisnSession | null
  notice: string | null
  startSession: (session: HisnSession) => void
  endSession: (message?: string | null) => void
}

const SessionContext = createContext<SessionContextValue | null>(null)

export function SessionProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<HisnSession | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const startSession = useCallback((nextSession: HisnSession) => {
    setNotice(null)
    setSession(nextSession)
  }, [])

  const endSession = useCallback((message: string | null = null) => {
    setSession(null)
    setNotice(message)
  }, [])

  useEffect(() => {
    if (!session) return
    const msUntilExpiry = Math.max(session.expiresAt - Date.now(), 0)
    const timer = window.setTimeout(() => endSession(SESSION_ENDED_MESSAGE), msUntilExpiry)
    return () => window.clearTimeout(timer)
  }, [session, endSession])

  const value = useMemo(
    () => ({ session, notice, startSession, endSession }),
    [session, notice, startSession, endSession],
  )

  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>
}

export function useSession() {
  const value = useContext(SessionContext)
  if (!value) {
    throw new Error('useSession must be used inside SessionProvider')
  }
  return value
}
