import type { LineRange } from './lines'

/** The explorer's address for a file, optionally at some lines. */
export function filePath(repositoryId: string, path: string, lines?: LineRange): string {
  const encoded = path.split('/').map(encodeURIComponent).join('/')
  const suffix = lines ? `?lines=${lines.start}-${lines.end}` : ''
  return `/repositories/${encodeURIComponent(repositoryId)}/files/${encoded}${suffix}`
}

export function readLines(value: string | null): LineRange | undefined {
  const match = /^(\d+)(?:-(\d+))?$/.exec(value ?? '')
  if (!match) return undefined
  const start = Number(match[1])
  const end = Number(match[2] ?? match[1])
  return start >= 1 && end >= start ? { start, end } : undefined
}
