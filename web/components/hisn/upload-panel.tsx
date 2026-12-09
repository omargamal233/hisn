'use client'

import { useEffect, useRef, useState, type ChangeEvent, type DragEvent, type FormEvent } from 'react'
import { Spinner } from '@/components/hisn/spinner'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  HisnApiError,
  listDocumentGroups,
  MAX_TITLE_LENGTH,
  uploadDocument,
  validatePdfFile,
  type DocumentGroup,
  type UploadResponse,
} from '@/lib/hisn-api'
import { cn } from '@/lib/utils'

type UploadPanelProps = {
  token: string
  onSessionExpired: () => void
}

export function UploadPanel({ token, onSessionExpired }: UploadPanelProps) {
  const fileInputRef = useRef<HTMLInputElement>(null)
  const [file, setFile] = useState<File | null>(null)
  const [isDragging, setIsDragging] = useState(false)
  const [fileError, setFileError] = useState<string | null>(null)
  const [groupInput, setGroupInput] = useState('')
  const [groupError, setGroupError] = useState<string | null>(null)
  const [groups, setGroups] = useState<DocumentGroup[]>([])
  const [groupsLoading, setGroupsLoading] = useState(true)
  const [groupsError, setGroupsError] = useState<string | null>(null)
  const [title, setTitle] = useState('')
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [uploaded, setUploaded] = useState<UploadResponse | null>(null)

  useEffect(() => {
    let active = true
    setGroupsLoading(true)
    setGroupsError(null)
    listDocumentGroups(token)
      .then((availableGroups) => {
        if (!active) return
        setGroups(availableGroups)
        setGroupInput(availableGroups[0] ? String(availableGroups[0].id) : '')
      })
      .catch((caught) => {
        if (!active) return
        if (caught instanceof HisnApiError && caught.status === 401) {
          onSessionExpired()
          return
        }
        setGroupsError(caught instanceof Error ? caught.message : 'Could not load document groups.')
      })
      .finally(() => {
        if (active) setGroupsLoading(false)
      })
    return () => {
      active = false
    }
  }, [token, onSessionExpired])

  function acceptFile(selected: File | null) {
    setUploaded(null)
    setError(null)
    if (!selected) {
      setFile(null)
      setFileError(null)
      return
    }
    const problem = validatePdfFile(selected)
    setFileError(problem)
    setFile(problem ? null : selected)
  }

  function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    acceptFile(event.target.files?.[0] ?? null)
  }

  function handleDrop(event: DragEvent<HTMLLabelElement>) {
    event.preventDefault()
    setIsDragging(false)
    const dropped = event.dataTransfer.files[0]
    if (dropped) acceptFile(dropped)
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const groupId = Number(groupInput)
    const fileProblem = validatePdfFile(file)
    setFileError(fileProblem)
    setGroupError(!Number.isSafeInteger(groupId) || !groups.some((group) => group.id === groupId)
      ? 'Choose one of your available document groups.'
      : null)
    if (!file || fileProblem || !Number.isSafeInteger(groupId) || !groups.some((group) => group.id === groupId)) return

    setPending(true)
    setError(null)
    setUploaded(null)
    try {
      const response = await uploadDocument(token, { file, groupId, title: title.trim() })
      setUploaded(response)
      setFile(null)
      setTitle('')
      if (fileInputRef.current) fileInputRef.current.value = ''
    } catch (caught) {
      if (caught instanceof HisnApiError && caught.status === 401) {
        onSessionExpired()
        return
      }
      setError(caught instanceof Error ? caught.message : 'The upload failed. Try again.')
    } finally {
      setPending(false)
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <form
        onSubmit={handleSubmit}
        noValidate
        className="flex animate-rise flex-col gap-6 rounded-2xl border bg-card p-5 shadow-lg shadow-primary/5 sm:p-6"
      >
        <div className="flex flex-col gap-2">
          <label
            htmlFor="pdf-file"
            onDragOver={(event) => {
              event.preventDefault()
              setIsDragging(true)
            }}
            onDragLeave={() => setIsDragging(false)}
            onDrop={handleDrop}
            className={cn(
              'flex cursor-pointer flex-col items-center justify-center gap-2 rounded-2xl border-2 border-dashed px-6 py-10 text-center transition-all duration-200 has-[:focus-visible]:ring-3 has-[:focus-visible]:ring-ring/50',
              isDragging
                ? 'scale-[1.01] border-primary bg-accent'
                : 'border-input bg-muted/60 hover:border-primary/60 hover:bg-accent/40',
            )}
          >
            <span
              aria-hidden="true"
              className="flex size-12 items-center justify-center rounded-full bg-primary text-sm font-semibold text-primary-foreground"
            >
              {file ? 'PDF' : '+'}
            </span>
            <span dir="auto" className="max-w-full text-base font-semibold break-all">
              {file ? file.name : 'Drop a PDF here or choose a file'}
            </span>
            <span className="text-sm text-muted-foreground tabular-nums">
              {file ? formatFileSize(file.size) : 'PDF only, up to 20 MB'}
            </span>
          </label>
          <input
            ref={fileInputRef}
            id="pdf-file"
            name="file"
            type="file"
            accept="application/pdf,.pdf"
            onChange={handleFileChange}
            aria-invalid={fileError ? true : undefined}
            className="sr-only"
          />
          {fileError && (
            <p role="alert" className="text-sm text-destructive">
              {fileError}
            </p>
          )}
        </div>

        <div className="grid gap-6 sm:grid-cols-2">
          <div className="flex flex-col gap-2">
            <Label htmlFor="group-id">Document group</Label>
            <select
              id="group-id"
              name="group_id"
              disabled={groupsLoading || groups.length === 0}
              value={groupInput}
              onChange={(event) => {
                setGroupInput(event.target.value)
                setGroupError(null)
              }}
              aria-invalid={groupError ? true : undefined}
              aria-describedby="group-id-hint"
              className="border-input bg-background text-foreground focus-visible:border-ring focus-visible:ring-ring/50 h-11 w-full rounded-md border px-3 text-sm shadow-xs outline-none focus-visible:ring-3 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <option value="">{groupsLoading ? 'Loading your groups…' : 'Choose a group'}</option>
              {groups.map((group) => (
                <option key={group.id} value={group.id}>
                  {group.name}
                </option>
              ))}
            </select>
            <p id="group-id-hint" className="text-sm text-muted-foreground">
              Upload access is limited to groups assigned to your account.
            </p>
            {groupsError && <p role="alert" className="text-sm text-destructive">{groupsError}</p>}
            {!groupsLoading && !groupsError && groups.length === 0 && (
              <p className="text-sm text-muted-foreground">Your account has no document groups assigned.</p>
            )}
            {groupError && (
              <p role="alert" className="text-sm text-destructive">
                {groupError}
              </p>
            )}
          </div>

          <div className="flex flex-col gap-2">
            <Label htmlFor="document-title">Title (optional)</Label>
            <Input
              id="document-title"
              name="title"
              dir="auto"
              maxLength={MAX_TITLE_LENGTH}
              value={title}
              onChange={(event) => setTitle(event.target.value)}
              placeholder="Defaults to the file name"
              aria-describedby="document-title-hint"
              className="h-11 text-start"
            />
            <p id="document-title-hint" className="text-sm text-muted-foreground">
              Up to {MAX_TITLE_LENGTH} characters. Shown in citations.
            </p>
          </div>
        </div>

        <Button type="submit" size="lg" className="h-11 w-full sm:w-auto" disabled={pending || groupsLoading || groups.length === 0 || Boolean(groupsError)}>
          {pending && <Spinner />}
          {pending ? 'Uploading…' : 'Upload and index'}
        </Button>
      </form>

      <div aria-live="polite" className="flex flex-col gap-4">
        {pending && (
          <div className="flex flex-col gap-2">
            <div aria-hidden="true" className="h-1.5 w-full overflow-hidden rounded-full bg-muted">
              <div className="skeleton-shimmer h-full w-full" />
            </div>
            <p className="text-sm text-muted-foreground">
              Uploading and indexing. Large files can take a while; keep this tab open.
            </p>
          </div>
        )}
        {error && (
          <Alert variant="destructive">
            <AlertDescription>{error}</AlertDescription>
          </Alert>
        )}
        {uploaded && <UploadSummary upload={uploaded} />}
      </div>
    </div>
  )
}

