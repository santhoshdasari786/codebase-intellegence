import { render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { CodeView } from '../../src/components/CodeView'

const code = 'import os\n\ndef greet(name):\n    return "<script>alert(1)</script>" + name\n'

function line(number: number): HTMLElement | null {
  return document.querySelector(`[data-line="${number}"]`)
}

afterEach(() => {
  vi.restoreAllMocks()
})

describe('code view', () => {
  it('shows each line with its number', () => {
    render(<CodeView content={code} language="python" label="app.py" />)

    expect(screen.getByRole('region', { name: 'app.py' })).toBeInTheDocument()
    expect(line(1)).toHaveTextContent('1import os')
    expect(line(3)).toHaveTextContent('def greet(name):')
    // The final newline does not add an empty line.
    expect(line(5)).toBeNull()
  })

  it('marks highlighted lines in words as well as colour', () => {
    render(
      <CodeView content={code} language="python" label="app.py" highlight={{ start: 3, end: 4 }} />,
    )

    expect(screen.getByText('Lines 3 to 4 are highlighted.')).toBeInTheDocument()
    expect(line(2)).not.toHaveAttribute('data-highlighted')
    expect(line(3)).toHaveAttribute('data-highlighted')
    expect(line(4)).toHaveAttribute('data-highlighted')
  })

  it('starts at the highlighted lines', () => {
    const scroll = vi.fn()
    HTMLElement.prototype.scrollIntoView = scroll
    render(
      <CodeView content={code} language="python" label="app.py" highlight={{ start: 4, end: 4 }} />,
    )

    expect(scroll).toHaveBeenCalled()
    expect(scroll.mock.contexts[0]).toBe(line(4))
  })

  it('shows markup in a file as text', async () => {
    render(<CodeView content={code} language="python" label="app.py" />)

    await waitFor(() => {
      expect(line(3)?.querySelector('[data-token]')).not.toBeNull()
    })
    expect(line(4)).toHaveTextContent('<script>alert(1)</script>')
    expect(document.querySelector('script')).toBeNull()
  })

  it('shows a language it cannot colour as plain text', () => {
    render(<CodeView content="a = 1" language={null} label="x" />)

    expect(line(1)).toHaveTextContent('a = 1')
  })

  it('draws only part of a large file, around the highlight', async () => {
    // The test environment has no layout, so the visible height is given here.
    vi.spyOn(HTMLElement.prototype, 'offsetHeight', 'get').mockReturnValue(600)
    vi.spyOn(HTMLElement.prototype, 'offsetWidth', 'get').mockReturnValue(800)
    vi.spyOn(Element.prototype, 'clientHeight', 'get').mockReturnValue(600)
    vi.spyOn(Element.prototype, 'scrollHeight', 'get').mockReturnValue(100_000)
    HTMLElement.prototype.scrollTo = function scrollTo(this: HTMLElement, options?: unknown) {
      this.scrollTop = (options as ScrollToOptions).top ?? 0
      this.dispatchEvent(new Event('scroll'))
    }
    const long = Array.from({ length: 5000 }, (_, index) => `value_${index + 1} = 1`).join('\n')

    render(
      <CodeView
        content={long}
        language="python"
        label="big.py"
        highlight={{ start: 4000, end: 4001 }}
      />,
    )

    await waitFor(() => {
      expect(line(4000)).not.toBeNull()
    })
    expect(document.querySelectorAll('[data-line]').length).toBeLessThan(200)
  })
})
