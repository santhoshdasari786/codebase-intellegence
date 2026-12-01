import { useVirtualizer } from '@tanstack/react-virtual'
import { useEffect, useMemo, useRef, useState } from 'react'
import { grammarFor, MAX_HIGHLIGHT_CHARS, type Token, tokenize } from '../lib/highlight'
import type { LineRange } from './lines'

/** Above this, only the lines in view are drawn. */
const VIRTUAL_FROM = 500
const LINE_HEIGHT = 20

interface Props {
  content: string
  language: string | null
  /** The file's path: names the region and chooses the colouring. */
  label: string
  highlight?: LineRange | undefined
  /** The number of the first line, for an excerpt. */
  firstLine?: number
}

function useTokens(code: string, grammar: string | null): Token[][] | null {
  const [coloured, setColoured] = useState<{ code: string; tokens: Token[][] } | null>(null)

  useEffect(() => {
    if (grammar === null || code.length > MAX_HIGHLIGHT_CHARS) return
    let current = true
    tokenize(code, grammar).then(
      (tokens) => {
        if (current) setColoured({ code, tokens })
      },
      // Plain text is a good enough result if colouring cannot load.
      () => undefined,
    )
    return () => {
      current = false
    }
  }, [code, grammar])

  return coloured?.code === code ? coloured.tokens : null
}

function Line({
  number,
  text,
  tokens,
  highlighted,
}: {
  number: number
  text: string
  tokens: Token[] | undefined
  highlighted: boolean
}) {
  return (
    <div
      data-line={number}
      data-highlighted={highlighted || undefined}
      className="flex h-5 min-w-max border-l-4 border-transparent pr-4 data-highlighted:border-accent data-highlighted:bg-mark"
    >
      <span className="w-14 shrink-0 pr-3 text-right text-muted select-none">{number}</span>
      <code className="whitespace-pre">
        {tokens
          ? tokens.map((token, index) => (
              <span key={index} data-token="" className="code-token" style={token.style}>
                {token.content}
              </span>
            ))
          : text}
      </code>
    </div>
  )
}

export function CodeView({ content, language, label, highlight, firstLine = 1 }: Props) {
  const lines = useMemo(() => content.replace(/\n$/, '').split('\n'), [content])
  const tokens = useTokens(content, grammarFor(label, language))
  const scroller = useRef<HTMLDivElement>(null)
  const virtual = lines.length > VIRTUAL_FROM

  // eslint-disable-next-line react-hooks/incompatible-library -- not memoised by hand here
  const rows = useVirtualizer({
    count: virtual ? lines.length : 0,
    getScrollElement: () => scroller.current,
    estimateSize: () => LINE_HEIGHT,
    overscan: 20,
  })

  const start = highlight?.start
  useEffect(() => {
    if (start === undefined) return
    const index = start - firstLine
    if (virtual) {
      rows.scrollToIndex(index, { align: 'center' })
      return
    }
    const element = scroller.current?.querySelector(`[data-line="${start}"]`)
    if (element && 'scrollIntoView' in element) element.scrollIntoView({ block: 'center' })
  }, [start, content, virtual, firstLine, rows])

  const line = (index: number) => {
    const number = index + firstLine
    return (
      <Line
        key={number}
        number={number}
        text={lines[index] ?? ''}
        tokens={tokens?.[index]}
        highlighted={
          highlight !== undefined && number >= highlight.start && number <= highlight.end
        }
      />
    )
  }

  return (
    <>
      {highlight && (
        <p className="sr-only">
          {highlight.start === highlight.end
            ? `Line ${highlight.start} is highlighted.`
            : `Lines ${highlight.start} to ${highlight.end} are highlighted.`}
        </p>
      )}
      <div
        ref={scroller}
        role="region"
        aria-label={label}
        // A scrolling region must be reachable with the keyboard.
        tabIndex={0}
        className="max-h-[70vh] overflow-auto rounded-lg border border-line bg-panel py-2 font-mono text-xs leading-5"
      >
        {virtual ? (
          <div className="relative min-w-max" style={{ height: rows.getTotalSize() }}>
            {rows.getVirtualItems().map((item) => (
              <div
                key={item.key}
                className="absolute top-0 left-0 min-w-full"
                style={{ transform: `translateY(${item.start}px)` }}
              >
                {line(item.index)}
              </div>
            ))}
          </div>
        ) : (
          lines.map((_, index) => line(index))
        )}
      </div>
    </>
  )
}
