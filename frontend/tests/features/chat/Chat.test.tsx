import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { systemInfo } from '../../fakeApi'
import { answered, cited, conversation, message, openChat, question, ready } from '../../fakeChat'
import { jsonResponse } from '../../fakeFetch'
import { frame } from '../../stream'

const one = [conversation('c1', 'Passwords')]
const started = [
  frame('started', { question_id: 'q1', trace_id: 't' }),
  frame('stage', { stage: 'generating' }),
  frame('delta', { text: 'Half an **answer**' }),
]

function saved(...messages: ReturnType<typeof message>[]) {
  return openChat({ conversations: one, messages: { c1: messages } }, '/repositories/1/chat/c1')
}

describe('starting', () => {
  it('shows the repository, its tabs and suggested questions', async () => {
    openChat()

    expect(await screen.findByRole('heading', { level: 1, name: 'owner/repo' })).toBeVisible()
    const tabs = screen.getByRole('navigation', { name: 'Repository' })
    expect(within(tabs).getByRole('link', { name: 'Chat' })).toHaveAttribute('aria-current', 'page')
    expect(
      await screen.findByRole('button', { name: 'How is `POST /login` handled?' }),
    ).toBeVisible()
  })

  it('fills the box with a suggestion without sending it', async () => {
    const chat = openChat()

    await chat.user.click(await screen.findByRole('button', { name: 'Where is `greet` used?' }))

    expect(await chat.box()).toHaveValue('Where is `greet` used?')
    expect(await chat.box()).toHaveFocus()
    expect(chat.asked).toEqual([])
  })

  it('creates a conversation with the first question and opens it', async () => {
    const chat = openChat({ replies: [answered(cited())] })

    await chat.send('How are passwords checked?')

    expect(await screen.findByText('Checked against sources')).toBeVisible()
    expect(chat.router.state.location.pathname).toBe('/repositories/1/chat/c1')
    expect(chat.asked[0]).toMatchObject({ content: 'How are passwords checked?' })
    expect(screen.getAllByText('How are passwords checked?').length).toBeGreaterThan(0)
    expect(await chat.box()).toHaveValue('')
    expect(screen.getByRole('button', { name: /^Source 1: app\/auth.py/ })).toBeVisible()
  })

  it('sends with Enter and keeps Shift+Enter for a new line', async () => {
    const chat = openChat()

    await chat.user.type(await chat.box(), 'one{Shift>}{Enter}{/Shift}two')
    expect(chat.asked).toEqual([])
    await chat.user.keyboard('{Enter}')

    await waitFor(() => {
      expect(chat.asked[0]?.content).toBe('one\ntwo')
    })
  })

  it('does not send an empty question and limits its length', async () => {
    const chat = openChat()

    expect(await chat.box()).toHaveAttribute('maxlength', '2000')
    await chat.user.type(await chat.box(), '   ')

    expect(screen.getByRole('button', { name: 'Send' })).toBeDisabled()
  })

  it('sends the filters that were chosen', async () => {
    const chat = openChat()

    await chat.box()
    await chat.user.click(screen.getByText('Search filters'))
    await chat.user.selectOptions(screen.getByLabelText('Language'), 'python')
    await chat.user.type(screen.getByLabelText('Folder'), 'app/')
    await chat.user.selectOptions(screen.getByLabelText('Kind of file'), 'test')
    await chat.send('Why?')

    await waitFor(() => {
      expect(chat.asked[0]?.filters).toEqual({
        languages: ['python'],
        path_prefix: 'app/',
        file_kinds: ['test'],
        symbol_kinds: [],
      })
    })
  })

  it('says which settings are missing and blocks sending', async () => {
    openChat({
      system: { ...systemInfo, questions_enabled: false, missing_settings: ['VOYAGE_APIKEY'] },
    })

    expect(await screen.findByText('VOYAGE_APIKEY')).toBeVisible()
    expect(screen.getByRole('textbox', { name: 'Your question' })).toBeDisabled()
  })

  it('explains that an unindexed repository cannot be asked about', async () => {
    openChat({ repository: { ...ready, current: null, state: 'indexing' } })

    expect(await screen.findByText('This repository is not ready yet.')).toBeVisible()
    expect(screen.queryByRole('textbox', { name: 'Your question' })).not.toBeInTheDocument()
  })
})

