import type { Schemas } from '../src/api/client'
import { fakeFetch, jsonResponse } from './fakeFetch'

type Repository = Schemas['Repository']

export const systemInfo: Schemas['SystemInfo'] = {
  llm_model: 'claude-opus-5-5',
  embedding_model: 'voyage-code-4',
  sends_code_externally: true,
  questions_enabled: true,
  missing_settings: [],
  limits: {
    max_zip_bytes: 100 * 1024 * 1024,
    max_extracted_bytes: 500 * 1024 * 1024,
    max_archive_files: 10000,
    max_indexable_files: 2000,
    max_file_bytes: 1024 * 1024,
    max_expansion_ratio: 100,
    max_question_chars: 2000,
  },
  supported_languages: ['python', 'javascript', 'typescript'],
  supported_frameworks: ['fastapi', 'flask', 'express'],
}

interface RepositoryValues extends Partial<Omit<Repository, 'current' | 'latest_job'>> {
  current?: Partial<Schemas['VersionSummary']>
  latest_job?: Partial<Schemas['JobStatus']>
}

export function repository({ current, latest_job, ...values }: RepositoryValues = {}): Repository {
  return {
    id: '1',
    name: 'owner/repo',
    source_type: 'github',
    source_url: 'https://github.com/owner/repo',
    ref: null,
    state: 'queued',
    created_at: '2026-12-01T10:00:00Z',
    ...values,
    current: current
      ? {
          revision: 'abcdef1234567890',
          indexed_at: '2026-12-01T10:05:00Z',
          languages: {},
          files_indexed: 0,
          skipped: {},
          symbols: 0,
          endpoints: 0,
          dependencies: 0,
          redactions: 0,
          parse_problems: 0,
          suggested_questions: [],
          ...current,
        }
      : null,
    latest_job: {
      id: 'job',
      kind: 'index',
      status: 'queued',
      stage: null,
      progress_done: 0,
      progress_total: 0,
      error: null,
      ...latest_job,
    },
  }
}

interface Options {
  system?: Schemas['SystemInfo']
  repositories?: Repository[]
  pageSize?: number
  /** Replace the answer to an add request. */
  add?: () => Response | Promise<Response>
  /** Replace the answer to a list request; `null` keeps the normal answer. */
  list?: () => Response | null
  /** Replace the answer to a delete request. */
  remove?: () => Response
  /** Replace the answer to a request for one repository. */
  detail?: () => Response
  /** Replace the answer to a retry. */
  reindex?: () => Response
  skipped?: Schemas['SkippedFile'][]
}

interface Recorded {
  method: string
  url: string
  json?: unknown
  form?: FormData
}

/** A small in-memory stand-in for the backend. */
export function fakeApi(options: Options = {}) {
  let stored = [...(options.repositories ?? [])]
  const seen: Recorded[] = []

  fakeFetch((url, init) => {
    const method = init.method ?? 'GET'
    const record: Recorded = { method, url }
    if (typeof init.body === 'string') record.json = JSON.parse(init.body) as unknown
    if (init.body instanceof FormData) record.form = init.body
    seen.push(record)

    const { pathname, searchParams } = new URL(url, 'http://localhost')
    if (pathname === '/api/v1/system') return jsonResponse(options.system ?? systemInfo)
    if (method === 'GET' && pathname === '/api/v1/repositories') {
      const replaced = options.list?.()
      if (replaced) return replaced
      const start = Number(searchParams.get('cursor') ?? 0)
      const end = start + (options.pageSize ?? 30)
      return jsonResponse({
        items: stored.slice(start, end),
        next_cursor: end < stored.length ? String(end) : null,
      })
    }
    const [, id, action] = /^\/api\/v1\/repositories\/([^/]+)(\/.*)?$/.exec(pathname) ?? []
    const found = stored.find((item) => item.id === id)
    if (method === 'GET' && id !== undefined && action === undefined) {
      if (options.detail) return options.detail()
      return found
        ? jsonResponse(found)
        : jsonResponse({ code: 'not_found', message: 'Not found.', trace_id: 't' }, 404)
    }
    if (method === 'GET' && action === '/skipped-files') {
      const reason = searchParams.get('reason')
      const matching = (options.skipped ?? []).filter(
        (item) => reason === null || item.reason === reason,
      )
      const start = Number(searchParams.get('cursor') ?? 0)
      const end = start + (options.pageSize ?? 30)
      return jsonResponse({
        items: matching.slice(start, end),
        next_cursor: end < matching.length ? String(end) : null,
      })
    }
    if (method === 'POST' && action?.startsWith('/reindex') && found) {
      if (options.reindex) return options.reindex()
      const queued = { ...found, state: 'queued' as const, latest_job: repository().latest_job }
      stored = stored.map((item) => (item.id === id ? queued : item))
      return jsonResponse(queued, 202)
    }
    if (method === 'POST') {
      if (options.add) return options.add()
      const name =
        record.form !== undefined ? (record.form.get('name') as string) || 'demo' : 'owner/repo'
      const added = repository({ id: `new-${stored.length}`, name })
      stored = [added, ...stored]
      return jsonResponse(added, 202)
    }
    if (method === 'DELETE') {
      const replaced = options.remove?.()
      if (replaced && replaced.status !== 404) return replaced
      stored = stored.filter((item) => !pathname.endsWith(`/${item.id}`))
      return replaced ?? new Response(null, { status: 204 })
    }
    return jsonResponse({ code: 'not_found', message: 'Not found.', trace_id: 't' }, 404)
  })

  return {
    requests: (method: string, url?: string) =>
      seen.filter((item) => item.method === method && (url === undefined || item.url === url)),
  }
}
