'use client'

import { useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { AnswerResult, AnswerSkeleton } from '@/components/hisn/answer-result'
import { Spinner } from '@/components/hisn/spinner'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import {
  askQuestion,
  HisnApiError,
  MAX_QUESTION_LENGTH,
  MAX_RESULTS,
  MIN_RESULTS,
  type QueryResponse,
} from '@/lib/hisn-api'

type AskPanelProps = {
  token: string
  onSessionExpired: () => void
}

type AskedQuestion = {
  question: string
  response: QueryResponse
}

const SUGGESTED_QUESTIONS = [
  'How long must service providers retain system logs under the Cybercrime Law?',
  'What is the penalty for unauthorized access to an information system?',
  'How many days can a consumer return a product without giving a reason?',
  'What annual leave does a worker receive in the first and later years?',
  'ما مدة الاحتفاظ بسجلات النظام المعلوماتي وفق قانون مكافحة جرائم تقنية المعلومات؟',
]

export function AskPanel({ token, onSessionExpired }: AskPanelProps) {
  const textareaRef = useRef<HTMLTextAreaElement>(null)
  const [question, setQuestion] = useState('')
  const [resultsInput, setResultsInput] = useState(String(5))
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [fieldError, setFieldError] = useState<string | null>(null)
  const [asked, setAsked] = useState<AskedQuestion | null>(null)

  const trimmedQuestion = question.trim()

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const resultCount = Number(resultsInput)
    if (!Number.isInteger(resultCount) || resultCount < MIN_RESULTS || resultCount > MAX_RESULTS) {
      setFieldError(`Enter a whole number from ${MIN_RESULTS} to ${MAX_RESULTS}.`)
      return
    }
    if (!trimmedQuestion) return

    setFieldError(null)
    setError(null)
    setAsked(null)
    setPending(true)
    try {
      const response = await askQuestion(token, trimmedQuestion, resultCount)
      setAsked({ question: trimmedQuestion, response })
    } catch (caught) {
      if (caught instanceof HisnApiError && caught.status === 401) {
        onSessionExpired()
        return
      }
      setError(caught instanceof Error ? caught.message : 'The question could not be answered. Try again.')
    } finally {
      setPending(false)
    }
  }

  function handleQuestionKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    const isSubmitShortcut = event.key === 'Enter' && (event.metaKey || event.ctrlKey)
    const isComposing = event.nativeEvent.isComposing || event.keyCode === 229
    if (isSubmitShortcut && !isComposing) {
      event.preventDefault()
      event.currentTarget.form?.requestSubmit()
    }
  }

  function applySuggestion(suggestion: string) {
    setQuestion(suggestion)
    textareaRef.current?.focus()
  }

  return (
    <div className="flex flex-col gap-6">
      <form
        onSubmit={handleSubmit}
        noValidate
        className="flex animate-rise flex-col gap-5 rounded-2xl border bg-card p-5 shadow-lg shadow-primary/5 sm:p-6"
      >
        <div className="flex flex-col gap-2">
          <Label htmlFor="question">Question</Label>
          <Textarea
            ref={textareaRef}
            id="question"
            name="question"
            dir="auto"
            rows={4}
            maxLength={MAX_QUESTION_LENGTH}
            aria-required="true"
            aria-describedby="question-hint"
            placeholder="Ask about your documents, in English or Arabic"
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
            onKeyDown={handleQuestionKeyDown}
            className="min-h-28 resize-none text-start text-base"
          />
          <p id="question-hint" className="text-sm text-muted-foreground">
            {question.length}/{MAX_QUESTION_LENGTH} characters. Press Ctrl or Command with Enter to ask.
          </p>
        </div>

        <div role="group" aria-label="Suggested questions" className="flex flex-wrap gap-2">
          {SUGGESTED_QUESTIONS.map((suggestion) => (
            <button
              key={suggestion}
              type="button"
              dir="auto"
              onClick={() => applySuggestion(suggestion)}
              className="rounded-full border bg-background px-3 py-1.5 text-start text-sm transition-colors duration-200 hover:border-primary hover:bg-accent hover:text-accent-foreground focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none"
            >
              {suggestion}
            </button>
          ))}
        </div>

        <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
          <div className="flex flex-col gap-2 sm:w-44">
            <Label htmlFor="results-count">Passages to consider</Label>
            <Input
              id="results-count"
              name="k"
              type="number"
              inputMode="numeric"
              min={MIN_RESULTS}
              max={MAX_RESULTS}
              step={1}
              value={resultsInput}
              onChange={(event) => {
                setResultsInput(event.target.value)
                setFieldError(null)
              }}
              aria-invalid={fieldError ? true : undefined}
              aria-describedby="results-hint"
              className="h-11"
            />
            <p id="results-hint" className="text-sm text-muted-foreground">
              {MIN_RESULTS} to {MAX_RESULTS}. Higher values search more passages.
            </p>
            {fieldError && (
              <p role="alert" className="text-sm text-destructive">
                {fieldError}
              </p>
            )}
          </div>

          <Button
            type="submit"
            size="lg"
            className="h-11 w-full sm:w-auto sm:min-w-40"
            disabled={pending || !trimmedQuestion}
          >
            {pending && <Spinner />}
            {pending ? 'Searching…' : 'Ask'}
          </Button>
        </div>
      </form>

      <div aria-live="polite" className="flex flex-col gap-4">
        {error && (
          <Alert variant="destructive">
            <AlertDescription>{error}</AlertDescription>
          </Alert>
        )}
        {pending && <AnswerSkeleton />}
        {asked && <AnswerResult question={asked.question} response={asked.response} />}
      </div>
    </div>
  )
}
