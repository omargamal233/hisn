import type { Citation, QueryResponse } from '@/lib/hisn-api'
import { cn } from '@/lib/utils'

type AnswerResultProps = {
  question: string
  response: QueryResponse
}

export function AnswerResult({ question, response }: AnswerResultProps) {
  const { citations } = response
  const hasNoCitations = response.found && citations.length === 0

  return (
    <article
      aria-labelledby="answer-heading"
      className="flex animate-rise flex-col gap-6 rounded-2xl border bg-card p-5 shadow-lg shadow-primary/5 sm:p-6"
    >
      <header className="flex flex-col gap-3">
        <span
          className={cn(
            'inline-flex w-fit items-center gap-2 rounded-full px-3 py-1 text-sm font-medium',
            response.found ? 'bg-primary text-primary-foreground' : 'bg-muted text-muted-foreground',
          )}
        >
          <span
            aria-hidden="true"
            className={cn('size-2 rounded-full', response.found ? 'bg-accent' : 'bg-muted-foreground')}
          />
          {response.found ? 'Answer found' : 'Not found in your documents'}
        </span>
        <p dir="auto" className="text-start text-sm text-muted-foreground">
          {question}
        </p>
      </header>

      <div className="flex flex-col gap-3">
        <h2 id="answer-heading" className="text-xs font-semibold tracking-wider text-primary uppercase">
          Answer
        </h2>
        <p
          dir="auto"
          className="border-s-4 border-accent ps-4 text-start text-base leading-loose whitespace-pre-wrap text-pretty"
        >
          {response.answer || 'No answer text was returned.'}
        </p>
        {hasNoCitations && (
          <p className="text-sm text-muted-foreground">
            No source citations were returned for this answer. Check the original document before relying on it.
          </p>
        )}
      </div>

      {citations.length > 0 && (
        <div className="flex flex-col gap-3">
          <h2 className="text-xs font-semibold tracking-wider text-primary uppercase">Sources</h2>
          <ol className="grid gap-3 sm:grid-cols-2">
            {citations.map((citation, index) => (
              <CitationItem key={`${index}-${citation.title ?? ''}-${citation.page ?? ''}`} citation={citation} index={index} />
            ))}
          </ol>
        </div>
      )}
    </article>
  )
}

export function AnswerSkeleton() {
  return (
    <section aria-busy="true" className="flex flex-col gap-4 rounded-2xl border bg-card p-5 sm:p-6">
      <p className="sr-only">Searching your documents</p>
      <div aria-hidden="true" className="flex flex-col gap-3">
        <div className="skeleton-shimmer h-7 w-40 rounded-full" />
        <div className="skeleton-shimmer h-4 w-full rounded-md" />
        <div className="skeleton-shimmer h-4 w-11/12 rounded-md" />
        <div className="skeleton-shimmer h-4 w-2/3 rounded-md" />
      </div>
    </section>
  )
}

function CitationItem({ citation, index }: { citation: Citation; index: number }) {
  const hasPage = citation.page !== null && citation.page !== ''

  return (
    <li className="animate-rise" style={{ animationDelay: `${index * 80 + 150}ms` }}>
      <div className="flex items-center gap-3 rounded-xl border bg-background p-3 transition-all duration-200 hover:-translate-y-0.5 hover:border-primary/40 hover:shadow-md">
        <span
          aria-hidden="true"
          className="flex size-9 shrink-0 items-center justify-center rounded-full bg-accent text-sm font-semibold text-accent-foreground tabular-nums"
        >
          {index + 1}
        </span>
        <span className="flex min-w-0 flex-col">
          <span dir="auto" className="line-clamp-2 text-start text-sm font-medium break-words">
            {citation.title || 'Untitled document'}
          </span>
          <span className="text-xs text-muted-foreground tabular-nums">
            {hasPage ? `Page ${citation.page}` : 'Page unknown'}
          </span>
        </span>
      </div>
    </li>
  )
}
