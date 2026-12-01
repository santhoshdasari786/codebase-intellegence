import { ApiError, apiStream, type Schemas } from './client'

export type AnswerEvent =
  | { type: 'started'; data: Schemas['StartedData'] }
  | { type: 'stage'; data: Schemas['StageData'] }
  | { type: 'delta'; data: Schemas['DeltaData'] }
  | { type: 'result'; data: Schemas['Message'] }
  | { type: 'error'; data: Schemas['ErrorBody'] }

const NAMES: readonly string[] = ['started', 'stage', 'delta', 'result', 'error']

function parse(block: string): AnswerEvent | null {
  let name = ''
  const data: string[] = []
  for (const line of block.split('\n')) {
    if (line.startsWith('event: ')) name = line.slice(7)
    else if (line.startsWith('data: ')) data.push(line.slice(6))
  }
  if (!NAMES.includes(name)) return null
  // The server defines each event's data; see docs/reference/api.md.
  return { type: name, data: JSON.parse(data.join('\n')) as unknown } as AnswerEvent
}

/**
 * Ask a question and report the answer as it arrives. `EventSource` cannot send a body,
 * so the stream is read from `fetch`. Aborting `signal` stops the answer.
 *
 * Resolves after the single `result` or `error` event. Throws `ApiError` when the question
 * is refused or the stream breaks, and the abort error when aborted.
 */
export async function askQuestion(
  conversationId: string,
  question: Schemas['QuestionCreate'],
  onEvent: (event: AnswerEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const response = await apiStream(
    `/conversations/${encodeURIComponent(conversationId)}/messages`,
    question,
    signal,
  )
  const broken = () =>
    new ApiError(0, 'network_error', 'The connection was lost before the answer finished.')
  if (!response.body) throw broken()
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  try {
    for (;;) {
      const { done, value } = await reader.read()
      if (done) break
      buffer += value
      for (let end = buffer.indexOf('\n\n'); end >= 0; end = buffer.indexOf('\n\n')) {
        const event = parse(buffer.slice(0, end))
        buffer = buffer.slice(end + 2)
        if (!event) continue
        onEvent(event)
        if (event.type === 'result' || event.type === 'error') return
      }
    }
  } catch (error) {
    if (signal?.aborted) throw error
    throw broken()
  } finally {
    void reader.cancel().catch(() => undefined)
  }
  throw broken()
}
