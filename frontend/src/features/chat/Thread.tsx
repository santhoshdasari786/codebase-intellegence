import { useInfiniteQuery } from '@tanstack/react-query'
import { Fragment, useEffect, useRef } from 'react'
import { ApiError } from '../../api/client'
import { listMessages, type Message } from '../../api/conversations'
import type { OpenCitation } from '../../components/CitationButton'
import { EmptyState } from '../../components/EmptyState'
import { ErrorState } from '../../components/ErrorState'
import { Loading } from '../../components/Loading'
import { secondaryButton } from '../../components/styles'
import { AnswerMessage, LiveAnswer, QuestionMessage } from './Messages'
import { type Live, messagesKey } from './useAnswers'

interface Props {
  conversationId: string
  live: Live | undefined
  onRetry: ((question: Message) => void) | undefined
  onCite: OpenCitation
  onOpenPath: (path: string, trigger: HTMLButtonElement) => void
}

export function Thread({ conversationId, live, onRetry, onCite, onOpenPath }: Props) {
  const running = live?.running ?? false
  const list = useInfiniteQuery({
    queryKey: messagesKey(conversationId),
    queryFn: ({ pageParam, signal }) => listMessages(conversationId, pageParam, signal),
    initialPageParam: null as string | null,
    getNextPageParam: (last) => last.next_cursor ?? undefined,
    // A question this screen is not following may still be answered or stopped.
    refetchInterval: (query) =>
      !running &&
      query.state.data?.pages.some((page) => page.items.some((m) => m.status === 'pending'))
        ? 1000
        : false,
  })
  const messages = (list.data?.pages.flatMap((page) => page.items) ?? []).toReversed()
  const end = useRef<HTMLDivElement>(null)

  // A new message or a starting answer is brought into view.
  const newest = messages.at(-1)?.id
  useEffect(() => {
    const element = end.current
    if (element && 'scrollIntoView' in element) element.scrollIntoView({ block: 'nearest' })
  }, [newest, running])

  if (list.isPending) return <Loading />
  if (list.isError && messages.length === 0) {
    return list.error instanceof ApiError && list.error.status === 404 ? (
      <EmptyState title="That conversation does not exist." />
    ) : (
      <ErrorState error={list.error} onRetry={() => void list.refetch()} />
    )
  }

  const known = messages.some((message) => message.id === live?.questionId)
  return (
    <div className="space-y-4">
      {list.hasNextPage && (
        <button
          type="button"
          onClick={() => void list.fetchNextPage()}
          disabled={list.isFetchingNextPage}
          className={`${secondaryButton} mx-auto block`}
        >
          {list.isFetchingNextPage ? 'Loading…' : 'Load older messages'}
        </button>
      )}
      {messages.map((message) => {
        if (message.role === 'assistant') {
          return (
            <AnswerMessage
              key={message.id}
              message={message}
              conversationId={conversationId}
              onCite={onCite}
              onOpenPath={onOpenPath}
            />
          )
        }
        const mine = message.id === live?.questionId ? live : undefined
        return (
          <Fragment key={message.id}>
            <QuestionMessage
              content={message.content}
              status={mine?.running ? 'pending' : message.status}
              failure={mine?.failure ?? null}
              onRetry={
                onRetry && !running
                  ? () => {
                      onRetry(message)
                    }
                  : undefined
              }
            />
            {mine?.running && <LiveAnswer answer={mine} />}
          </Fragment>
        )
      })}
      {live && !known && (
        <>
          <QuestionMessage
            content={live.question}
            status="pending"
            failure={live.failure}
            onRetry={undefined}
          />
          {live.running && <LiveAnswer answer={live} />}
        </>
      )}
      <div ref={end} />
    </div>
  )
}
