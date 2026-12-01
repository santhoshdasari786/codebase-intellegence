/** A small stand-in for the backend's chat, trace and file routes. */

import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { expect } from 'vitest'
import { App } from '../src/app/App'
import { createQueryClient } from '../src/app/queryClient'
import { routes } from '../src/app/routes'
import type { Schemas } from '../src/api/client'
import { repository, systemInfo } from './fakeApi'
import { fakeFetch, jsonResponse } from './fakeFetch'
import { chunked, frame } from './stream'

type Message = Schemas['Message']

export const ready = repository({
  state: 'ready',
  current: {
    files_indexed: 3,
    languages: { python: 2, typescript: 1 },
    suggested_questions: ['How is `POST /login` handled?', 'Where is `greet` used?'],
  },
  latest_job: { status: 'succeeded', stage: 'publishing' },
})

export const AUTH = 'import hashlib\n\ndef verify(password):\n    return True\n\n# end\n'

export function message(values: Partial<Message> = {}): Message {
  return {
    id: 'a1',
    role: 'assistant',
    content: 'Passwords are checked by `verify`.',
    status: 'done',
    outcome: 'answered',
    citations: [],
    unsupported_spans: [],
    closest_files: [],
    tips: [],
    truncated: false,
    search_limited: false,
    history_trimmed: false,
    created_at: '2026-12-01T10:00:00Z',
    ...values,
  }
}

export function question(values: Partial<Message> = {}): Message {
  return message({
    id: 'q1',
    role: 'user',
    content: 'How are passwords checked?',
    outcome: null,
    ...values,
  })
}

export function cited(values: Partial<Schemas['Citation']> = {}): Message {
  const content = 'Passwords are checked by `verify`.'
  return message({
    content,
    citations: [
      {
        ordinal: 1,
        answer_start: 0,
        answer_end: content.length,
        file_path: 'app/auth.py',
        file_id: 'file-auth',
        line_start: 3,
        line_end: 4,
        excerpt: 'def verify(password):\n    return True',
        stale: false,
        ...values,
      },
    ],
  })
}

export const trace: Schemas['AnswerTrace'] = {
  message_id: 'a1',
  plan: {
    query: 'password checking',
    identifiers: ['verify'],
    filters: { languages: ['python'], path_prefix: null, file_kinds: [], symbol_kinds: [] },
    intent: 'code',
  },
  candidates: [
    {
      path: 'app/auth.py',
      line_start: 1,
      line_end: 6,
      methods: ['exact', 'semantic'],
      rank: 1,
      score: 0.91234,
      used: true,
    },
    {
      path: 'docs/guide.md',
      line_start: 1,
      line_end: 3,
      methods: ['keyword'],
      rank: 2,
      score: null,
      used: false,
    },
  ],
  citation_check: { kept: 1, removed: 2, unsupported_blocks: 0 },
  usage: [
    { service: 'embedding', model: 'voyage-code-4', input_tokens: 11, output_tokens: 0 },
    { service: 'answer', model: 'claude-opus-5-5', input_tokens: 2243, output_tokens: 860 },
  ],
  estimated_cost_usd: '0.026304',
  timings_ms: { retrieving: 920, generating: 9928, total: 10869 },
}

/** One scripted reply to a question. */
export interface Reply {
  /** Sent at once. */
  frames?: string[]
  /** Replaces the stream, for a refusal before it starts. */
  response?: Response
  /** Keep the stream open until the request is aborted. */
  hold?: boolean
  /** What the conversation holds once the reply is over. */
  saved?: Message[]
}

export function answered(answer: Message, asked = question()): Reply {
  return {
    frames: [
      frame('started', { question_id: asked.id, trace_id: 't' }),
      frame('stage', { stage: 'generating' }),
      frame('delta', { text: answer.content }),
      frame('result', answer),
    ],
    saved: [asked, answer],
  }
}

interface Options {
  system?: Schemas['SystemInfo']
  repository?: Schemas['Repository']
  conversations?: Schemas['Conversation'][]
  /** Oldest first, by conversation. */
  messages?: Record<string, Message[]>
  replies?: Reply[]
  pageSize?: number
}

export function conversation(id: string, title: string): Schemas['Conversation'] {
  return { id, repository_id: '1', title, updated_at: '2026-12-01T10:00:00Z' }
}

