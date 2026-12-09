import type { Metadata } from 'next'
import { UploadRoute } from '@/components/hisn/route-views'

export const metadata: Metadata = {
  title: 'Upload PDF | Hisn',
}

export default function UploadPage() {
  return <UploadRoute />
}
