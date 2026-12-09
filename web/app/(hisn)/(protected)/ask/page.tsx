import type { Metadata } from 'next'
import { AskRoute } from '@/components/hisn/route-views'

export const metadata: Metadata = {
  title: 'Ask | Hisn',
}

export default function AskPage() {
  return <AskRoute />
}
