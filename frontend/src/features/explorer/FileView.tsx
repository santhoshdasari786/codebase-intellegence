import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { type FileNode, getFile } from '../../api/explorer'
import { CodeView } from '../../components/CodeView'
import { ErrorState } from '../../components/ErrorState'
import { plural } from '../../components/format'
import type { LineRange } from '../../components/lines'
import { Loading } from '../../components/Loading'
import { filePath } from '../../components/paths'

interface Props {
  repositoryId: string
  node: FileNode
  highlight: LineRange | undefined
}

const PARSE_NOTES = {
  parsed: '',
  partial: 'This file has syntax errors, so some definitions may be missing.',
  not_parsed: '',
}

export function FileView({ repositoryId, node, highlight }: Props) {
  const query = useQuery({
    queryKey: ['file', repositoryId, node.id],
    queryFn: ({ signal }) => getFile(repositoryId, node.id, signal),
  })
  if (query.isError) {
    return <ErrorState error={query.error} onRetry={() => void query.refetch()} />
  }
  if (!query.data) return <Loading />
  const file = query.data
  const note = PARSE_NOTES[file.parse_status]

  return (
    <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1fr)_14rem]">
      <div className="min-w-0">
        <h2 className="font-mono text-sm font-semibold break-all">{file.path}</h2>
        <p className="mt-0.5 mb-2 flex flex-wrap gap-x-3 text-xs text-muted">
          <span>
            {file.language ?? 'text'} · {plural(file.line_count, 'line')}
          </span>
          <Link
            to={`/repositories/${repositoryId}/dependencies?file=${file.id}`}
            className="text-accent underline underline-offset-2"
          >
            Imports of this file
          </Link>
        </p>
        {file.redaction_count > 0 && (
          <p className="mb-2 text-xs text-warning">
            {file.redaction_count === 1
              ? '1 secret was removed from this file.'
              : `${file.redaction_count} secrets were removed from this file.`}
          </p>
        )}
        {note && <p className="mb-2 text-xs text-warning">{note}</p>}
        <CodeView
          content={file.content}
          language={file.language}
          label={file.path}
          highlight={highlight}
        />
      </div>
      {file.symbols.length > 0 && (
        <div className="min-w-0">
          <h3 className="mb-1 text-sm font-semibold">Symbols</h3>
          <ul aria-label="Symbols" className="max-h-[70vh] overflow-auto">
            {file.symbols.map((symbol) => (
              <li key={symbol.id}>
                <Link
                  to={filePath(repositoryId, file.path, {
                    start: symbol.line_start,
                    end: symbol.line_end,
                  })}
                  replace
                  className="block rounded px-1.5 py-1 text-sm break-all hover:bg-accent-soft"
                >
                  {symbol.qualified_name}{' '}
                  <span className="text-xs text-muted">
                    {symbol.kind}, line {symbol.line_start}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}
