import { useId } from 'react'
import type { ImportRef } from '../../api/explorer'
import { SourceLink } from '../../components/SourceLink'

const RESOLUTIONS: Record<ImportRef['resolution'], string> = {
  file: 'In this repository',
  package: 'Package',
  stdlib: 'Standard library',
  unresolved: 'Unresolved',
}

/** What a file imports, or the places that import it. */
export function ImportList({
  repositoryId,
  title,
  items,
  incoming,
}: {
  repositoryId: string
  title: string
  items: ImportRef[]
  incoming: boolean
}) {
  const id = useId()
  return (
    <div className="min-w-0">
      <h3 id={id} className="mb-1 text-sm font-semibold">
        {title}
      </h3>
      {items.length === 0 ? (
        <p className="text-sm text-muted">Nothing found.</p>
      ) : (
        <ul aria-labelledby={id} className="space-y-2">
          {items.map((item) => (
            <li key={`${item.file_id}:${item.line_start}:${item.raw_target}`} className="text-sm">
              {incoming ? (
                <SourceLink
                  repositoryId={repositoryId}
                  path={item.path}
                  start={item.line_start}
                  end={item.line_end}
                />
              ) : (
                <>
                  <code className="break-all">{item.raw_target}</code>{' '}
                  <span
                    className={`text-xs ${item.resolution === 'unresolved' ? 'text-warning' : 'text-muted'}`}
                  >
                    {RESOLUTIONS[item.resolution]}
                  </span>
                  <br />
                  <SourceLink
                    repositoryId={repositoryId}
                    path={item.path}
                    start={item.line_start}
                    end={item.line_end}
                  />
                  {item.target_path && (
                    <>
                      <span className="text-muted"> → </span>
                      <SourceLink
                        repositoryId={repositoryId}
                        path={item.target_path}
                        start={null}
                        end={null}
                      />
                    </>
                  )}
                </>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
