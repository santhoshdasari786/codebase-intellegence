import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach, beforeEach, vi } from 'vitest'

beforeEach(() => {
  // Unit tests never use the network. A test fakes the calls it expects.
  vi.stubGlobal(
    'fetch',
    vi.fn((input: RequestInfo | URL) => {
      const url = input instanceof Request ? input.url : String(input)
      return Promise.reject(new Error(`unexpected network call: ${url}`))
    }),
  )
})

afterEach(() => {
  cleanup()
})
