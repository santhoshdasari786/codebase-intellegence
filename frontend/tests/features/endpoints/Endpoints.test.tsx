import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { endpoint, openExplore } from '../../fakeExplore'

const PATH = '/repositories/1/endpoints'

describe('endpoints', () => {
  it('lists each endpoint with a link to its source', async () => {
    openExplore(PATH)

    const row = await screen.findByRole('row', { name: /\/login/ })
    expect(row).toHaveTextContent('POST')
    expect(row).toHaveTextContent('login')
    expect(within(row).getByRole('link', { name: 'app/main.py:8–10' })).toHaveAttribute(
      'href',
      '/repositories/1/files/app/main.py?lines=8-10',
    )
  })

  it('marks a path that could not be worked out', async () => {
    openExplore(PATH, { endpoints: [{ ...endpoint, path: '{?}/login', resolved: false }] })

    expect(await screen.findByRole('row', { name: /login/ })).toHaveTextContent('Unresolved')
  })

  it('filters by text and method', async () => {
    const page = openExplore(PATH)
    await screen.findByRole('row', { name: /\/login/ })

    await page.user.selectOptions(screen.getByLabelText('Method'), 'GET')
    expect(await screen.findByText('No endpoints match these filters.')).toBeVisible()

    await page.user.selectOptions(screen.getByLabelText('Method'), '')
    await page.user.type(screen.getByRole('searchbox', { name: 'Path' }), 'log')
    await waitFor(() => {
      expect(page.seen.at(-1)?.searchParams.get('q')).toBe('log')
    })
  })

  it('starts a question about one, without sending it', async () => {
    const page = openExplore(PATH)

    await page.user.click(await screen.findByRole('link', { name: 'Ask about POST /login' }))

    expect(page.router.state.location.pathname).toBe('/repositories/1/chat')
    expect(await screen.findByRole('textbox', { name: 'Your question' })).toHaveValue(
      'How is `POST /login` handled?',
    )
    expect(screen.getByText('About POST /login')).toBeVisible()
  })

  it('says which frameworks are supported when none are found', async () => {
    openExplore(PATH, { endpoints: [] })

    expect(await screen.findByText('No endpoints were found.')).toBeVisible()
    expect(screen.getByText(/fastapi, flask, express/)).toBeVisible()
  })

  it('offers another try after a failure', async () => {
    openExplore(PATH, { fail: '/endpoints' })

    expect(await screen.findByRole('alert')).toHaveTextContent('Something broke.')
  })
})
