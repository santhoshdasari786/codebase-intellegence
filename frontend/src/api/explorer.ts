import { apiRequest, type Schemas } from './client'
import { withQuery } from './query'

export type FileNode = Schemas['FileNode']
export type FileDetail = Schemas['FileDetail']
export type CodeSymbol = Schemas['Symbol']
export type Endpoint = Schemas['Endpoint']
export type Dependency = Schemas['Dependency']
export type ImportRef = Schemas['ImportRef']

const repository = (id: string) => `/repositories/${encodeURIComponent(id)}`

export function listFiles(
  repositoryId: string,
  signal?: AbortSignal,
): Promise<Schemas['FileTree']> {
  return apiRequest(`${repository(repositoryId)}/files`, { signal })
}

export function getFile(
  repositoryId: string,
  fileId: string,
  signal?: AbortSignal,
): Promise<FileDetail> {
  return apiRequest(`${repository(repositoryId)}/files/${encodeURIComponent(fileId)}`, { signal })
}

export function searchSymbols(
  repositoryId: string,
  q: string,
  cursor: string | null,
  signal?: AbortSignal,
): Promise<Schemas['Page_Symbol_']> {
  return apiRequest(withQuery(`${repository(repositoryId)}/symbols`, { q, cursor }), { signal })
}

export function listEndpoints(
  repositoryId: string,
  { q, method, cursor }: { q: string; method: string; cursor: string | null },
  signal?: AbortSignal,
): Promise<Schemas['EndpointPage']> {
  const path = `${repository(repositoryId)}/endpoints`
  return apiRequest(withQuery(path, { q, method, cursor }), { signal })
}

export function listDependencies(
  repositoryId: string,
  { q, scope, cursor }: { q: string; scope: string; cursor: string | null },
  signal?: AbortSignal,
): Promise<Schemas['Page_Dependency_']> {
  const path = `${repository(repositoryId)}/dependencies`
  return apiRequest(withQuery(path, { q, scope, cursor }), { signal })
}

export function listDependencyFiles(
  repositoryId: string,
  dependencyId: string,
  cursor: string | null,
  signal?: AbortSignal,
): Promise<Schemas['Page_ImportRef_']> {
  const path = `${repository(repositoryId)}/dependencies/${encodeURIComponent(dependencyId)}/files`
  return apiRequest(withQuery(path, { cursor }), { signal })
}

export function getRelationships(
  repositoryId: string,
  fileId: string,
  signal?: AbortSignal,
): Promise<Schemas['Relationships']> {
  const path = `${repository(repositoryId)}/files/${encodeURIComponent(fileId)}/relationships`
  return apiRequest(path, { signal })
}
