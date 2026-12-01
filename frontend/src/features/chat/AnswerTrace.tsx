import { useQuery } from '@tanstack/react-query'
import { getAnswerTrace } from '../../api/conversations'
import { ErrorState } from '../../components/ErrorState'
import { Loading } from '../../components/Loading'
import { AnswerTraceView } from './AnswerTraceView'

/** "How this was found" for one saved answer, read when it is opened. */
export function AnswerTrace({
  id,
  conversationId,
  messageId,
}: {
  id: string
  conversationId: string
  messageId: string
}) {
  const query = useQuery({
    queryKey: ['trace', conversationId, messageId],
    queryFn: ({ signal }) => getAnswerTrace(conversationId, messageId, signal),
    // A saved answer's record never changes.
    staleTime: Infinity,
  })
  return (
    <section
      id={id}
      aria-label="How this was found"
      className="mt-3 rounded-lg border border-line bg-canvas p-3 text-sm"
    >
      {query.data ? (
        <AnswerTraceView trace={query.data} />
      ) : query.isError ? (
        <ErrorState error={query.error} onRetry={() => void query.refetch()} />
      ) : (
        <Loading />
      )}
    </section>
  )
}
