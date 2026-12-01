import type { Message } from '../../api/conversations'
import type { Stage } from './useAnswers'

export const STAGES: Record<Stage, string> = {
  understanding: 'Reading the question',
  retrieving: 'Searching the code',
  generating: 'Writing the answer',
  checking: 'Checking the sources',
}

export const OUTCOMES: Record<NonNullable<Message['outcome']>, { label: string; style: string }> = {
  answered: { label: 'Checked against sources', style: 'border-success text-success' },
  partly_supported: { label: 'Partly supported', style: 'border-warning text-warning' },
  not_enough_evidence: { label: 'Not enough evidence', style: 'border-line text-muted' },
}

export const TIPS: Record<Message['tips'][number], string> = {
  use_exact_name: 'Name a function, class or file exactly.',
  remove_filters: 'Remove the search filters and ask again.',
  open_closest_file: 'Open one of the closest files below.',
}
