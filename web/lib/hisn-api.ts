export const HISN_API_PATH = '/api/hisn'
export const MAX_PDF_BYTES = 20 * 1024 * 1024
export const MAX_QUESTION_LENGTH = 4000
export const MIN_RESULTS = 1
export const MAX_RESULTS = 10
export const MAX_TITLE_LENGTH = 200
export const SESSION_ENDED_MESSAGE = 'Your session has ended. Sign in again to continue.'

/** Sample responses are opt-in; normal development uses the real Hisn API. */
export const IS_SAMPLE_MODE = process.env.NEXT_PUBLIC_HISN_SAMPLE_MODE === 'true'

const SAMPLE_TOKEN = 'sample-token'
const SAMPLE_SESSION_SECONDS = 30 * 60
const SAMPLE_LATENCY_MS = 600
const SAMPLE_PAGE_BYTES = 100 * 1024
const SAMPLE_CITATIONS: Citation[] = [
  { title: 'Sample policy handbook', page: 3 },
  { title: 'Sample policy handbook', page: 12 },
  { title: 'Sample onboarding guide', page: 1 },
]

const MAX_DETAIL_LENGTH = 300

export type HisnSession = {
  token: string
  username: string
  expiresAt: number
}

export type LoginResponse = {
  access_token: string
  expires_in: number
}

export type Citation = {
  title: string | null
  page: number | string | null
}

export type QueryResponse = {
  found: boolean
  answer: string
  citations: Citation[]
}

export type UploadResponse = {
  document_id: number
  title: string
  filename: string
  pages: number
  chunks: number
  quarantined_chunks: number
}

export type DocumentGroup = {
  id: number
  name: string
}

export class HisnApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = 'HisnApiError'
    this.status = status
  }
}

const FALLBACK_MESSAGES: Record<number, string> = {
  401: 'Your session is no longer valid. Sign in again.',
  403: 'You do not have permission to do this.',
  413: 'The file is too large to upload.',
  415: 'That file type is not supported.',
  422: 'Some input is invalid. Check the form and try again.',
  429: 'Too many requests. Wait a moment and try again.',
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

function unexpectedResponse(): HisnApiError {
  return new HisnApiError(502, 'The Hisn service returned an unexpected response.')
}

function detailText(detail: unknown): string | null {
  if (typeof detail === 'string') {
    return detail.trim().slice(0, MAX_DETAIL_LENGTH) || null
  }
  if (Array.isArray(detail)) {
    const messages = detail.flatMap((item) =>
      isRecord(item) && typeof item.msg === 'string' ? [item.msg] : [],
    )
    return messages.length > 0 ? messages.join('; ').slice(0, MAX_DETAIL_LENGTH) : null
  }
  return null
}

function errorMessage(status: number, detail: string | null): string {
  if (detail) return detail
  if (status >= 500) {
    return 'The Hisn service is unavailable. Check that the backend is running and try again.'
  }
  return FALLBACK_MESSAGES[status] ?? `The request failed (HTTP ${status}).`
}

async function send(endpoint: string, init: RequestInit, token?: string): Promise<unknown> {
  const headers = new Headers(init.headers)
  headers.set('Accept', 'application/json')
  if (token) {
    headers.set('Authorization', `Bearer ${token}`)
  }

  let response: Response
  try {
    response = await fetch(`${HISN_API_PATH}/${endpoint}`, {
      ...init,
      headers,
      cache: 'no-store',
    })
  } catch {
    throw new HisnApiError(0, 'Could not reach the Hisn service. Check your connection and try again.')
  }

  const body: unknown = await response.json().catch(() => null)
  if (!response.ok) {
    const detail = isRecord(body) ? detailText(body.detail) : null
    throw new HisnApiError(response.status, errorMessage(response.status, detail))
  }
  return body
}

function toLoginResponse(body: unknown): LoginResponse {
  if (
    !isRecord(body) ||
    typeof body.access_token !== 'string' ||
    typeof body.expires_in !== 'number'
  ) {
    throw unexpectedResponse()
  }
  return { access_token: body.access_token, expires_in: body.expires_in }
}

function toQueryResponse(body: unknown): QueryResponse {
  if (!isRecord(body) || typeof body.answer !== 'string') {
    throw unexpectedResponse()
  }
  const citations: Citation[] = Array.isArray(body.citations)
    ? body.citations.filter(isRecord).map((citation) => ({
        title: typeof citation.title === 'string' ? citation.title : null,
        page:
          typeof citation.page === 'number' || typeof citation.page === 'string'
            ? citation.page
            : null,
      }))
    : []
  return { found: body.found === true, answer: body.answer, citations }
}

function toUploadResponse(body: unknown): UploadResponse {
  if (!isRecord(body) || typeof body.document_id !== 'number') {
    throw unexpectedResponse()
  }
  return {
    document_id: body.document_id,
    title: String(body.title ?? ''),
    filename: String(body.filename ?? ''),
    pages: Number(body.pages ?? 0),
    chunks: Number(body.chunks ?? 0),
    quarantined_chunks: Number(body.quarantined_chunks ?? 0),
  }
}

function toGroupsResponse(body: unknown): DocumentGroup[] {
  if (!isRecord(body) || !Array.isArray(body.groups)) {
    throw unexpectedResponse()
  }
  return body.groups.flatMap((group) => {
    if (
      !isRecord(group) ||
      typeof group.id !== 'number' ||
      !Number.isSafeInteger(group.id) ||
      group.id < 1 ||
      typeof group.name !== 'string'
    ) {
      return []
    }
    return [{ id: group.id, name: group.name }]
  })
}

function pauseForSample(): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, SAMPLE_LATENCY_MS))
}

