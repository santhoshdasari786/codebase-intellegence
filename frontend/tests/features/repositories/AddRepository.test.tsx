import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { describe, expect, it, vi } from 'vitest'
import { App } from '../../../src/app/App'
import { createQueryClient } from '../../../src/app/queryClient'
import { routes } from '../../../src/app/routes'
import { jsonResponse } from '../../fakeFetch'
import { fakeApi, repository, systemInfo } from '../../fakeApi'

function open(options: Parameters<typeof fakeApi>[0] = {}) {
  const api = fakeApi(options)
  const router = createMemoryRouter(routes, { initialEntries: ['/'] })
  render(<App router={router} queryClient={createQueryClient({ retry: false })} />)
  return { api, router, user: userEvent.setup({ applyAccept: false }) }
}

const linkField = () => screen.getByRole('textbox', { name: /Repository link/ })
const addButton = () => screen.getByRole('button', { name: 'Add repository' })
const zipFile = (name = 'demo.zip', bytes = 10) =>
  new File([new Uint8Array(bytes)], name, { type: 'application/zip' })

describe('privacy notice', () => {
  it('sits beside the form and needs no tick box', async () => {
    open()

    const form = await screen.findByRole('region', { name: 'Add a repository' })

    expect(form).toHaveTextContent('sent to external AI services')
    expect(form).toHaveTextContent('Secrets are removed first')
    expect(form).toHaveTextContent('can miss unusual secrets')
    expect(within(form).queryByRole('checkbox')).not.toBeInTheDocument()
  })
})

describe('adding by GitHub link', () => {
  it('sends the link and ref, clears the form and shows the repository', async () => {
    const { api, user } = open()
    await screen.findByText('No repositories yet')

    await user.type(linkField(), 'https://github.com/owner/repo')
    await user.type(screen.getByRole('textbox', { name: /Branch or tag/ }), 'v1')
    await user.click(addButton())

    expect(await screen.findByRole('link', { name: 'owner/repo' })).toBeVisible()
    expect(screen.getByText('Added owner/repo.')).toBeInTheDocument()
    expect(api.requests('POST', '/api/v1/repositories/github')[0]?.json).toEqual({
      url: 'https://github.com/owner/repo',
      ref: 'v1',
    })
    expect(linkField()).toHaveValue('')
  })

  it('leaves out an empty ref', async () => {
    const { api, user } = open()

    await user.type(linkField(), 'https://github.com/owner/repo')
    await user.click(addButton())

    await screen.findByText('Added owner/repo.')
    expect(api.requests('POST', '/api/v1/repositories/github')[0]?.json).toEqual({
      url: 'https://github.com/owner/repo',
      ref: null,
    })
  })

  it('asks for a link before sending anything', async () => {
    const { api, user } = open()

    await user.click(addButton())

    expect(screen.getByRole('alert')).toHaveTextContent('Enter a repository link.')
    expect(linkField()).toHaveAttribute('aria-invalid', 'true')
    expect(api.requests('POST')).toHaveLength(0)
  })

  it('shows why a link was refused and keeps what was typed', async () => {
    const { user } = open({
      add: () =>
        jsonResponse(
          {
            code: 'invalid_repository_url',
            message: 'Enter a link like https://github.com/owner/repository.',
            details: { field: 'url' },
            trace_id: 't-1',
          },
          422,
        ),
    })

    await user.type(linkField(), 'https://example.com/x')
    await user.click(addButton())

    expect(await screen.findByRole('alert')).toHaveTextContent('Enter a link like')
    expect(linkField()).toHaveAttribute('aria-invalid', 'true')
    expect(linkField()).toHaveAccessibleDescription(/Enter a link like/)
    expect(linkField()).toHaveValue('https://example.com/x')
  })

  it('offers to open a repository that was already added', async () => {
    const { router, user } = open({
      add: () =>
        jsonResponse(
          {
            code: 'duplicate_repository',
            message: 'This repository has already been added.',
            details: { repository_id: 'existing-id' },
            trace_id: 't-2',
          },
          409,
        ),
    })

    await user.type(linkField(), 'https://github.com/owner/repo')
    await user.click(addButton())
    await user.click(await screen.findByRole('link', { name: 'Open the existing repository' }))

    expect(router.state.location.pathname).toBe('/repositories/existing-id')
  })

  it('cannot be sent twice while waiting', async () => {
    const { api, user } = open({ add: () => new Promise<Response>(() => undefined) })

    await user.type(linkField(), 'https://github.com/owner/repo')
    await user.click(addButton())

    expect(screen.getByRole('button', { name: 'Adding…' })).toBeDisabled()
    expect(api.requests('POST')).toHaveLength(1)
  })

  it('clears an old message when something else is chosen', async () => {
    const { user } = open()

    await user.click(addButton())
    await user.click(screen.getByRole('radio', { name: 'ZIP file' }))

    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })
})

