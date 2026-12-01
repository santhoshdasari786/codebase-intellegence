import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { cited, conversation, message, openChat, question } from '../../fakeChat'

const two = [conversation('c1', 'Passwords'), conversation('c2', 'Billing')]
const history = { c1: [question(), cited()], c2: [] }

function open(path = '/repositories/1/chat/c1', pageSize?: number) {
  return openChat(
    { conversations: two, messages: history, ...(pageSize ? { pageSize } : {}) },
    path,
  )
}

const list = () => screen.findByRole('navigation', { name: 'Conversations' })

describe('conversations', () => {
  it('lists them and marks the open one', async () => {
    open()

    const nav = await list()
    expect(await within(nav).findByRole('link', { name: 'Passwords' })).toHaveAttribute(
      'aria-current',
      'page',
    )
    expect(within(nav).getByRole('link', { name: 'Billing' })).not.toHaveAttribute('aria-current')
  })

  it('opens another and starts a new one', async () => {
    const chat = open()
    const nav = await list()

    await chat.user.click(await within(nav).findByRole('link', { name: 'Billing' }))
    expect(chat.router.state.location.pathname).toBe('/repositories/1/chat/c2')

    await chat.user.click(within(nav).getByRole('link', { name: 'New conversation' }))
    expect(chat.router.state.location.pathname).toBe('/repositories/1/chat')
  })

  it('renames one', async () => {
    const chat = open()
    await chat.user.click(await screen.findByRole('button', { name: 'Rename Passwords' }))
    const box = screen.getByRole('textbox', { name: 'Conversation title' })
    expect(box).toHaveFocus()
    expect(box).toHaveAttribute('maxlength', '200')

    await chat.user.clear(box)
    await chat.user.type(box, 'Sign in{Enter}')

    expect(await screen.findByRole('link', { name: 'Sign in' })).toBeVisible()
    expect(chat.changes).toContainEqual({
      method: 'PATCH',
      path: '/conversations/c1',
      body: { title: 'Sign in' },
    })
  })

  it('leaves the title alone when renaming is cancelled', async () => {
    const chat = open()
    await chat.user.click(await screen.findByRole('button', { name: 'Rename Passwords' }))

    await chat.user.keyboard('{Escape}')

    expect(screen.getByRole('button', { name: 'Rename Passwords' })).toHaveFocus()
    expect(chat.changes).toEqual([])
  })

  it('deletes one after confirmation and leaves it', async () => {
    const chat = open()
    await chat.user.click(await screen.findByRole('button', { name: 'Delete Passwords' }))
    const dialog = screen.getByRole('dialog', { name: 'Delete Passwords?' })

    await chat.user.click(within(dialog).getByRole('button', { name: 'Delete conversation' }))

    await waitFor(() => {
      expect(screen.queryByRole('link', { name: 'Passwords' })).not.toBeInTheDocument()
    })
    expect(chat.router.state.location.pathname).toBe('/repositories/1/chat')
  })

  it('loads older messages on request', async () => {
    const chat = openChat(
      {
        conversations: two,
        messages: {
          c1: [
            question({ id: 'q0', content: 'The oldest question' }),
            message({ id: 'a0' }),
            question(),
            cited(),
          ],
        },
        pageSize: 2,
      },
      '/repositories/1/chat/c1',
    )
    await screen.findByText('How are passwords checked?')
    expect(screen.queryByText('The oldest question')).not.toBeInTheDocument()

    await chat.user.click(screen.getByRole('button', { name: 'Load older messages' }))

    expect(await screen.findByText('The oldest question')).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Load older messages' })).not.toBeInTheDocument()
  })
})
