import type { ReactNode } from 'react'
import { SessionProvider } from '@/components/hisn/session-provider'

export default function HisnLayout({ children }: { children: ReactNode }) {
  return <SessionProvider>{children}</SessionProvider>
}
