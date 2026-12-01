import { screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { openExplore } from '../../fakeExplore'

const BASE = '/repositories/1/files'
const tree = () => screen.findByRole('navigation', { name: 'Files' })

describe('explorer', () => {
  it('shows the files as folders that open', async () => {
    const page = openExplore(BASE)
    const nav = await tree()

    expect(await within(nav).findByRole('link', { name: /README.md/ })).toBeVisible()
    const folder = within(nav).getByRole('button', { name: 'app' })
    expect(folder).toHaveAttribute('aria-expanded', 'false')
    expect(within(nav).queryByRole('link', { name: /auth.py/ })).not.toBeInTheDocument()

    await page.user.click(folder)

    expect(folder).toHaveAttribute('aria-expanded', 'true')
    expect(within(nav).getByRole('link', { name: /auth.py/ })).toBeVisible()
    expect(screen.getByText('Choose a file to read it.')).toBeVisible()
  })

  it('opens a file with its lines, language and symbols', async () => {
    const page = openExplore(BASE)
    const nav = await tree()
    await page.user.click(await within(nav).findByRole('button', { name: 'app' }))

    await page.user.click(within(nav).getByRole('link', { name: /auth.py/ }))

    expect(await screen.findByRole('region', { name: 'app/auth.py' })).toBeVisible()
    expect(page.router.state.location.pathname).toBe(`${BASE}/app/auth.py`)
    expect(screen.getByText(/python · 6 lines/)).toBeVisible()
    expect(screen.getByText(/1 secret was removed/)).toBeVisible()
    expect(screen.getByRole('link', { name: 'Imports of this file' })).toHaveAttribute(
      'href',
      '/repositories/1/dependencies?file=f-auth',
    )
  })

  it('moves to a symbol', async () => {
    const page = openExplore(`${BASE}/app/auth.py`)
    const symbols = await screen.findByRole('list', { name: 'Symbols' })

    await page.user.click(within(symbols).getByRole('link', { name: /verify/ }))

    expect(page.router.state.location.search).toBe('?lines=3-4')
    expect(screen.getByText('Lines 3 to 4 are highlighted.')).toBeInTheDocument()
  })

  it('opens the lines named in the address, with its folders open', async () => {
    openExplore(`${BASE}/app/util/text%20helpers.py?lines=2`)

    expect(await screen.findByRole('region', { name: 'app/util/text helpers.py' })).toBeVisible()
    expect(screen.getByText('Line 2 is highlighted.')).toBeInTheDocument()
    const nav = await tree()
    expect(within(nav).getByRole('link', { name: /text helpers.py/ })).toHaveAttribute(
      'aria-current',
      'page',
    )
  })

  it('searches definitions by name', async () => {
    const page = openExplore(BASE)

    await page.user.type(
      await screen.findByRole('searchbox', { name: 'Find a name' }),
      'verify{Enter}',
    )

    const found = await screen.findByRole('list', { name: 'Definitions found' })
    expect(within(found).getByRole('link', { name: /app\/auth.py/ })).toHaveAttribute(
      'href',
      `${BASE}/app/auth.py?lines=3-4`,
    )
    expect(page.seen.some((url) => url.searchParams.get('q') === 'verify')).toBe(true)
  })

  it('says when no definition has the name', async () => {
    const page = openExplore(BASE)

    await page.user.type(
      await screen.findByRole('searchbox', { name: 'Find a name' }),
      'nothing{Enter}',
    )

    expect(await screen.findByText('No definition has that name.')).toBeVisible()
  })

  it('says when a file is not there', async () => {
    openExplore(`${BASE}/gone.py`)

    expect(await screen.findByText('That file is not in this repository.')).toBeVisible()
  })

  it('says when there are no files', async () => {
    openExplore(BASE, { files: [] })

    expect(await screen.findByText('No files were indexed.')).toBeVisible()
  })

  it('offers another try when the files cannot be read', async () => {
    openExplore(BASE, { fail: '/files' })

    expect(await screen.findByRole('alert')).toHaveTextContent('Something broke.')
    expect(screen.getByRole('button', { name: 'Try again' })).toBeVisible()
  })
})