describe('while the answer is written', () => {
  it('marks the text unverified, shows progress and offers stop', async () => {
    const chat = openChat({ replies: [{ frames: started, hold: true }] })

    await chat.send('Why?')

    const live = await screen.findByRole('article', { name: 'Answer being written' })
    expect(live).toHaveTextContent('Unverified')
    expect(await within(live).findByText('answer')).toBeVisible()
    expect(within(live).queryByRole('button', { name: /Source/ })).not.toBeInTheDocument()
    expect(screen.getByRole('status', { name: 'Answer status' })).toHaveTextContent('Writing')
    expect(screen.getByRole('button', { name: 'Stop' })).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Send' })).not.toBeInTheDocument()
  })

  it('stops, keeps the question and offers retry', async () => {
    const chat = openChat({ replies: [{ frames: started, hold: true }, answered(cited())] })
    await chat.send('Why?')
    await screen.findByRole('article', { name: 'Answer being written' })

    await chat.user.click(screen.getByRole('button', { name: 'Stop' }))

    expect(chat.aborted).toEqual([true])
    expect(await screen.findByText('Stopped before an answer was saved.')).toBeVisible()
    expect(screen.queryByText(/Half an/)).not.toBeInTheDocument()
    await chat.user.click(screen.getByRole('button', { name: 'Retry' }))
    await waitFor(() => {
      expect(chat.asked[1]).toMatchObject({ content: 'Why?', retry_of: 'q1' })
    })
    expect(await screen.findByText('Checked against sources')).toBeVisible()
  })

  it('shows a failure with its reference and offers retry', async () => {
    const failed = question({ status: 'failed' })
    const chat = openChat({
      replies: [
        {
          frames: [
            frame('started', { question_id: 'q1', trace_id: 't' }),
            frame('error', {
              code: 'answer_service_unavailable',
              message: 'The answer service is unavailable.',
              details: {},
              trace_id: 'trace-77',
            }),
          ],
          saved: [failed],
        },
      ],
    })

    await chat.send('Why?')

    expect(await screen.findByRole('alert')).toHaveTextContent('The answer service is unavailable.')
    expect(screen.getByRole('alert')).toHaveTextContent('trace-77')
    expect(screen.getByRole('button', { name: 'Retry' })).toBeVisible()
  })

  it('keeps the question in the box when it is refused', async () => {
    const chat = openChat({
      replies: [
        {
          response: jsonResponse(
            {
              code: 'invalid_request',
              message: 'An answer is already being written.',
              trace_id: 't',
            },
            409,
          ),
        },
      ],
    })

    await chat.send('Why?')

    expect(await screen.findByRole('alert')).toHaveTextContent('already being written')
    expect(await chat.box()).toHaveValue('Why?')
  })
})

describe('saved answers', () => {
  it('opens a conversation with its messages in order', async () => {
    saved(question(), cited())

    const articles = await screen.findAllByRole('article')
    expect(articles.map((a) => a.getAttribute('aria-label'))).toEqual(['Your question', 'Answer'])
  })

  it('marks unsupported parts', async () => {
    const content = 'Cited.\n\nNot cited.'
    saved(
      question(),
      message({
        content,
        outcome: 'partly_supported',
        unsupported_spans: [{ start: 8, end: content.length }],
      }),
    )

    expect(await screen.findByText('Partly supported')).toBeVisible()
    expect(screen.getByText('Not supported by a source')).toBeVisible()
  })

  it('gives tips and closest files when there is not enough evidence', async () => {
    const chat = saved(
      question(),
      message({
        content: 'There is not enough evidence in this repository to answer that.',
        outcome: 'not_enough_evidence',
        tips: ['use_exact_name', 'remove_filters', 'open_closest_file'],
        closest_files: ['app/auth.py'],
      }),
    )

    expect(await screen.findByText('Not enough evidence')).toBeVisible()
    expect(screen.getByText('Name a function, class or file exactly.')).toBeVisible()
    expect(screen.getByText('Remove the search filters and ask again.')).toBeVisible()
    await chat.user.click(screen.getByRole('button', { name: 'app/auth.py' }))
    const panel = await screen.findByRole('complementary', { name: 'Source' })
    expect(await within(panel).findByRole('region', { name: 'app/auth.py' })).toBeVisible()
  })

  it('says when search was limited, the answer cut short or history left out', async () => {
    saved(question(), message({ search_limited: true, truncated: true, history_trimmed: true }))

    expect(await screen.findByText(/Search was limited/)).toBeVisible()
    expect(screen.getByText(/cut short/)).toBeVisible()
    expect(screen.getByText(/Earlier turns were not used/)).toBeVisible()
  })

  it('offers retry for a question left stopped', async () => {
    const chat = saved(question({ status: 'stopped' }))

    await chat.user.click(await screen.findByRole('button', { name: 'Retry' }))

    await waitFor(() => {
      expect(chat.asked[0]).toMatchObject({ retry_of: 'q1' })
    })
  })

  it('says a conversation does not exist', async () => {
    openChat({}, '/repositories/1/chat/missing')

    expect(await screen.findByText('That conversation does not exist.')).toBeVisible()
  })
})

describe('announcements and switching', () => {
  const status = () => screen.getByRole('status', { name: 'Answer status' })

  it('announces that the answer is ready and its outcome', async () => {
    const chat = openChat({ replies: [answered(cited())] })

    await chat.send('Why?')

    await waitFor(() => {
      expect(status()).toHaveTextContent('Answer ready. Checked against sources.')
    })
  })

  it('announces a stop', async () => {
    const chat = openChat({ replies: [{ frames: started, hold: true }] })
    await chat.send('Why?')
    await screen.findByRole('article', { name: 'Answer being written' })

    await chat.user.click(screen.getByRole('button', { name: 'Stop' }))

    expect(status()).toHaveTextContent('Answer stopped.')
  })

  it('closes the source when another conversation is opened', async () => {
    const chat = openChat(
      {
        conversations: [conversation('c1', 'Passwords'), conversation('c2', 'Billing')],
        messages: { c1: [question(), cited()], c2: [] },
      },
      '/repositories/1/chat/c1',
    )
    await chat.user.click(await screen.findByRole('button', { name: /^Source 1/ }))
    await screen.findByRole('complementary', { name: 'Source' })

    await chat.user.click(screen.getByRole('link', { name: 'Billing' }))

    expect(screen.queryByRole('complementary', { name: 'Source' })).not.toBeInTheDocument()
  })
})
