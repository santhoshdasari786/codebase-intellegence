import { describe, expect, it } from 'vitest'
import { ApiError, apiRequest, getSystemInfo } from '../../src/api/client'
import { fakeFetch, jsonResponse } from '../fakeFetch'

const errorBody = {
  code: 'duplicate_repository',
  message: 'This repository has already been added.',
  details: { repository_id: 'abc' },
  trace_id: 'trace-1',
}

async function failure(promise: Promise<unknown>): Promise<ApiError> {
  const error: unknown = await promise.then(
    () => undefined,
    (reason: unknown) => reason,
  )
  expect(error).toBeInstanceOf(ApiError)
  return error as ApiError
}

describe('apiRequest', () => {
  it('calls the API base path and returns the body', async () => {
    const mock = fakeFetch(() => jsonResponse({ llm_model: 'm' }))

    await expect(getSystemInfo()).resolves.toEqual({ llm_model: 'm' })
    expect(mock.mock.calls[0]?.[0]).toBe('/api/v1/system')
  })

  it('turns an error body into a typed error', async () => {
    fakeFetch(() => jsonResponse(errorBody, 409))

    const error = await failure(apiRequest('/repositories'))

    expect(error.status).toBe(409)
    expect(error.code).toBe('duplicate_repository')
    expect(error.message).toBe(errorBody.message)
    expect(error.details).toEqual({ repository_id: 'abc' })
    expect(error.traceId).toBe('trace-1')
  })

  it.each([
    ['plain text', new Response('Bad gateway', { status: 502 })],
    ['another JSON shape', jsonResponse({ detail: 'no' }, 500)],
    ['an empty body', new Response(null, { status: 500 })],
  ])('reports a failed response with %s without showing it', async (_name, response) => {
    fakeFetch(() => response)

    const error = await failure(apiRequest('/system'))

    expect(error.code).toBe('unexpected_response')
    expect(error.status).toBe(response.status)
    expect(error.message).not.toContain('Bad gateway')
    expect(error.traceId).toBeUndefined()
  })

  it('reports a successful response that is not JSON', async () => {
    fakeFetch(() => new Response('<html>', { status: 200 }))

    const error = await failure(apiRequest('/system'))

    expect(error.code).toBe('unexpected_response')
  })

  it('reports a network failure', async () => {
    fakeFetch(() => Promise.reject(new TypeError('Failed to fetch')))

    const error = await failure(apiRequest('/system'))

    expect(error.code).toBe('network_error')
    expect(error.status).toBe(0)
  })

  it('lets an aborted request stay an abort', async () => {
    const controller = new AbortController()
    const mock = fakeFetch((_url, init) => {
      init.signal?.throwIfAborted()
      return jsonResponse({})
    })
    controller.abort()

    await expect(apiRequest('/system', { signal: controller.signal })).rejects.toMatchObject({
      name: 'AbortError',
    })
    expect(mock.mock.calls[0]?.[1]?.signal).toBe(controller.signal)
  })

  it('sends objects as JSON and returns nothing for 204', async () => {
    const mock = fakeFetch(() => new Response(null, { status: 204 }))

    await expect(
      apiRequest('/conversations/1', { method: 'PATCH', body: { title: 'x' } }),
    ).resolves.toBeUndefined()

    const init = mock.mock.calls[0]?.[1]
    expect(init?.method).toBe('PATCH')
    expect(init?.body).toBe('{"title":"x"}')
    expect(new Headers(init?.headers).get('content-type')).toBe('application/json')
  })

  it('sends form data unchanged so the browser sets its type', async () => {
    const mock = fakeFetch(() => jsonResponse({}, 202))
    const form = new FormData()
    form.append('name', 'demo')

    await apiRequest('/repositories/zip', { method: 'POST', body: form })

    const init = mock.mock.calls[0]?.[1]
    expect(init?.body).toBe(form)
    expect(new Headers(init?.headers).has('content-type')).toBe(false)
  })
})
