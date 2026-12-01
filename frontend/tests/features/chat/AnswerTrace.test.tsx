import { render, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { cited, conversation, openChat, question, trace } from '../../fakeChat'
import { AnswerTraceView } from '../../../src/features/chat/AnswerTraceView'

describe('how this was found', () => {
  it('opens on request with the search, files, check, time and usage', async () => {
    const chat = openChat(
      { conversations: [conversation('c1', 'x')], messages: { c1: [question(), cited()] } },
      '/repositories/1/chat/c1',
    )
    const button = await screen.findByRole('button', { name: 'How this was found' })
    expect(button).toHaveAttribute('aria-expanded', 'false')

    await chat.user.click(button)

    expect(button).toHaveAttribute('aria-expanded', 'true')
    const panel = await screen.findByRole('region', { name: 'How this was found' })
    expect(await within(panel).findByText('password checking')).toBeVisible()
    expect(panel).toHaveTextContent('verify')
    expect(panel).toHaveTextContent('Language: python')
    const files = within(panel).getByRole('table', { name: 'Files considered' })
    expect(files).toHaveTextContent('app/auth.py')
    expect(files).toHaveTextContent('1–6')
    expect(files).toHaveTextContent('0.912')
    expect(within(files).getByRole('row', { name: /docs\/guide.md/ })).toHaveTextContent('No')
    expect(panel).toHaveTextContent('1 kept, 2 removed')
    expect(panel).toHaveTextContent('10.9 s')
    expect(within(panel).getByRole('table', { name: 'Usage' })).toHaveTextContent('2,243')
    expect(panel).toHaveTextContent('Estimated cost: $0.026304')
    expect(panel).toHaveTextContent('not a charge')
  })

  it('shows usage without a cost when a price is missing', () => {
    render(<AnswerTraceView trace={{ ...trace, estimated_cost_usd: null }} />)

    expect(screen.getByText(/No estimate: a price is not set/)).toBeVisible()
    expect(screen.getByRole('table', { name: 'Usage' })).toBeVisible()
  })

  it('says when no answer was generated', () => {
    render(<AnswerTraceView trace={{ ...trace, citation_check: null }} />)

    expect(screen.getByText('No answer was generated, so nothing was checked.')).toBeVisible()
  })
})