describe('uploading a ZIP', () => {
  async function chooseZip(user: ReturnType<typeof userEvent.setup>) {
    await user.click(screen.getByRole('radio', { name: 'ZIP file' }))
    return screen.getByLabelText(/^ZIP file$/, { selector: 'input[type="file"]' })
  }

  it('sends the file and the chosen name', async () => {
    const { api, user } = open()
    const input = await chooseZip(user)

    await user.upload(input, zipFile())
    await user.type(screen.getByRole('textbox', { name: /Name/ }), 'My code')
    await user.click(addButton())

    await screen.findByText('Added My code.')
    const body = api.requests('POST', '/api/v1/repositories/zip')[0]?.form
    expect(body?.get('name')).toBe('My code')
    expect((body?.get('file') as File).name).toBe('demo.zip')
  })

  it('asks for a file first', async () => {
    const { api, user } = open()
    await chooseZip(user)

    await user.click(addButton())

    expect(screen.getByRole('alert')).toHaveTextContent('Choose a ZIP file.')
    expect(api.requests('POST')).toHaveLength(0)
  })

  it('states the size limit and refuses a larger file without sending it', async () => {
    const { api, user } = open({
      system: { ...systemInfo, limits: { ...systemInfo.limits, max_zip_bytes: 2 * 1024 * 1024 } },
    })
    const input = await chooseZip(user)
    expect(await screen.findByText('Up to 2 MB.')).toBeVisible()

    await user.upload(input, zipFile('big.zip', 3 * 1024 * 1024))
    await user.click(addButton())

    expect(screen.getByRole('alert')).toHaveTextContent('This file is 3 MB. The limit is 2 MB.')
    expect(api.requests('POST')).toHaveLength(0)
  })

  it('shows why an archive was rejected', async () => {
    const { user } = open({
      add: () =>
        jsonResponse(
          {
            code: 'unsafe_archive',
            message: 'Rejected as unsafe: a link points outside the archive.',
            details: { reason: 'unsafe_link' },
            trace_id: 't-3',
          },
          400,
        ),
    })
    const input = await chooseZip(user)

    await user.upload(input, zipFile())
    await user.click(addButton())

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Rejected as unsafe')
    expect(alert).toHaveTextContent('t-3')
  })
})

