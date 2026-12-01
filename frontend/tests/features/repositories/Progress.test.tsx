import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { describe, expect, it } from 'vitest'
import { App } from '../../../src/app/App'
import { createQueryClient } from '../../../src/app/queryClient'
import { routes } from '../../../src/app/routes'
import { jsonResponse } from '../../fakeFetch'
import { fakeApi, repository } from '../../fakeApi'

const SLOW = { timeout: 4000 }

function open(options: Parameters<typeof fakeApi>[0] = {}, path = '/repositories/1') {
  const api = fakeApi(options)
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  render(<App router={router} queryClient={createQueryClient({ retry: false })} />)
  return { api, router, user: userEvent.setup({ applyAccept: false }) }
}

const running = repository({
  state: 'indexing',
  latest_job: { status: 'running', stage: 'discovering', progress_done: 120, progress_total: 2000 },
})
const ready = repository({
  state: 'ready',
  current: {
    files_indexed: 41,
    languages: { python: 30, typescript: 11 },
    skipped: { binary: 2, secret_file: 1 },
    redactions: 3,
  },
  latest_job: { status: 'succeeded', stage: 'publishing' },
})
const failedJob = {
  status: 'failed' as const,
  stage: 'fetching' as const,
  error: {
    code: 'source_rate_limited' as const,
    message: 'GitHub is limiting requests. Try again after 12:00 UTC.',
    trace_id: 'trace-9',
  },
}
const failed = repository({ state: 'failed', latest_job: failedJob })

const step = (name: string) => screen.getByRole('listitem', { name: new RegExp(`^${name}`) })

describe('progress', () => {
  it('shows the name, state and a loading step first', async () => {
    open({ repositories: [running] })

    expect(screen.getByText('Loading…')).toBeVisible()
    expect(await screen.findByRole('heading', { level: 1, name: 'owner/repo' })).toBeVisible()
    expect(screen.getByText('Indexing')).toBeVisible()
  })

  it('marks each stage as done, in progress or waiting, in words', async () => {
    open({ repositories: [running] })
    await screen.findByRole('heading', { name: 'owner/repo' })

    expect(step('Downloading')).toHaveTextContent('Done')
    expect(step('Unpacking')).toHaveTextContent('Done')
    expect(step('Finding files')).toHaveTextContent('In progress')
    expect(step('Finding files')).toHaveAttribute('aria-current', 'step')
    expect(step('Reading code')).toHaveTextContent('Waiting')
    expect(step('Splitting into pieces')).toHaveTextContent('Waiting')
    expect(step('Building search data')).toHaveTextContent('Waiting')
    expect(step('Finishing')).toHaveTextContent('Waiting')
    expect(screen.getByText('120 of 2,000 files')).toBeVisible()
  })

  it('counts pieces while building search data', async () => {
    const embedding = repository({
      state: 'indexing',
      latest_job: {
        status: 'running',
        stage: 'embedding',
        progress_done: 64,
        progress_total: 900,
      },
    })
    open({ repositories: [embedding] })

    expect(await screen.findByText('64 of 900 pieces')).toBeVisible()
  })

  it('announces the stage and not the counts', async () => {
    open({ repositories: [running] })
    await screen.findByRole('heading', { name: 'owner/repo' })

    const announced = screen
      .getAllByRole('status')
      .map((element) => element.textContent)
      .join(' ')

    expect(announced).toContain('Finding files')
    expect(announced).not.toContain('120')
  })

  it('shows a queued repository as waiting', async () => {
    open({ repositories: [repository()] })

    expect(await screen.findByText('Waiting for its turn.')).toBeVisible()
  })

  it('keeps asking until the run ends, then shows the summary', async () => {
    let calls = 0
    const { api } = open({
      detail: () => {
        calls += 1
        return jsonResponse(calls < 2 ? running : ready)
      },
    })

    expect(await screen.findByText('41 files indexed', undefined, SLOW)).toBeVisible()
    expect(screen.queryByRole('heading', { name: 'Progress' })).not.toBeInTheDocument()

    const asked = api.requests('GET', '/api/v1/repositories/1').length
    await new Promise((resolve) => setTimeout(resolve, 1300))
    expect(api.requests('GET', '/api/v1/repositories/1')).toHaveLength(asked)
  })
})

