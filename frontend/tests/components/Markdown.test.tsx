import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import type { Schemas } from '../../src/api/client'
import { Markdown } from '../../src/components/Markdown'

function citation(ordinal: number, content: string, block: string): Schemas['Citation'] {
  // The server counts characters, not UTF-16 units.
  const characters = (text: string) => Array.from(text).length
  const start = characters(content.slice(0, content.indexOf(block)))
  return {
    ordinal,
    answer_start: start,
    answer_end: start + characters(block),
    file_path: `app/file${ordinal}.py`,
    file_id: `f${ordinal}`,
    line_start: ordinal,
    line_end: ordinal + 2,
    excerpt: 'x',
    stale: false,
  }
}

function span(content: string, block: string): Schemas['Span'] {
  const found = citation(1, content, block)
  return { start: found.answer_start, end: found.answer_end }
}

describe('markdown', () => {
  it('never turns hostile content into elements or requests', () => {
    const hostile = [
      '<script>alert(1)</script>',
      '<img src="https://evil.invalid/a.png" onerror="alert(1)">',
      '![tracker](https://evil.invalid/b.png)',
      '[click](javascript:alert(1)) and [site](https://evil.invalid/page)',
      '<https://evil.invalid/auto> https://evil.invalid/bare',
      '<iframe src="https://evil.invalid"></iframe>',
    ].join('\n\n')

    const { container } = render(<Markdown content={hostile} />)

    for (const selector of ['script', 'img', 'iframe', 'a', '[href]', '[src]', '[onerror]']) {
      expect(container.querySelector(selector)).toBeNull()
    }
    // The reader can still see what was linked.
    expect(container).toHaveTextContent('site (https://evil.invalid/page)')
    expect(container).toHaveTextContent('tracker')
  })

  it('formats headings, lists and code', () => {
    const { container } = render(
      <Markdown content={'## Title\n\n- one\n- `two`\n\n```python\nx = 1\n```\n'} />,
    )

    expect(screen.getByRole('heading', { name: 'Title' })).toBeInTheDocument()
    expect(screen.getAllByRole('listitem')).toHaveLength(2)
    expect(container.querySelector('pre')).toHaveTextContent('x = 1')
  })

  it('puts each citation on the block it supports', async () => {
    const content = '🙂 First claim.\n\n- Second claim.\n  - Nested claim.\n\n```\ncode()\n```'
    const open = vi.fn()
    const citations = [
      citation(1, content, '🙂 First claim.'),
      citation(2, content, '- Second claim.'),
      citation(3, content, '- Nested claim.'),
      citation(4, content, '```\ncode()\n```'),
    ]

    const { container } = render(<Markdown content={content} citations={citations} onCite={open} />)

    const buttons = screen.getAllByRole('button')
    expect(buttons).toHaveLength(4)
    expect(container.querySelector('p')).toContainElement(buttons[0] ?? null)
    const items = screen.getAllByRole('listitem')
    expect(within(items[1] as HTMLElement).getByRole('button')).toHaveAccessibleName(
      'Source 3: app/file3.py, lines 3 to 5',
    )
    await userEvent.setup().click(buttons[0] as HTMLElement)
    expect(open).toHaveBeenCalledWith(citations[0], buttons[0])
  })

  it('labels a citation from an earlier version', () => {
    const content = 'Claim.'
    const stale = { ...citation(1, content, content), stale: true, file_id: null }

    render(<Markdown content={content} citations={[stale]} onCite={() => undefined} />)

    expect(screen.getByRole('button')).toHaveAccessibleName(/earlier version/)
  })

  it('keeps a citation that matches no block', () => {
    const lost = { ...citation(1, 'Claim.', 'Claim.'), answer_start: 500, answer_end: 510 }

    render(<Markdown content="Claim." citations={[lost]} onCite={() => undefined} />)

    expect(screen.getByRole('button', { name: /Source 1/ })).toBeInTheDocument()
  })

  it('marks unsupported blocks in words', () => {
    const content = 'Supported.\n\nNot supported.\n\n- Also not.'

    render(
      <Markdown
        content={content}
        unsupported={[span(content, 'Not supported.'), span(content, '- Also not.')]}
      />,
    )

    const marks = screen.getAllByText('Not supported by a source')
    expect(marks).toHaveLength(2)
    expect(screen.getByText('Supported.').closest('p')).not.toHaveAttribute('data-unsupported')
  })

  it('sets general background apart', () => {
    render(<Markdown content={'General note: hashing is slow on purpose.'} />)

    expect(screen.getByText(/hashing is slow/).closest('p')).toHaveAttribute('data-general')
  })
})
