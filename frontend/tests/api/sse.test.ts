import { describe, expect, it } from 'vitest'
import { ApiError } from '../../src/api/client'
import { askQuestion, type AnswerEvent } from '../../src/api/sse'
import { fakeFetch, jsonResponse } from '../fakeFetch'
import { chunked, frame } from '../stream'

const result = { id: 'm', role: 'assistant', content: 'Done' }
const stream =
  frame('started', { question_id: 'q', trace_id: 't' }) +
  frame('stage', { stage: 'generating' }) +
  frame('delta', { text: 'Héllo 🙂 ' }) +
  frame('delta', { text: 'there' }) +
  frame('result', result)

async function collect(): Promise<AnswerEvent[]> {
  const events: AnswerEvent[] = []
  await askQuestion('c 1', { content: 'Why?' }, (event) => events.push(event))
  return events
}

describe('answer stream', () => {
  it('sends the question and reports each event in order', async () => {
    const fetch = fakeFetch(() => chunked([stream]))

    const events = await collect()

    expect(events.map((event) => event.type)).toEqual([
      'started',
      'stage',
      'delta',
      'delta',
      'result',
    ])
    expect(events[2]).toEqual({ type: 'delta', data: { text: 'Héllo 🙂 ' } })
    const [url, init] = fetch.mock.calls[0] ?? []
    expect(url).toBe('/api/v1/conversations/c%201/messages')
    expect(init?.method).toBe('POST')
    expect(init?.body).toBe('{"content":"Why?"}')
  })

  it.each([1, 3, 7])('copes with text arriving %i bytes at a time', async (size) => {
    const bytes = new TextEncoder().encode(stream)
    const parts: Uint8Array[] = []
    for (let start = 0; start < bytes.length; start += size) {
      parts.push(bytes.slice(start, start + size))
    }
    fakeFetch(() => chunked(parts))

    const events = await collect()

    expect(events).toHaveLength(5)
    expect(events[2]).toEqual({ type: 'delta', data: { text: 'Héllo 🙂 ' } })
  })

  it('ends with the error the server reports', async () => {
    const error = { code: 'model_refused', message: 'Declined.', details: {}, trace_id: 't' }
    fakeFetch(() => chunked([frame('error', error)]))

    expect(await collect()).toEqual([{ type: 'error', data: error }])
  })

  it('throws the refusal sent before the stream', async () => {
    fakeFetch(() =>
      jsonResponse({ code: 'question_invalid', message: 'Too long.', trace_id: 't' }, 422),
    )

    await expect(collect()).rejects.toMatchObject({ code: 'question_invalid', status: 422 })
  })

  it('reports a stream that stops without an answer', async () => {
    fakeFetch(() => chunked([frame('delta', { text: 'half' })]))

    await expect(collect()).rejects.toBeInstanceOf(ApiError)
  })

  it('reports a connection that breaks', async () => {
    fakeFetch(() => chunked([frame('delta', { text: 'half' })], new Error('reset')))

    await expect(collect()).rejects.toMatchObject({ code: 'network_error' })
  })

  it('passes on an abort as it is', async () => {
    const controller = new AbortController()
    fakeFetch(() => {
      controller.abort()
      throw new DOMException('Aborted', 'AbortError')
    })

    await expect(
      askQuestion('c', { content: 'q' }, () => undefined, controller.signal),
    ).rejects.toMatchObject({ name: 'AbortError' })
  })
})
