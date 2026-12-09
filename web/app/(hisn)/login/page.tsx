import type { Metadata } from 'next'
import { LoginRoute } from '@/components/hisn/route-views'

export const metadata: Metadata = {
  title: 'Sign in | Hisn',
}

export default function LoginPage() {
  return <LoginRoute />
}
