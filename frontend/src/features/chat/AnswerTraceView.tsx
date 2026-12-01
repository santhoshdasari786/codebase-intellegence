import type { ReactNode } from 'react'
import type { AnswerTrace } from '../../api/conversations'

const SERVICES: Record<AnswerTrace['usage'][number]['service'], string> = {
  rewrite: 'Rewriting the question',
  embedding: 'Search data',
  rerank: 'Ranking',
  answer: 'Answer',
}

const TIMINGS: [string, string][] = [
  ['understanding', 'Reading the question'],
  ['retrieving', 'Searching'],
  ['first_text', 'Until the first text'],
  ['generating', 'Writing'],
  ['checking', 'Checking'],
  ['total', 'Total'],
]

function duration(milliseconds: number): string {
  return milliseconds < 1000 ? `${milliseconds} ms` : `${(milliseconds / 1000).toFixed(1)} s`
}

function filterText(filters: AnswerTrace['plan']['filters']): string {
  const parts = [
    filters.languages?.length ? `Language: ${filters.languages.join(', ')}` : '',
    filters.path_prefix ? `Folder: ${filters.path_prefix}` : '',
    filters.file_kinds?.length ? `Kind of file: ${filters.file_kinds.join(', ')}` : '',
    filters.symbol_kinds?.length ? `Kind of definition: ${filters.symbol_kinds.join(', ')}` : '',
  ].filter(Boolean)
  return parts.join(' · ') || 'None'
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div>
      <h4 className="text-xs font-semibold tracking-wide text-muted uppercase">{title}</h4>
      <div className="mt-1">{children}</div>
    </div>
  )
}

const cell = 'py-1 pr-3 align-top'

function Head({ names }: { names: string[] }) {
  return (
    <thead className="text-muted">
      <tr className="border-b border-line">
        {names.map((name) => (
          <th key={name} scope="col" className={`${cell} font-medium`}>
            {name}
          </th>
        ))}
      </tr>
    </thead>
  )
}

/** The search, the files considered, the citation check, the time and the usage. */
export function AnswerTraceView({ trace }: { trace: AnswerTrace }) {
  const { plan, candidates, citation_check: check, usage, timings_ms: timings } = trace
  return (
    <div className="space-y-4">
      <Section title="Searched for">
        <p className="break-words">{plan.query}</p>
        <p className="mt-1 break-words text-muted">
          Names: {plan.identifiers.join(', ') || 'none'}
        </p>
        <p className="break-words text-muted">Filters: {filterText(plan.filters)}</p>
      </Section>

      <Section title="Files considered">
        <div className="max-h-64 overflow-auto" tabIndex={0} role="group" aria-label="Candidates">
          <table aria-label="Files considered" className="w-full text-left text-xs">
            <Head names={['File', 'Lines', 'Found by', 'Score', 'Used']} />
            <tbody>
              {candidates.map((item) => (
                <tr
                  key={`${item.path}:${item.line_start}-${item.line_end}`}
                  className="border-b border-line/60"
                >
                  <td className={`${cell} font-mono break-all`}>{item.path}</td>
                  <td className={`${cell} whitespace-nowrap`}>
                    {item.line_start}–{item.line_end}
                  </td>
                  <td className={cell}>{item.methods.join(', ')}</td>
                  <td className={cell}>{item.score === null ? '–' : item.score.toFixed(3)}</td>
                  <td className={cell}>{item.used ? 'Yes' : 'No'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Section>

      <Section title="Citation check">
        <p>
          {check
            ? `${check.kept} kept, ${check.removed} removed, ${check.unsupported_blocks} parts without a source`
            : 'No answer was generated, so nothing was checked.'}
        </p>
      </Section>

      <Section title="Time">
        <dl className="grid grid-cols-[auto_1fr] gap-x-4">
          {TIMINGS.map(([key, label]) => {
            const value = timings[key]
            return value === undefined ? null : (
              <div key={key} className="contents">
                <dt className="text-muted">{label}</dt>
                <dd>{duration(value)}</dd>
              </div>
            )
          })}
        </dl>
      </Section>

      <Section title="Usage and cost">
        <div className="overflow-x-auto">
          <table aria-label="Usage" className="w-full text-left text-xs">
            <Head names={['Step', 'Model', 'Tokens in', 'Tokens out']} />
            <tbody>
              {usage.map((call, index) => (
                <tr key={index} className="border-b border-line/60">
                  <td className={cell}>{SERVICES[call.service]}</td>
                  <td className={`${cell} break-all`}>{call.model}</td>
                  <td className={cell}>{call.input_tokens.toLocaleString('en')}</td>
                  <td className={cell}>{call.output_tokens.toLocaleString('en')}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-2">
          {trace.estimated_cost_usd === null
            ? 'No estimate: a price is not set for one of the models.'
            : `Estimated cost: $${trace.estimated_cost_usd}`}
        </p>
        <p className="text-xs text-muted">
          An estimate at list prices. With a Claude subscription it is not a charge.
        </p>
      </Section>
    </div>
  )
}
