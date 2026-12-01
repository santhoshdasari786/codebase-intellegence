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
