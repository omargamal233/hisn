'use client'

import Link from 'next/link'
import { usePathname, useRouter } from 'next/navigation'
import { useEffect, type ReactNode } from 'react'
import { BrandMark } from '@/components/hisn/brand-mark'
import { useSession } from '@/components/hisn/session-provider'
import { Button } from '@/components/ui/button'
import { IS_SAMPLE_MODE } from '@/lib/hisn-api'
import { cn } from '@/lib/utils'

const NAV_ITEMS = [
  { href: '/ask', label: 'Ask' },
  { href: '/upload', label: 'Upload PDF' },
] as const

export function AppShell({ children }: { children: ReactNode }) {
  const { session, endSession } = useSession()
  const router = useRouter()
  const pathname = usePathname()

  useEffect(() => {
    if (!session) router.replace('/login')
  }, [session, router])

  if (!session) return null

  return (
    <div className="flex min-h-dvh flex-col">
      <header className="sticky top-0 z-10 border-b bg-background/85 backdrop-blur-md">
        <div className="mx-auto flex w-full max-w-3xl items-center justify-between gap-4 px-4 py-3">
          <div className="flex min-w-0 items-center gap-3">
            <BrandMark className="size-9 text-lg" />
            <div className="min-w-0">
              <p className="text-sm leading-tight font-semibold">Hisn</p>
              <p className="truncate text-xs text-muted-foreground">
                {session.username}
                {IS_SAMPLE_MODE ? ' · sample data' : ''}
              </p>
            </div>
          </div>
          <Button
            variant="ghost"
            size="sm"
            className="shrink-0 text-muted-foreground hover:text-foreground"
            onClick={() => endSession(null)}
          >
            Sign out
          </Button>
        </div>

        <nav aria-label="Main" className="mx-auto w-full max-w-3xl px-4 pb-3">
          <ul className="inline-flex rounded-full bg-muted p-1">
            {NAV_ITEMS.map((item) => {
              const current = pathname === item.href
              return (
                <li key={item.href}>
                  <Link
                    href={item.href}
                    aria-current={current ? 'page' : undefined}
                    className={cn(
                      'inline-flex h-8 items-center rounded-full px-4 text-sm font-medium transition-all duration-200 focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none',
                      current
                        ? 'bg-card text-primary shadow-sm'
                        : 'text-muted-foreground hover:text-foreground',
                    )}
                  >
                    {item.label}
                  </Link>
                </li>
              )
            })}
          </ul>
        </nav>
      </header>

      <main className="mx-auto w-full max-w-3xl flex-1 px-4 py-8">{children}</main>
    </div>
  )
}