function sampleAnswer(k: number): QueryResponse {
  return {
    found: true,
    answer:
      'Sample answer. This placeholder text appears in preview mode because the Hisn backend is not connected. إجابة تجريبية تظهر في وضع المعاينة لأن خدمة حصن غير متصلة.',
    citations: SAMPLE_CITATIONS.slice(0, k),
  }
}

function sampleUpload(file: File, title: string): UploadResponse {
  const pages = Math.max(1, Math.ceil(file.size / SAMPLE_PAGE_BYTES))
  return {
    document_id: 1,
    title: title || file.name.replace(/\.pdf$/i, ''),
    filename: file.name,
    pages,
    chunks: pages * 3,
    quarantined_chunks: 0,
  }
}

export async function listDocumentGroups(token: string): Promise<DocumentGroup[]> {
  if (IS_SAMPLE_MODE) {
    await pauseForSample()
    return [
      { id: 1, name: 'HR' },
      { id: 2, name: 'Compliance' },
      { id: 3, name: 'Consumer Affairs' },
      { id: 4, name: 'Health' },
    ]
  }
  return toGroupsResponse(await send('groups', { method: 'GET' }, token))
}

export async function login(username: string, password: string): Promise<LoginResponse> {
  if (IS_SAMPLE_MODE) {
    await pauseForSample()
    return { access_token: SAMPLE_TOKEN, expires_in: SAMPLE_SESSION_SECONDS }
  }
  const body = await send('login', {
    method: 'POST',
    body: new URLSearchParams({ username, password }),
  })
  return toLoginResponse(body)
}

export async function askQuestion(token: string, question: string, k: number): Promise<QueryResponse> {
  if (IS_SAMPLE_MODE) {
    await pauseForSample()
    return sampleAnswer(k)
  }
  const body = await send(
    'query',
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question, k }),
    },
    token,
  )
  return toQueryResponse(body)
}

export async function uploadDocument(
  token: string,
  input: { file: File; groupId: number; title: string },
): Promise<UploadResponse> {
  if (IS_SAMPLE_MODE) {
    await pauseForSample()
    return sampleUpload(input.file, input.title)
  }
  const form = new FormData()
  form.append('file', input.file)
  form.append('group_id', String(input.groupId))
  if (input.title) {
    form.append('title', input.title)
  }
  const body = await send('upload', { method: 'POST', body: form }, token)
  return toUploadResponse(body)
}

export function validatePdfFile(file: File | null): string | null {
  if (!file) return 'Choose a PDF file to upload.'
  const looksLikePdf = file.type === 'application/pdf' || file.name.toLowerCase().endsWith('.pdf')
  if (!looksLikePdf) return 'Choose a PDF file.'
  if (file.size === 0) return 'The selected file is empty.'
  if (file.size > MAX_PDF_BYTES) return 'The PDF is larger than the 20 MB limit.'
  return null
}

export function parseGroupId(value: string): number | null {
  const trimmed = value.trim()
  if (!/^\d+$/.test(trimmed)) return null
  const id = Number(trimmed)
  return Number.isSafeInteger(id) && id > 0 ? id : null
}
