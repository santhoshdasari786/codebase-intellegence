/** A small stand-in for the backend's file, symbol, endpoint and dependency routes. */

import { render } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { App } from '../src/app/App'
import { createQueryClient } from '../src/app/queryClient'
import { routes } from '../src/app/routes'
import type { Schemas } from '../src/api/client'
import { systemInfo } from './fakeApi'
import { AUTH, ready } from './fakeChat'
import { fakeFetch, jsonResponse } from './fakeFetch'

const node = (id: string, path: string, language: string | null = 'python') => ({
  id,
  path,
  language,
  parse_status: 'parsed' as const,
})

export const files = [
  node('f-readme', 'README.md', 'md'),
  node('f-auth', 'app/auth.py'),
  node('f-main', 'app/main.py'),
  node('f-deep', 'app/util/text helpers.py'),
]

export const symbol: Schemas['Symbol'] = {
  id: 's1',
  name: 'verify',
  qualified_name: 'verify',
  kind: 'function',
  file_id: 'f-auth',
  path: 'app/auth.py',
  line_start: 3,
  line_end: 4,
}

export const endpoint: Schemas['Endpoint'] = {
  id: 'e1',
  framework: 'fastapi',
  method: 'POST',
  path: '/login',
  resolved: true,
  handler: 'login',
  file_id: 'f-main',
  file_path: 'app/main.py',
  line_start: 8,
  line_end: 10,
}

export const dependency: Schemas['Dependency'] = {
  id: 'd1',
  name: 'fastapi',
  ecosystem: 'pypi',
  constraint: '>=0.115',
  scope: 'runtime',
  manifest_path: 'pyproject.toml',
  manifest_file_id: 'f-manifest',
  line_start: 5,
  line_end: 5,
}

const reference = (values: Partial<Schemas['ImportRef']>): Schemas['ImportRef'] => ({
  file_id: 'f-main',
  path: 'app/main.py',
  line_start: 3,
  line_end: 3,
  raw_target: 'app.auth',
  resolution: 'file',
  target_file_id: 'f-auth',
  target_path: 'app/auth.py',
  ...values,
})

interface Options {
  files?: Schemas['FileNode'][]
  symbols?: Schemas['Symbol'][]
  endpoints?: Schemas['Endpoint'][]
  dependencies?: Schemas['Dependency'][]
  fail?: string
}

export function openExplore(path: string, options: Options = {}) {
  const seen: URL[] = []
  fakeFetch((url) => {
    const address = new URL(url, 'http://localhost')
    seen.push(address)
    const route = address.pathname.replace('/api/v1', '')
    const search = address.searchParams
    if (options.fail !== undefined && route.endsWith(options.fail)) {
      return jsonResponse(
        { code: 'internal_error', message: 'Something broke.', trace_id: 'ref-1' },
        500,
      )
    }
    if (route === '/system') return jsonResponse(systemInfo)
    if (route === '/repositories/1') return jsonResponse(ready)
    const page = (items: unknown[]) => jsonResponse({ items, next_cursor: null })
    if (route === '/repositories/1/files') return jsonResponse({ files: options.files ?? files })
    if (route === '/repositories/1/symbols') {
      const q = search.get('q') ?? ''
      return page((options.symbols ?? [symbol]).filter((item) => item.name.includes(q)))
    }
    if (route === '/repositories/1/endpoints') {
      const q = search.get('q') ?? ''
      const method = search.get('method')
      const items = (options.endpoints ?? [endpoint]).filter(
        (item) => item.path.includes(q) && (method === null || item.method === method),
      )
      return jsonResponse({
        items,
        next_cursor: null,
        supported_frameworks: ['fastapi', 'flask', 'express'],
      })
    }
    if (route === '/repositories/1/dependencies') return page(options.dependencies ?? [dependency])
    if (route === '/repositories/1/dependencies/d1/files') {
      return page([reference({ raw_target: 'fastapi', resolution: 'package', target_path: null })])
    }
    if (route.endsWith('/relationships')) {
      return jsonResponse({
        imports: [
          reference({ path: 'app/auth.py', raw_target: 'hashlib', resolution: 'stdlib' }),
          reference({
            path: 'app/auth.py',
            raw_target: './missing',
            resolution: 'unresolved',
            target_file_id: null,
            target_path: null,
            line_start: 2,
            line_end: 2,
          }),
        ],
        imported_by: [reference({})],
      })
    }
    const [, id] = /^\/repositories\/1\/files\/([^/]+)$/.exec(route) ?? []
    const found = (options.files ?? files).find((item) => item.id === id)
    if (found) {
      return jsonResponse({
        ...found,
        content: AUTH,
        line_count: 6,
        redaction_count: found.id === 'f-auth' ? 1 : 0,
        symbols: found.id === 'f-auth' ? [symbol] : [],
      })
    }
    return jsonResponse({ code: 'not_found', message: 'Not found.', trace_id: 't' }, 404)
  })
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  render(<App router={router} queryClient={createQueryClient({ retry: false })} />)
  return { router, user: userEvent.setup(), seen }
}
