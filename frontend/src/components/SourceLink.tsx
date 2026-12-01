import { Link } from 'react-router'
import { filePath } from './paths'

/** A file and its lines, opening in the explorer. */
export function SourceLink({
  repositoryId,
  path,
  start,
  end,
}: {
  repositoryId: string
  path: string
  start: number | null
  end: number | null
}) {
  const lines = start === null ? undefined : { start, end: end ?? start }
  const shown = lines
    ? `:${lines.start === lines.end ? lines.start : `${lines.start}–${lines.end}`}`
    : ''
  return (
    <Link
      to={filePath(repositoryId, path, lines)}
      className="font-mono text-xs break-all text-accent underline underline-offset-2"
    >
      {path}
      {shown}
    </Link>
  )
}
