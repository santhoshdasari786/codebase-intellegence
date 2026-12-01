import { apiRequest, type Schemas } from './client'

export type Repository = Schemas['Repository']
export type RepositoryPage = Schemas['Page_Repository_']

export function listRepositories(
  cursor: string | null,
  signal?: AbortSignal,
): Promise<RepositoryPage> {
  const query = cursor === null ? '' : `?cursor=${encodeURIComponent(cursor)}`
  return apiRequest(`/repositories${query}`, { signal })
}

export function addGitHubRepository(url: string, ref: string | null): Promise<Repository> {
  const body: Schemas['GitHubRepositoryCreate'] = { url, ref }
  return apiRequest('/repositories/github', { method: 'POST', body })
}

export function addZipRepository(file: File, name: string): Promise<Repository> {
  const form = new FormData()
  form.append('file', file)
  if (name) form.append('name', name)
  return apiRequest('/repositories/zip', { method: 'POST', body: form })
}

export function deleteRepository(id: string): Promise<void> {
  return apiRequest(`/repositories/${encodeURIComponent(id)}`, { method: 'DELETE' })
}

export type SkippedFile = Schemas['SkippedFile']
export type SkipReason = SkippedFile['reason']

export function getRepository(id: string, signal?: AbortSignal): Promise<Repository> {
  return apiRequest(`/repositories/${encodeURIComponent(id)}`, { signal })
}

export function listSkippedFiles(
  id: string,
  { reason, cursor }: { reason: SkipReason | null; cursor: string | null },
  signal?: AbortSignal,
): Promise<Schemas['Page_SkippedFile_']> {
  const query = new URLSearchParams()
  if (reason !== null) query.set('reason', reason)
  if (cursor !== null) query.set('cursor', cursor)
  const suffix = query.size > 0 ? `?${query.toString()}` : ''
  return apiRequest(`/repositories/${encodeURIComponent(id)}/skipped-files${suffix}`, { signal })
}

export function reindexGitHub(id: string): Promise<Repository> {
  return apiRequest(`/repositories/${encodeURIComponent(id)}/reindex`, { method: 'POST' })
}

export function reindexZip(id: string, file: File): Promise<Repository> {
  const body = new FormData()
  body.append('file', file)
  return apiRequest(`/repositories/${encodeURIComponent(id)}/reindex/zip`, {
    method: 'POST',
    body,
  })
}

export function isIndexing(repository: Repository): boolean {
  const status = repository.latest_job?.status
  return status === 'queued' || status === 'running'
}
