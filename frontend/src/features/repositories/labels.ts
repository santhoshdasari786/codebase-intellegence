import type { Repository, SkipReason } from '../../api/repositories'

export const POLL_MILLISECONDS = 1000

export type Stage = NonNullable<NonNullable<Repository['latest_job']>['stage']>

export const STATES: Record<Repository['state'], { label: string; style: string }> = {
  queued: { label: 'Queued', style: 'bg-accent-soft text-ink' },
  indexing: { label: 'Indexing', style: 'bg-accent-soft text-ink' },
  ready: { label: 'Ready', style: 'border border-success text-success' },
  failed: { label: 'Failed', style: 'border border-danger text-danger' },
}

export const STAGES: Record<Stage, string> = {
  fetching: 'Downloading',
  extracting: 'Unpacking',
  discovering: 'Finding files',
  analysing: 'Reading code',
  chunking: 'Splitting into pieces',
  embedding: 'Building search data',
  publishing: 'Finishing',
}

/** The stages a run goes through today. Later phases add the missing ones. */
export const PIPELINE: readonly Stage[] = [
  'fetching',
  'extracting',
  'discovering',
  'analysing',
  'publishing',
]

export const SKIP_REASONS: Record<SkipReason, string> = {
  vcs: 'Version control data',
  dependency_dir: 'Dependency folder',
  build_output: 'Build output',
  binary: 'Binary file',
  generated: 'Generated file',
  minified: 'Minified file',
  ignored: 'Ignored by the repository',
  secret_file: 'Likely secret file',
  too_large: 'Too large',
  encoding: 'Unreadable encoding',
  lfs_pointer: 'Large file pointer',
  link: 'Link',
}

export function languageList(languages: Record<string, number>): [string, number][] {
  return Object.entries(languages).sort(([, a], [, b]) => b - a)
}