function UploadSummary({ upload }: { upload: UploadResponse }) {
  const needsReview = upload.quarantined_chunks > 0
  const reviewCount = upload.quarantined_chunks === 1
    ? '1 section was'
    : `${upload.quarantined_chunks} sections were`

  return (
    <section
      aria-labelledby="upload-summary-heading"
      className="flex animate-rise flex-col gap-5 rounded-2xl border bg-card p-5 shadow-lg shadow-primary/5 sm:p-6"
    >
      <div className="flex items-center gap-3">
        <span
          aria-hidden="true"
          className="flex size-10 shrink-0 animate-pop items-center justify-center rounded-full bg-primary text-primary-foreground"
        >
          <svg viewBox="0 0 24 24" className="size-5" fill="none" stroke="currentColor" strokeWidth={2.5} strokeLinecap="round" strokeLinejoin="round">
            <path d="M5 12.5l4.5 4.5L19 7.5" />
          </svg>
        </span>
        <div className="min-w-0">
          <h2 id="upload-summary-heading" className="text-lg font-semibold">
            Document indexed
          </h2>
          <p dir="auto" className="truncate text-sm text-muted-foreground">
            {upload.title}
          </p>
        </div>
      </div>

      <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        <Stat label="Pages" value={String(upload.pages)} />
        <Stat label="Sections" value={String(upload.chunks)} />
        <Stat label="Document ID" value={String(upload.document_id)} />
      </dl>

      {needsReview && (
        <Alert className="border-warning bg-warning/15 text-foreground">
          <AlertTitle>Review recommended</AlertTitle>
          <AlertDescription className="text-foreground">
            {reviewCount} quarantined because it contains text that resembles instructions to the assistant.
            Review the original document before relying on its answers.
          </AlertDescription>
        </Alert>
      )}
    </section>
  )
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex flex-col gap-1 rounded-xl bg-muted p-3">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="text-xl font-semibold tabular-nums break-all">{value}</dd>
    </div>
  )
}

function formatFileSize(bytes: number) {
  const megabyte = 1024 * 1024
  if (bytes < megabyte) return `${Math.max(1, Math.round(bytes / 1024))} KB`
  return `${(bytes / megabyte).toFixed(1)} MB`
}