export function openChat(options: Options = {}, path = '/repositories/1/chat') {
  let conversations = [...(options.conversations ?? [])]
  const messages: Record<string, Message[]> = { ...options.messages }
  const replies = [...(options.replies ?? [])]
  const asked: Schemas['QuestionCreate'][] = []
  const changes: { method: string; path: string; body: unknown }[] = []
  const aborted: boolean[] = []
  const found = options.repository ?? ready

  fakeFetch((url, init) => {
    const method = init.method ?? 'GET'
    const { pathname, searchParams } = new URL(url, 'http://localhost')
    const route = pathname.replace('/api/v1', '')
    const body = typeof init.body === 'string' ? (JSON.parse(init.body) as unknown) : undefined
    if (method !== 'GET') changes.push({ method, path: route, body })

    if (route === '/system') return jsonResponse(options.system ?? systemInfo)
    if (route === '/repositories/1') return jsonResponse(found)
    if (route === '/repositories/1/files') {
      return jsonResponse({
        files: [
          { id: 'file-auth', path: 'app/auth.py', language: 'python', parse_status: 'parsed' },
        ],
      })
    }
    if (route === '/repositories/1/files/file-auth') {
      return jsonResponse({
        id: 'file-auth',
        path: 'app/auth.py',
        language: 'python',
        parse_status: 'parsed',
        content: AUTH,
        line_count: 6,
        redaction_count: 0,
        symbols: [],
      })
    }
    if (route === '/repositories/1/conversations') {
      if (method === 'POST') {
        const added = conversation(`c${conversations.length + 1}`, 'New conversation')
        conversations = [added, ...conversations]
        return jsonResponse(added, 201)
      }
      return jsonResponse({ items: conversations, next_cursor: null })
    }
    const [, id, rest] = /^\/conversations\/([^/]+)(\/.*)?$/.exec(route) ?? []
    if (id !== undefined && rest === undefined) {
      if (method === 'PATCH') {
        const title = (body as { title: string }).title
        conversations = conversations.map((c) => (c.id === id ? { ...c, title } : c))
        return jsonResponse(conversations.find((c) => c.id === id))
      }
      if (method === 'DELETE') {
        conversations = conversations.filter((c) => c.id !== id)
        return new Response(null, { status: 204 })
      }
    }
    if (id !== undefined && rest === '/messages') {
      if (!conversations.some((c) => c.id === id)) {
        return jsonResponse({ code: 'not_found', message: 'Not found.', trace_id: 't' }, 404)
      }
      if (method === 'GET') {
        const newest = [...(messages[id] ?? [])].reverse()
        const start = Number(searchParams.get('cursor') ?? 0)
        const end = start + (options.pageSize ?? 30)
        return jsonResponse({
          items: newest.slice(start, end),
          next_cursor: end < newest.length ? String(end) : null,
        })
      }
      asked.push(body as Schemas['QuestionCreate'])
      const reply = replies.shift() ?? answered(cited())
      if (reply.response) return reply.response
      const before = messages[id] ?? []
      if (reply.hold) {
        const waiting = question({
          content: (body as { content: string }).content,
          status: 'pending',
        })
        messages[id] = [...before, waiting]
        const stream = new ReadableStream<Uint8Array>({
          start(controller) {
            const encoder = new TextEncoder()
            for (const part of reply.frames ?? []) controller.enqueue(encoder.encode(part))
            init.signal?.addEventListener('abort', () => {
              aborted.push(true)
              messages[id] = [...before, { ...waiting, status: 'stopped' }]
              controller.error(new DOMException('Aborted', 'AbortError'))
            })
          },
        })
        return new Response(stream)
      }
      const replaced = new Set((reply.saved ?? []).map((item) => item.id))
      messages[id] = [...before.filter((item) => !replaced.has(item.id)), ...(reply.saved ?? [])]
      return chunked(reply.frames ?? [])
    }
    if (id !== undefined && rest?.endsWith('/trace')) return jsonResponse(trace)
    return jsonResponse({ code: 'not_found', message: 'Not found.', trace_id: 't' }, 404)
  })

  const router = createMemoryRouter(routes, { initialEntries: [path] })
  render(<App router={router} queryClient={createQueryClient({ retry: false })} />)
  const user = userEvent.setup()
  /** The question box, once the settings are known and it can be typed in. */
  const box = async () => {
    const found = await screen.findByRole('textbox', { name: 'Your question' })
    await waitFor(() => {
      expect(found).toBeEnabled()
    })
    return found
  }

  return {
    user,
    router,
    asked,
    changes,
    aborted,
    box,
    async send(text: string) {
      await user.type(await box(), text)
      await user.click(screen.getByRole('button', { name: 'Send' }))
    },
  }
}
