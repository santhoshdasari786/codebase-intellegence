import type { Schemas } from '../api/client'
import { lineText } from './lines'

export type OpenCitation = (citation: Schemas['Citation'], trigger: HTMLButtonElement) => void

export function CitationButton({
  citation,
  onCite,
}: {
  citation: Schemas['Citation']
  onCite: OpenCitation
}) {
  const { ordinal, file_path: path, line_start: start, line_end: end, stale } = citation
  const name = path.slice(path.lastIndexOf('/') + 1)
  return (
    <button
      type="button"
      aria-label={`Source ${ordinal}: ${path}, ${lineText({ start, end })}${stale ? ', from an earlier version' : ''}`}
      title={`${path}, ${lineText({ start, end })}`}
      onClick={(event) => {
        onCite(citation, event.currentTarget)
      }}
      className="mx-0.5 inline-flex max-w-full items-center gap-1 rounded border border-line bg-canvas px-1.5 py-0.5 align-baseline font-mono text-[11px] leading-4 text-accent hover:border-accent hover:bg-accent-soft"
    >
      <span aria-hidden="true" className="truncate">
        {name}:{start === end ? start : `${start}–${end}`}
        {stale && ' (earlier)'}
      </span>
    </button>
  )
}
