import { Children, isValidElement, type ReactNode, useMemo } from 'react'
import ReactMarkdown, { type Components, type ExtraProps } from 'react-markdown'
import type { Schemas } from '../api/client'
import { answerBlocks } from './answerBlocks'
import { CitationButton, type OpenCitation } from './CitationButton'

interface Props {
  content: string
  citations?: Schemas['Citation'][]
  unsupported?: Schemas['Span'][]
  onCite?: OpenCitation
}

const NOTHING: never[] = []

function property(node: ExtraProps['node'], name: string): string | undefined {
  const value = node?.properties[name]
  return typeof value === 'string' ? value : undefined
}

function UnsupportedLabel() {
  return (
    <span className="mr-1.5 inline-block rounded bg-warning-soft px-1.5 text-[11px] font-medium text-warning">
      Not supported by a source
    </span>
  )
}

/**
 * Show model or repository text as Markdown without ever loading or running anything:
 * raw HTML is dropped, images become their description and links are written out.
 */
export function Markdown({ content, citations = NOTHING, unsupported = NOTHING, onCite }: Props) {
  // Filled while the tree is built, which happens before anything below is rendered.
  const unplaced: Schemas['Citation'][] = []
  const plugins = [answerBlocks({ content, citations, unsupported, unplaced })]

  const components = useMemo<Components>(() => {
    const chips = (node: ExtraProps['node']): ReactNode => {
      const wanted = property(node, 'dataCites')?.split(' ').map(Number) ?? []
      if (!onCite || wanted.length === 0) return null
      return (
        <span className="ml-1">
          {citations
            .filter((citation) => wanted.includes(citation.ordinal))
            .map((citation) => (
              <CitationButton key={citation.ordinal} citation={citation} onCite={onCite} />
            ))}
        </span>
      )
    }
    const marked = (node: ExtraProps['node']) => ({
      'data-unsupported': property(node, 'dataUnsupported'),
      'data-general': property(node, 'dataGeneral'),
    })
    const label = (node: ExtraProps['node']) =>
      property(node, 'dataUnsupported') ? <UnsupportedLabel /> : null
    const flagged =
      'data-unsupported:rounded-r data-unsupported:border-l-4 data-unsupported:border-warning data-unsupported:pl-3'
    const heading = ({ node, children }: ExtraProps & { children?: ReactNode }) => (
      <h3 className="mt-4 mb-1 font-semibold">
        {children}
        {chips(node)}
      </h3>
    )

    return {
      p: ({ node, children }) => (
        <p
          {...marked(node)}
          className={`my-2 ${flagged} data-general:rounded-md data-general:bg-canvas data-general:px-3 data-general:py-2 data-general:text-muted`}
        >
          {label(node)}
          {children}
          {chips(node)}
        </p>
      ),
      li: ({ node, children }) => {
        const parts = Children.toArray(children)
        // Citations belong to the item's own text, before any list inside it.
        const nested = parts.findIndex(
          (part) => isValidElement(part) && (part.type === 'ul' || part.type === 'ol'),
        )
        const own = nested < 0 ? parts.length : nested
        return (
          <li {...marked(node)} className={`my-1 ${flagged}`}>
            {label(node)}
            {parts.slice(0, own)}
            {chips(node)}
            {parts.slice(own)}
          </li>
        )
      },
      pre: ({ node, children }) => (
        <div {...marked(node)} className={`my-2 ${flagged}`}>
          {label(node)}
          <pre
            // A scrolling block must be reachable with the keyboard.
            tabIndex={0}
            className="overflow-x-auto rounded-lg border border-line bg-canvas p-3 text-xs leading-5"
          >
            {children}
          </pre>
          {chips(node)}
        </div>
      ),
      code: ({ children }) => (
        <code className="rounded bg-canvas px-0.5 font-mono text-[0.9em] break-words [pre_&]:bg-transparent [pre_&]:p-0 [pre_&]:break-normal">
          {children}
        </code>
      ),
      ul: ({ children }) => <ul className="my-2 list-disc pl-5">{children}</ul>,
      ol: ({ children, start }) => (
        <ol start={start} className="my-2 list-decimal pl-5">
          {children}
        </ol>
      ),
      h1: heading,
      h2: heading,
      h3: heading,
      h4: heading,
      h5: heading,
      h6: heading,
      a: ({ children, href }) => {
        const text = Children.toArray(children)
          .filter((child) => typeof child === 'string')
          .join('')
        return (
          <span className="break-all">
            {children}
            {href && href !== text ? ` (${href})` : ''}
          </span>
        )
      },
      img: ({ alt }) => <span className="text-muted">[image{alt ? `: ${alt}` : ''}]</span>,
    }
  }, [citations, onCite])

  return (
    <div className="break-words">
      <ReactMarkdown skipHtml rehypePlugins={plugins} components={components}>
        {content}
      </ReactMarkdown>
      <Unplaced citations={unplaced} onCite={onCite} />
    </div>
  )
}

function Unplaced({
  citations,
  onCite,
}: {
  citations: Schemas['Citation'][]
  onCite: OpenCitation | undefined
}) {
  if (!onCite || citations.length === 0) return null
  return (
    <p className="mt-2 text-sm">
      <span className="text-muted">Sources: </span>
      {citations.map((citation) => (
        <CitationButton key={citation.ordinal} citation={citation} onCite={onCite} />
      ))}
    </p>
  )
}