describe('failure', () => {
  it('says why, at which stage and with what reference', async () => {
    open({ repositories: [failed] })

    const alert = await screen.findByRole('region', { name: 'Indexing failed' })

    expect(alert).toHaveTextContent('GitHub is limiting requests')
    expect(alert).toHaveTextContent('Stopped while: Downloading')
    expect(alert).toHaveTextContent('trace-9')
  })

  it('retries a GitHub repository and shows progress again', async () => {
    const { api, user } = open({ repositories: [failed] })

    await user.click(await screen.findByRole('button', { name: 'Try again' }))

    expect(await screen.findByText('Waiting for its turn.')).toBeVisible()
    expect(api.requests('POST', '/api/v1/repositories/1/reindex')).toHaveLength(1)
  })

  it('shows why a retry was refused', async () => {
    const { user } = open({
      repositories: [failed],
      reindex: () =>
        jsonResponse(
          { code: 'repository_unavailable', message: 'No longer public.', trace_id: 't' },
          404,
        ),
    })

    await user.click(await screen.findByRole('button', { name: 'Try again' }))

    expect(await screen.findByText('No longer public.')).toBeVisible()
  })

  it('asks for the ZIP again to retry an upload', async () => {
    const zip = repository({
      source_type: 'zip',
      source_url: null,
      state: 'failed',
      latest_job: failedJob,
    })
    const { api, user } = open({ repositories: [zip] })
    await screen.findByRole('region', { name: 'Indexing failed' })

    await user.click(screen.getByRole('button', { name: 'Upload and try again' }))
    expect(screen.getByText('Choose a ZIP file.')).toBeVisible()

    await user.upload(
      screen.getByLabelText('ZIP file'),
      new File(['PK'], 'again.zip', { type: 'application/zip' }),
    )
    await user.click(screen.getByRole('button', { name: 'Upload and try again' }))

    expect(await screen.findByText('Waiting for its turn.')).toBeVisible()
    const sent = api.requests('POST', '/api/v1/repositories/1/reindex/zip')[0]?.form
    expect((sent?.get('file') as File).name).toBe('again.zip')
  })

  it('keeps the earlier version visible when a later run failed', async () => {
    open({ repositories: [{ ...ready, latest_job: failed.latest_job }] })

    const region = await screen.findByRole('region', { name: 'The last indexing run failed' })

    expect(region).toHaveTextContent('The earlier version is still in use.')
    expect(screen.getByText('41 files indexed')).toBeVisible()
  })
})

describe('summary', () => {
  it('shows files, languages, removed secrets and the limit of secret removal', async () => {
    open({ repositories: [ready] })

    const summary = await screen.findByRole('region', { name: 'Summary' })

    expect(summary).toHaveTextContent('41 files indexed')
    expect(summary).toHaveTextContent('3 files skipped')
    expect(summary).toHaveTextContent('3 secrets removed')
    expect(summary).toHaveTextContent('can miss secrets')
    expect(summary).toHaveTextContent('abcdef1')
    expect(within(summary).getByRole('listitem', { name: 'python' })).toHaveTextContent('30')
  })

  it('shows what was found in the code', async () => {
    const analysed = repository({
      state: 'ready',
      current: {
        files_indexed: 9,
        symbols: 1204,
        endpoints: 1,
        dependencies: 14,
        parse_problems: 2,
      },
    })
    open({ repositories: [analysed] })

    const summary = await screen.findByRole('region', { name: 'Summary' })

    expect(summary).toHaveTextContent('1,204 symbols')
    expect(summary).toHaveTextContent('1 endpoint')
    expect(summary).toHaveTextContent('14 dependencies')
    expect(summary).toHaveTextContent('2 files could not be fully read')
  })

  it('says nothing about reading problems when there are none', async () => {
    open({ repositories: [ready] })

    const summary = await screen.findByRole('region', { name: 'Summary' })

    expect(summary).not.toHaveTextContent('could not be fully read')
    expect(summary).toHaveTextContent('0 dependencies')
  })

  const skipped = [
    { path: '.env', reason: 'secret_file' as const },
    { path: 'a.png', reason: 'binary' as const },
    { path: 'b.png', reason: 'binary' as const },
  ]

  it('lists skipped files with their reasons and loads more', async () => {
    const { user } = open({ repositories: [ready], skipped, pageSize: 2 })

    const table = await screen.findByRole('table', { name: 'Skipped files' })
    expect(within(table).getByRole('row', { name: /\.env/ })).toHaveTextContent(
      'Likely secret file',
    )
    expect(within(table).queryByText('b.png')).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Load more' }))

    expect(await within(table).findByText('b.png')).toBeVisible()
  })

  it('filters skipped files by reason', async () => {
    const { api, user } = open({ repositories: [ready], skipped })
    await screen.findByRole('table', { name: 'Skipped files' })

    await user.selectOptions(screen.getByRole('combobox', { name: 'Reason' }), 'binary')

    const table = await screen.findByRole('table', { name: 'Skipped files' })
    await within(table).findByText('a.png')
    expect(within(table).queryByText('.env')).not.toBeInTheDocument()
    expect(api.requests('GET', '/api/v1/repositories/1/skipped-files?reason=binary')).toHaveLength(
      1,
    )
  })

  it('says when nothing was skipped', async () => {
    const clean = repository({ state: 'ready', current: { files_indexed: 1 } })
    open({ repositories: [clean] })

    expect(await screen.findByText('No files were skipped.')).toBeVisible()
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
  })
})

describe('missing repository', () => {
  it('explains and leads back', async () => {
    const { user, router } = open({ repositories: [] })

    expect(await screen.findByText('That repository does not exist.')).toBeVisible()
    await user.click(screen.getByRole('link', { name: 'Back to repositories' }))
    expect(router.state.location.pathname).toBe('/')
  })

  it('offers a retry for other errors', async () => {
    open({
      detail: () => jsonResponse({ code: 'internal_error', message: 'Broke.', trace_id: 'r' }, 500),
    })

    expect(await screen.findByRole('alert')).toHaveTextContent('Broke.')
    expect(screen.getByRole('button', { name: 'Try again' })).toBeVisible()
  })
})

describe('repository list', () => {
  it('updates while a repository is being indexed', async () => {
    let calls = 0
    open(
      {
        list: () => {
          calls += 1
          return jsonResponse({ items: [calls < 2 ? running : ready], next_cursor: null })
        },
      },
      '/',
    )

    expect(await screen.findByText('Indexing')).toBeVisible()
    expect(await screen.findByText('Ready', undefined, SLOW)).toBeVisible()
  })
})
