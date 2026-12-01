import type { components } from './schema'

export type Schemas = components['schemas']

const BASE_PATH = '/api/v1'

/** Codes from the backend, plus two for failures that never reached it properly. */
export type ErrorCode = Schemas['ErrorCode'] | 'network_error' | 'unexpected_response'

export class ApiError extends Error {
  override name = 'ApiError'

  constructor(
    readonly status: number,
    readonly code: ErrorCode,
    message: string,
    readonly details: Record<string, string | number> = {},
    readonly traceId?: string,
  ) {
    super(message)
  }
}

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PATCH' | 'DELETE'
  /** A `FormData` is sent as it is; anything else is sent as JSON. */
  body?: unknown
  signal?: AbortSignal | undefined
}

function isErrorBody(value: unknown): value is Schemas['ErrorBody'] {
  return (
    typeof value === 'object' &&
    value !== null &&
    'code' in value &&
    typeof value.code === 'string' &&
    'message' in value &&
    typeof value.message === 'string' &&
    'trace_id' in value &&
    typeof value.trace_id === 'string'
  )
}

function unexpected(status: number): ApiError {
  return new ApiError(status, 'unexpected_response', 'The server sent an unexpected response.')
}

async function send(path: string, init: RequestInit): Promise<Response> {
  try {
    return await fetch(`${BASE_PATH}${path}`, init)
  } catch (error) {
    if (init.signal?.aborted) throw error
    throw new ApiError(0, 'network_error', 'The server could not be reached.')
  }
}

async function refusal(response: Response, signal: AbortSignal | undefined): Promise<ApiError> {
  let payload: unknown
  try {
    payload = await response.json()
  } catch (error) {
    if (signal?.aborted) throw error
    return unexpected(response.status)
  }
  if (!isErrorBody(payload)) return unexpected(response.status)
  return new ApiError(
    response.status,
    payload.code,
    payload.message,
    payload.details,
    payload.trace_id,
  )
}

/** Send JSON and return the response itself, for reading it as it arrives. */
export async function apiStream(
  path: string,
  body: unknown,
  signal?: AbortSignal,
): Promise<Response> {
  const response = await send(path, {
    method: 'POST',
    headers: { accept: 'text/event-stream', 'content-type': 'application/json' },
    body: JSON.stringify(body),
    signal: signal ?? null,
  })
  if (!response.ok) throw await refusal(response, signal)
  return response
}

/** Call the API. The caller names the response type from the generated schema. */
export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = 'GET', body, signal } = options
  const headers = new Headers({ accept: 'application/json' })
  const init: RequestInit = { method, headers, signal: signal ?? null }
  if (body instanceof FormData) {
    init.body = body
  } else if (body !== undefined) {
    headers.set('content-type', 'application/json')
    init.body = JSON.stringify(body)
  }

  const response = await send(path, init)
  if (response.status === 204) return undefined as T

  if (!response.ok) throw await refusal(response, signal)
  try {
    return (await response.json()) as T
  } catch (error) {
    if (signal?.aborted) throw error
    throw unexpected(response.status)
  }
}

export function getSystemInfo(signal?: AbortSignal): Promise<Schemas['SystemInfo']> {
  return apiRequest('/system', { signal })
}
