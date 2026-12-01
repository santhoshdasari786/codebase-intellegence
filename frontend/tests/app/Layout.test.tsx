import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { describe, expect, it } from 'vitest'
import { App } from '../../src/app/App'
import { createQueryClient } from '../../src/app/queryClient'
import { routes } from '../../src/app/routes'
import { fakeFetch, jsonResponse } from '../fakeFetch'
import { systemInfo as system } from '../fakeApi'

const emptyList = { items: [], next_cursor: null }

/** Answer the list normally and the system call as the test says. */
function fakeHome(systemResponse: () => Response = () => jsonResponse(system)) {
  fakeFetch((url) => {
    if (url === '/api/v1/repositories') return jsonResponse(emptyList)
    if (url.startsWith('/api/v1/repositories/')) {
      return jsonResponse({ code: 'not_found', message: 'Not found.', trace_id: 't' }, 404)
    }
    return systemResponse()
  })
}

function open(path = '/') {
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  render(<App router={router} queryClient={createQueryClient({ retry: false })} />)
  return { user: userEvent.setup(), router }
}

describe('layout', () => {
  it('has a banner, navigation, one main area and a skip link', async () => {
    fakeHome()
    open()

    expect(screen.getByRole('banner')).toHaveTextContent('Codebase Intelligence')
    expect(screen.getByRole('navigation', { name: 'Main' })).toBeInTheDocument()
    expect(screen.getByRole('main')).toHaveAttribute('id', 'content')
    expect(screen.getByRole('link', { name: 'Skip to content' })).toHaveAttribute(
      'href',
      '#content',
    )
    expect(await screen.findByRole('heading', { level: 1, name: 'Repositories' })).toBeVisible()
  })
})

describe('home screen states', () => {
  it('announces loading', () => {
    fakeFetch(() => new Promise<Response>(() => undefined))
    open()

    expect(screen.getByText('Loading…')).toHaveAttribute('role', 'status')
  })

  it('shows the empty state when ready', async () => {
    fakeHome()
    open()

    expect(await screen.findByText('No repositories yet')).toBeVisible()
    expect(screen.queryByText(/Questions are turned off/)).not.toBeInTheDocument()
  })

  it('names missing settings', async () => {
    fakeHome(() =>
      jsonResponse({ ...system, questions_enabled: false, missing_settings: ['VOYAGE_APIKEY'] }),
    )
    open()

    expect(await screen.findByText(/Questions are turned off/)).toBeVisible()
    expect(screen.getByText('VOYAGE_APIKEY')).toBeVisible()
  })

  it('shows an error with its reference and retries', async () => {
    let calls = 0
    fakeHome(() => {
      calls += 1
      return calls === 1
        ? jsonResponse(
            { code: 'internal_error', message: 'Something went wrong.', trace_id: 'ref-42' },
            500,
          )
        : jsonResponse(system)
    })
    const { user } = open()

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Something went wrong.')
    expect(alert).toHaveTextContent('ref-42')

    await user.click(screen.getByRole('button', { name: 'Try again' }))

    expect(await screen.findByText('No repositories yet')).toBeVisible()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })
})

describe('routes', () => {
  it.each([
    '/repositories/1',
    '/repositories/1/chat',
    '/repositories/1/chat/2',
    '/repositories/1/files/src/app.py',
    '/repositories/1/endpoints',
    '/repositories/1/dependencies',
  ])('knows %s', (path) => {
    fakeHome()
    open(path)

    expect(screen.queryByText('Page not found')).not.toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 1 })).toBeVisible()
  })

  it('shows a not found page that leads home', async () => {
    fakeHome()
    const { user, router } = open('/nowhere')

    expect(screen.getByRole('heading', { level: 1, name: 'Page not found' })).toBeVisible()
    await user.click(screen.getByRole('link', { name: 'Back to repositories' }))
    expect(router.state.location.pathname).toBe('/')
  })
})
