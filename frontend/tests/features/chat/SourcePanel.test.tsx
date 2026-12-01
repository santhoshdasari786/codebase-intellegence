import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { cited, conversation, openChat, question } from '../../fakeChat'

function open(answer = cited()) {
  return openChat(
    { conversations: [conversation('c1', 'x')], messages: { c1: [question(), answer] } },
    '/repositories/1/chat/c1',
  )
}

const source = () => screen.findByRole('button', { name: /^Source 1/ })

describe('source panel', () => {
  it('opens the file with the cited lines highlighted and takes focus', async () => {
    const chat = open()

    await chat.user.click(await source())

    const panel = await screen.findByRole('complementary', { name: 'Source' })
    expect(within(panel).getByRole('heading', { name: 'app/auth.py' })).toHaveFocus()
    expect(await within(panel).findByText('Lines 3 to 4 are highlighted.')).toBeInTheDocument()
    expect(panel.querySelector('[data-line="3"]')).toHaveAttribute('data-highlighted')
    expect(panel.querySelector('[data-line="1"]')).not.toHaveAttribute('data-highlighted')
    expect(within(panel).getByRole('link', { name: 'Open in files' })).toHaveAttribute(
      'href',
      '/repositories/1/files/app/auth.py?lines=3-4',
    )
  })

  it('closes with Escape and returns focus to the citation', async () => {
    const chat = open()
    const button = await source()
    await chat.user.click(button)
    await screen.findByRole('complementary', { name: 'Source' })

    await chat.user.keyboard('{Escape}')

    expect(screen.queryByRole('complementary', { name: 'Source' })).not.toBeInTheDocument()
    expect(button).toHaveFocus()
  })

  it('closes with its button', async () => {
    const chat = open()
    await chat.user.click(await source())

    await chat.user.click(await screen.findByRole('button', { name: 'Close source' }))

    expect(screen.queryByRole('complementary', { name: 'Source' })).not.toBeInTheDocument()
    expect(await source()).toHaveFocus()
  })

  it('shows the saved excerpt for an earlier version', async () => {
    const chat = open(cited({ stale: true, file_id: null }))

    await chat.user.click(await source())

    const panel = await screen.findByRole('complementary', { name: 'Source' })
    expect(panel).toHaveTextContent('from an earlier version')
    expect(panel.querySelector('[data-line="3"]')).toHaveTextContent('def verify(password):')
    expect(within(panel).queryByRole('link', { name: 'Open in files' })).not.toBeInTheDocument()
  })

  it('is a full height sheet on a narrow screen', async () => {
    vi.stubGlobal('matchMedia', () => ({
      matches: false,
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
    }))
    const chat = open()
    const button = await source()

    await chat.user.click(button)

    const sheet = await screen.findByRole('dialog', { name: 'Source' })
    await chat.user.click(within(sheet).getByRole('button', { name: 'Close source' }))
    await waitFor(() => {
      expect(button).toHaveFocus()
    })
  })
})
