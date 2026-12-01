import { useReadyRepository } from '../repositories/useReadyRepository'
import { FileImports } from './FileImports'
import { Packages } from './Packages'

export function Dependencies() {
  const repository = useReadyRepository()
  const version = repository.current.indexed_at
  return (
    <div className="space-y-6">
      <Packages repositoryId={repository.id} version={version} />
      <FileImports repositoryId={repository.id} version={version} />
    </div>
  )
}
