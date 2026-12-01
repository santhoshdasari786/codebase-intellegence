import { screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { openExplore } from '../../fakeExplore'

const PATH = '/repositories/1/dependencies'

describe('dependencies', () => {
  it('lists packages with constraint, scope and manifest', async () => {
    openExplore(PATH)

    const row = await screen.findByRole('row', { name: /fastapi/ })
    expect(row).toHaveTextContent('>=0.115')
    expect(row).toHaveTextContent('runtime')
    expect(within(row).getByRole('link', { name: 'pyproject.toml:5' })).toHaveAttribute(
      'href',
      '/repositories/1/files/pyproject.toml?lines=5-5',
    )
  })

  it('shows which files import a package', async () => {
    const page = openExplore(PATH)

    await page.user.click(await screen.findByRole('button', { name: 'Files using fastapi' }))

    const list = await screen.findByRole('list', { name: 'Files that import fastapi' })
    expect(within(list).getByRole('link', { name: 'app/main.py:3' })).toBeVisible()
  })

  it('shows what a chosen file imports and what imports it', async () => {
    const page = openExplore(PATH)

    await screen.findByRole('option', { name: 'app/auth.py' })
    await page.user.selectOptions(
      await screen.findByRole('combobox', { name: 'File' }),
      'app/auth.py',
    )

    const imports = await screen.findByRole('list', { name: 'Imports' })
    expect(imports).toHaveTextContent('hashlib')
    expect(imports).toHaveTextContent('Standard library')
    expect(imports).toHaveTextContent('./missing')
    expect(imports).toHaveTextContent('Unresolved')
    const by = screen.getByRole('list', { name: 'Imported by' })
    expect(within(by).getByRole('link', { name: 'app/main.py:3' })).toBeVisible()
    expect(page.router.state.location.search).toBe('?file=f-auth')
  })

  it('starts with the file named in the address', async () => {
    openExplore(`${PATH}?file=f-auth`)

    expect(await screen.findByRole('list', { name: 'Imports' })).toBeVisible()
  })

  it('says when no packages are declared', async () => {
    openExplore(PATH, { dependencies: [] })

    expect(await screen.findByText('No declared packages were found.')).toBeVisible()
  })

  it('offers another try after a failure', async () => {
    openExplore(PATH, { fail: '/dependencies' })

    expect(await screen.findByRole('alert')).toHaveTextContent('Something broke.')
  })
})
