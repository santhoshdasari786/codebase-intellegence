import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { describe, expect, it } from 'vitest'
import { App } from '../../../src/app/App'
import { createQueryClient } from '../../../src/app/queryClient'
import { routes } from '../../../src/app/routes'
import { fakeApi, repository } from '../../fakeApi'

function open(options: Parameters<typeof fakeApi>[0], path = '/repositories/1') {
  const api = fakeApi(options)
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  render(<App router={router} queryClient={createQueryClient({ retry: false })} />)
  return { api, router, user: userEvent.setup({ applyAccept: false }) }
}

const published = {
  state: 'ready' as const,
  current: { files_indexed: 41 },
  latest_job: { status: 'succeeded' as const, stage: 'publishing' as const },
}
const ready = repository(published)
const fromZip = repository({ ...published, source_type: 'zip', source_url: null, name: 'demo' })
const updating = repository({
  ...published,
  latest_job: { kind: 'reindex', status: 'running', stage: 'embedding' },
})
const updateFailed = repository({
  ...published,
  latest_job: {
    kind: 'reindex',
    status: 'failed',
    stage: 'embedding',
    error: { code: 'search_service_unavailable', message: 'Search is down.', trace_id: 't' },
  },
})

describe('updating a repository', () => {
  it('re-indexes a GitHub repository while keeping the summary', async () => {
    const page = open({ repositories: [ready] })

    await page.user.click(await screen.findByRole('button', { name: 'Re-index' }))

    await waitFor(() => {
      expect(page.api.requests('POST', '/api/v1/repositories/1/reindex')).toHaveLength(1)
    })
    expect(await screen.findByRole('heading', { name: 'Progress' })).toBeVisible()
    expect(screen.getByText('41 files indexed')).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Re-index' })).not.toBeInTheDocument()
  })

  it('needs a new file for an uploaded repository', async () => {
    const page = open({ repositories: [fromZip] })
    const button = await screen.findByRole('button', { name: 'Upload and re-index' })

    await page.user.click(button)
    expect(screen.getByRole('alert')).toHaveTextContent('Choose a ZIP file.')
    await page.user.upload(
      screen.getByLabelText('New ZIP file'),
      new File(['x'], 'demo.zip', { type: 'application/zip' }),
    )
    await page.user.click(button)

    await waitFor(() => {
      expect(page.api.requests('POST', '/api/v1/repositories/1/reindex/zip')).toHaveLength(1)
    })
  })

  it('says why an update was refused', async () => {
    const page = open({
      repositories: [ready],
      reindex: () =>
        new Response(
          JSON.stringify({ code: 'job_in_progress', message: 'Already running.', trace_id: 't' }),
          { status: 409 },
        ),
    })

    await page.user.click(await screen.findByRole('button', { name: 'Re-index' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Already running.')
  })

  it('keeps the earlier version in use when an update fails', async () => {
    open({ repositories: [updateFailed] })

    expect(await screen.findByText('The earlier version is still in use.')).toBeVisible()
    expect(screen.getByText('Search is down.')).toBeVisible()
    expect(screen.getByText('41 files indexed')).toBeVisible()
    expect(screen.getByRole('button', { name: 'Try again' })).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Re-index' })).not.toBeInTheDocument()
  })

  it('deletes from the overview after confirmation and goes home', async () => {
    const page = open({ repositories: [ready] })
    await page.user.click(await screen.findByRole('button', { name: 'Delete repository' }))
    const dialog = screen.getByRole('dialog', { name: 'Delete owner/repo?' })
    expect(dialog).toHaveTextContent('cannot be recalled')

    await page.user.click(within(dialog).getByRole('button', { name: 'Delete repository' }))

    await waitFor(() => {
      expect(page.router.state.location.pathname).toBe('/')
    })
    expect(page.api.requests('DELETE')).toHaveLength(1)
  })

  it.each([
    [updating, 'An update is being indexed. The earlier version is in use.'],
    [updateFailed, 'The last update failed. The earlier version is in use.'],
  ])('says so in the list', async (item, text) => {
    open({ repositories: [item] }, '/')

    expect(await screen.findByText(text)).toBeVisible()
  })

  it('links the other screens from the overview', async () => {
    open({ repositories: [ready] })

    const tabs = await screen.findByRole('navigation', { name: 'Repository' })
    for (const name of ['Overview', 'Chat', 'Files', 'Endpoints', 'Dependencies']) {
      expect(within(tabs).getByRole('link', { name })).toBeInTheDocument()
    }
  })
})
