import { useOutletContext } from 'react-router'
import type { ReadyRepository } from './RepositoryShell'

export function useReadyRepository(): ReadyRepository {
  return useOutletContext<ReadyRepository>()
}