describe('repository list', () => {
  it('shows each repository with its state in words', async () => {
    open({
      repositories: [
        repository({ id: '1', name: 'o/queued' }),
        repository({
          id: '2',
          name: 'o/busy',
          state: 'indexing',
          latest_job: { status: 'running', stage: 'discovering' },
        }),
        repository({
          id: '3',
          name: 'o/ready',
          state: 'ready',
          current: { files_indexed: 12, languages: { python: 10, typescript: 2 } },
        }),
        repository({
          id: '4',
          name: 'o/broken',
          state: 'failed',
          latest_job: {
            status: 'failed',
            error: { code: 'indexing_failed', message: 'Indexing failed.', trace_id: 't' },
          },
        }),
      ],
    })

    const items = await screen.findAllByRole('listitem', { name: /^o\// })

    expect(items).toHaveLength(4)
    expect(items[0]).toHaveTextContent('Queued')
    expect(items[1]).toHaveTextContent('Indexing')
    expect(items[1]).toHaveTextContent('Finding files')
    expect(items[2]).toHaveTextContent('Ready')
    expect(items[2]).toHaveTextContent('12 files indexed')
    expect(items[2]).toHaveTextContent('python 10, typescript 2')
    expect(items[3]).toHaveTextContent('Failed')
    expect(items[3]).toHaveTextContent('Indexing failed.')
  })

  it('shows an error with a retry', async () => {
    let calls = 0
    const { user } = open({
      list: () => {
        calls += 1
        return calls === 1
          ? jsonResponse({ code: 'internal_error', message: 'Broken.', trace_id: 'r1' }, 500)
          : null
      },
    })

    expect(await screen.findByRole('alert')).toHaveTextContent('Broken.')
    await user.click(screen.getByRole('button', { name: 'Try again' }))

    expect(await screen.findByText('No repositories yet')).toBeVisible()
  })

  it('loads older repositories on request', async () => {
    const { api, user } = open({
      repositories: [
        repository({ id: '1', name: 'o/one' }),
        repository({ id: '2', name: 'o/two' }),
      ],
      pageSize: 1,
    })
    await screen.findByRole('link', { name: 'o/one' })
    expect(screen.queryByRole('link', { name: 'o/two' })).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Load more' }))

    expect(await screen.findByRole('link', { name: 'o/two' })).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Load more' })).not.toBeInTheDocument()
    expect(api.requests('GET', '/api/v1/repositories?cursor=1')).toHaveLength(1)
  })
})

describe('deleting', () => {
  const one = { repositories: [repository({ id: '1', name: 'o/one' })] }

  async function askToDelete(user: ReturnType<typeof userEvent.setup>) {
    await user.click(await screen.findByRole('button', { name: 'Delete o/one' }))
    return screen.getByRole('dialog')
  }

  it('confirms by name and says sent data cannot be recalled', async () => {
    const { api, user } = open(one)

    const dialog = await askToDelete(user)

    expect(dialog).toHaveAccessibleName('Delete o/one?')
    expect(dialog).toHaveTextContent('cannot be recalled')
    expect(within(dialog).getByRole('button', { name: 'Cancel' })).toHaveFocus()
    expect(api.requests('DELETE')).toHaveLength(0)
  })

  it.each(['Cancel', 'Escape'])('keeps the repository on %s', async (way) => {
    const { api, user } = open(one)
    const dialog = await askToDelete(user)

    if (way === 'Cancel') await user.click(within(dialog).getByRole('button', { name: way }))
    else fireEvent(dialog, new Event('cancel', { cancelable: true }))

    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })
    expect(screen.getByRole('link', { name: 'o/one' })).toBeVisible()
    expect(screen.getByRole('button', { name: 'Delete o/one' })).toHaveFocus()
    expect(api.requests('DELETE')).toHaveLength(0)
  })

  it('removes the repository once confirmed', async () => {
    const { api, user } = open(one)
    const dialog = await askToDelete(user)

    await user.click(within(dialog).getByRole('button', { name: 'Delete repository' }))

    expect(await screen.findByText('No repositories yet')).toBeVisible()
    expect(screen.getByText('Deleted o/one.')).toBeInTheDocument()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Your repositories' })).toHaveFocus()
    expect(api.requests('DELETE', '/api/v1/repositories/1')).toHaveLength(1)
  })

  it('moves focus only after the dialog has gone', async () => {
    // A browser ignores focus outside an open modal dialog; jsdom would allow it.
    const { user } = open(one)
    const dialog = await askToDelete(user)
    const heading = screen.getByRole('heading', { name: 'Your repositories' })
    const dialogPresent: boolean[] = []
    const focus = HTMLElement.prototype.focus.bind(heading)
    vi.spyOn(heading, 'focus').mockImplementation(() => {
      dialogPresent.push(document.querySelector('dialog') !== null)
      focus()
    })

    await user.click(within(dialog).getByRole('button', { name: 'Delete repository' }))

    await screen.findByText('Deleted o/one.')
    expect(dialogPresent).toEqual([false])
  })

  it('withdraws the added message for a repository that was then deleted', async () => {
    const { user } = open()
    await user.type(linkField(), 'https://github.com/owner/repo')
    await user.click(addButton())
    await screen.findByText('Added owner/repo.')

    await user.click(await screen.findByRole('button', { name: 'Delete owner/repo' }))
    await user.click(screen.getByRole('button', { name: 'Delete repository' }))

    await screen.findByText('Deleted owner/repo.')
    expect(screen.queryByText('Added owner/repo.')).not.toBeInTheDocument()
  })

  it('treats an already deleted repository as deleted', async () => {
    const { user } = open({
      ...one,
      remove: () => jsonResponse({ code: 'not_found', message: 'Gone.', trace_id: 't' }, 404),
    })
    const dialog = await askToDelete(user)

    await user.click(within(dialog).getByRole('button', { name: 'Delete repository' }))

    expect(await screen.findByText('Deleted o/one.')).toBeInTheDocument()
  })

  it('keeps the dialog open and explains a failure', async () => {
    const { user } = open({
      ...one,
      remove: () =>
        jsonResponse({ code: 'internal_error', message: 'Could not delete.', trace_id: 't' }, 500),
    })
    const dialog = await askToDelete(user)

    await user.click(within(dialog).getByRole('button', { name: 'Delete repository' }))

    expect(await within(dialog).findByRole('alert')).toHaveTextContent('Could not delete.')
    expect(screen.getByRole('link', { name: 'o/one' })).toBeVisible()
  })
})
