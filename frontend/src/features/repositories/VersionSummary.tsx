import { useId } from 'react'
import type { Repository } from '../../api/repositories'
import { formatDateTime, plural } from '../../components/format'
import { languageList } from './labels'

type Version = NonNullable<Repository['current']>

export function VersionSummary({ version }: { version: Version }) {
  const id = useId()
  const skipped = Object.values(version.skipped).reduce((sum, count) => sum + count, 0)

  return (
    <section aria-labelledby={id} className="rounded-xl border border-line bg-panel p-5">
      <h2 id={id} className="text-lg font-semibold">
        Summary
      </h2>
      <p className="mt-1 text-sm text-muted">
        Indexed {formatDateTime(version.indexed_at)} · version{' '}
        <code>{version.revision.slice(0, 7)}</code>
      </p>
      <ul className="mt-4 grid gap-3 sm:grid-cols-3">
        {[
          `${plural(version.files_indexed, 'file')} indexed`,
          `${plural(skipped, 'file')} skipped`,
          `${plural(version.redactions, 'secret')} removed`,
        ].map((fact) => (
          <li key={fact} className="rounded-lg bg-canvas px-4 py-3 font-medium">
            {fact}
          </li>
        ))}
      </ul>
      <p className="mt-2 text-xs text-muted">
        Secrets are removed using pattern rules, which can miss secrets.
      </p>
      <h3 className="mt-5 text-sm font-semibold">Found in the code</h3>
      <p className="mt-1 text-sm">
        {[
          plural(version.symbols, 'symbol'),
          plural(version.endpoints, 'endpoint'),
          plural(version.dependencies, 'dependency', 'dependencies'),
        ].join(' · ')}
      </p>
      {version.parse_problems > 0 && (
        <p className="mt-1 text-sm text-warning">
          {plural(version.parse_problems, 'file')} could not be fully read. Their text is still
          stored.
        </p>
      )}
      <h3 className="mt-5 text-sm font-semibold">Languages</h3>
      <ul className="mt-2 flex flex-wrap gap-2">
        {languageList(version.languages).map(([language, count]) => (
          <li
            key={language}
            aria-label={language}
            className="rounded-full border border-line px-3 py-1 text-sm"
          >
            {language} <span className="text-muted">{count}</span>
          </li>
        ))}
      </ul>
    </section>
  )
}
