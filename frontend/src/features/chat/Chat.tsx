import { useQuery } from '@tanstack/react-query'
import { useCallback, useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import { useLocation, useNavigate, useParams } from 'react-router'
import { getSystemInfo, type Schemas } from '../../api/client'
import { createConversation, type Message } from '../../api/conversations'
import type { OpenCitation } from '../../components/CitationButton'
import { useReadyRepository } from '../repositories/useReadyRepository'
import { readAskAbout } from './askAbout'
import { Composer } from './Composer'
import { Conversations } from './Conversations'
import { type Filters, NO_FILTERS } from './filters'
import { STAGES } from './labels'
import { SourcePanel, type SourceTarget } from './SourcePanel'
import { Suggestions } from './Suggestions'
import { Thread } from './Thread'
import { useAnswers } from './useAnswers'

export function Chat() {
  const repository = useReadyRepository()
  const { conversationId } = useParams()
  const navigate = useNavigate()
  const about = readAskAbout(useLocation().state)
  const { live, ended, ask, stop, clear } = useAnswers()
  const input = useRef<HTMLTextAreaElement>(null)
  const trigger = useRef<HTMLButtonElement>(null)
  const [draft, setDraft] = useState(about?.question ?? '')
  const [endpoint, setEndpoint] = useState(about)
  const [filters, setFilters] = useState<Filters>(NO_FILTERS)
  const [sending, setSending] = useState(false)
  const [refusal, setRefusal] = useState<unknown>(null)
  // The source belongs to the conversation it was opened in.
  const [opened, setOpened] = useState<{ in: string; target: SourceTarget } | null>(null)
  const source = opened && opened.in === conversationId ? opened.target : null
  const system = useQuery({
    queryKey: ['system'],
    queryFn: ({ signal }) => getSystemInfo(signal),
  })

  const current = conversationId ? live[conversationId] : undefined
  const missing = system.data && !system.data.questions_enabled ? system.data.missing_settings : []
  const disabled = !system.data || missing.length > 0

  async function send(question: Schemas['QuestionCreate'], fromBox: boolean) {
    setSending(true)
    setRefusal(null)
    try {
      let id = conversationId
      if (!id) {
        id = (await createConversation(repository.id)).id
        await navigate(`/repositories/${repository.id}/chat/${id}`, { replace: true })
      }
      await ask(id, question)
      if (fromBox) {
        setDraft('')
        setEndpoint(null)
      }
    } catch (error) {
      setRefusal(error)
    } finally {
      setSending(false)
    }
  }

  const closeSource = useCallback(() => {
    flushSync(() => {
      setOpened(null)
    })
    trigger.current?.focus()
  }, [])

  const show = useCallback(
    (target: SourceTarget, button: HTMLButtonElement) => {
      if (conversationId === undefined) return
      trigger.current = button
      setOpened({ in: conversationId, target })
    },
    [conversationId],
  )

  const cite: OpenCitation = useCallback(
    (citation, button) => {
      show(
        {
          path: citation.file_path,
          fileId: citation.file_id,
          lines: { start: citation.line_start, end: citation.line_end },
          ...(citation.stale ? { excerpt: citation.excerpt } : {}),
        },
        button,
      )
    },
    [show],
  )

  const openPath = useCallback(
    (path: string, button: HTMLButtonElement) => {
      show({ path, fileId: null }, button)
    },
    [show],
  )

  const status = current?.running
    ? current.stage
      ? STAGES[current.stage]
      : 'Starting'
    : current?.failure
      ? 'The question failed.'
      : ended && ended.id === conversationId
        ? ended.text
        : ''

  return (
    <div
      className={`grid items-start gap-6 lg:grid-cols-[14rem_minmax(0,1fr)] ${source ? 'xl:grid-cols-[13rem_minmax(0,1fr)_minmax(0,1fr)]' : ''}`}
    >
      <Conversations
        repositoryId={repository.id}
        onDeleted={(id) => {
          clear(id)
          if (id === conversationId) {
            setOpened(null)
            void navigate(`/repositories/${repository.id}/chat`)
          }
        }}
      />
      <div className="min-w-0 space-y-4">
        {missing.length > 0 && (
          <div className="rounded-xl border border-warning/50 bg-warning-soft px-4 py-3 text-sm">
            <p className="font-medium">Questions are turned off until these settings are set:</p>
            <ul className="mt-1">
              {missing.map((name) => (
                <li key={name}>
                  <code className="break-all">{name}</code>
                </li>
              ))}
            </ul>
          </div>
        )}
        {conversationId ? (
          <Thread
            key={conversationId}
            conversationId={conversationId}
            live={current}
            onRetry={
              disabled
                ? undefined
                : (message: Message) => {
                    clear(conversationId)
                    void send({ content: message.content, filters, retry_of: message.id }, false)
                  }
            }
            onCite={cite}
            onOpenPath={openPath}
          />
        ) : (
          <Suggestions
            questions={repository.current.suggested_questions}
            onChoose={(text) => {
              flushSync(() => {
                setDraft(text)
              })
              input.current?.focus()
            }}
          />
        )}
        <p role="status" aria-label="Answer status" className="sr-only">
          {status}
        </p>
        <Composer
          inputRef={input}
          value={draft}
          onChange={setDraft}
          onSend={() => {
            const about = endpoint ? { endpoint_id: endpoint.endpointId } : {}
            void send({ content: draft, filters, ...about }, true)
          }}
          onStop={() => {
            if (conversationId) stop(conversationId)
          }}
          running={current?.running ?? false}
          sending={sending}
          disabled={disabled}
          limit={system.data?.limits.max_question_chars ?? 2000}
          languages={Object.keys(repository.current.languages)}
          filters={filters}
          onFilters={setFilters}
          endpoint={endpoint?.label ?? null}
          onClearEndpoint={() => {
            setEndpoint(null)
          }}
          error={refusal}
        />
      </div>
      {source && (
        <SourcePanel
          repositoryId={repository.id}
          version={repository.current.indexed_at}
          target={source}
          onClose={closeSource}
        />
      )}
    </div>
  )
}
