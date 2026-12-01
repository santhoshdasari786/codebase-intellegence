import { useId, useState } from 'react'
import type { Message } from '../../api/conversations'
import type { OpenCitation } from '../../components/CitationButton'
import { Markdown } from '../../components/Markdown'
import { secondaryButton } from '../../components/styles'
import { AnswerTrace } from './AnswerTrace'
import { OUTCOMES, STAGES, TIPS } from './labels'
import type { Live } from './useAnswers'

const answerBox = 'rounded-xl border border-line bg-panel p-4 text-sm leading-relaxed'

export function QuestionMessage({
  content,
  status,
  failure,
  onRetry,
}: {
  content: string
  status: Message['status']
  failure: Live['failure']
  onRetry: (() => void) | undefined
}) {
  const ended = status === 'stopped' || status === 'failed'
  return (
    <article aria-label="Your question" className="ml-auto w-fit max-w-[85%]">
      <p className="rounded-xl bg-accent-soft px-4 py-2.5 text-sm break-words whitespace-pre-wrap">
        {content}
      </p>
      {failure ? (
        <div role="alert" className="mt-2 text-sm">
          <p className="text-danger">{failure.message}</p>
          {failure.reference && (
            <p className="text-xs break-all text-muted">Reference: {failure.reference}</p>
          )}
        </div>
      ) : (
        ended && (
          <p className="mt-1 text-sm text-muted">
            {status === 'stopped'
              ? 'Stopped before an answer was saved.'
              : 'No answer could be given.'}
          </p>
        )
      )}
      {(ended || failure) && onRetry && (
        <button type="button" onClick={onRetry} className={`${secondaryButton} mt-2`}>
          Retry
        </button>
      )}
    </article>
  )
}

export function AnswerMessage({
  message,
  conversationId,
  onCite,
  onOpenPath,
}: {
  message: Message
  conversationId: string
  onCite: OpenCitation
  onOpenPath: (path: string, trigger: HTMLButtonElement) => void
}) {
  const traceId = useId()
  const [explained, setExplained] = useState(false)
  const outcome = message.outcome ? OUTCOMES[message.outcome] : null
  const notices = [
    message.search_limited &&
      'Search was limited because a search service did not respond, or the index was built with another model. Re-indexing may help.',
    message.truncated && 'The answer reached its length limit and was cut short.',
    message.history_trimmed && 'Earlier turns were not used, because the conversation is long.',
  ].filter((notice) => typeof notice === 'string')

  return (
    <article aria-label="Answer" className={answerBox}>
      {outcome && (
        <p
          className={`mb-1 w-fit rounded-full border px-2.5 py-0.5 text-xs font-medium ${outcome.style}`}
        >
          {outcome.label}
        </p>
      )}
      {notices.map((notice) => (
        <p key={notice} className="my-2 rounded-md bg-warning-soft px-3 py-2 text-xs">
          {notice}
        </p>
      ))}
      <Markdown
        content={message.content}
        citations={message.citations}
        unsupported={message.unsupported_spans}
        onCite={onCite}
      />
      {message.tips.length > 0 && (
        <ul className="mt-2 list-disc pl-5 text-muted">
          {message.tips.map((tip) => (
            <li key={tip}>{TIPS[tip]}</li>
          ))}
        </ul>
      )}
      {message.closest_files.length > 0 && (
        <div className="mt-3">
          <p className="text-xs font-medium text-muted">Closest files</p>
          <ul className="mt-1 flex flex-wrap gap-1.5">
            {message.closest_files.map((path) => (
              <li key={path} className="max-w-full">
                <button
                  type="button"
                  onClick={(event) => {
                    onOpenPath(path, event.currentTarget)
                  }}
                  className="max-w-full rounded border border-line bg-canvas px-2 py-0.5 text-left font-mono text-xs break-all text-accent hover:border-accent"
                >
                  {path}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
      <button
        type="button"
        aria-expanded={explained}
        aria-controls={explained ? traceId : undefined}
        onClick={() => {
          setExplained((open) => !open)
        }}
        className="mt-3 text-xs font-medium text-muted underline underline-offset-2 hover:text-ink"
      >
        How this was found
      </button>
      {explained && (
        <AnswerTrace id={traceId} conversationId={conversationId} messageId={message.id} />
      )}
    </article>
  )
}

export function LiveAnswer({ answer }: { answer: Live }) {
  return (
    <article aria-label="Answer being written" className={`${answerBox} border-dashed`}>
      <p className="mb-1 w-fit rounded-full bg-warning-soft px-2.5 py-0.5 text-xs font-medium text-warning">
        Unverified: sources are checked when writing ends
      </p>
      <p className="flex items-center gap-2 text-xs text-muted">
        <span
          aria-hidden="true"
          className="size-3 animate-spin rounded-full border-2 border-line border-t-accent motion-reduce:animate-none"
        />
        {answer.stage ? STAGES[answer.stage] : 'Starting'}…
      </p>
      {answer.text && <Markdown content={answer.text} />}
    </article>
  )
}
