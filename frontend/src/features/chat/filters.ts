import type { Schemas } from '../../api/client'

export type Filters = Required<Schemas['SearchFilters']>
type FileKind = Filters['file_kinds'][number]
type SymbolKind = Filters['symbol_kinds'][number]

export const NO_FILTERS: Filters = {
  languages: [],
  path_prefix: null,
  file_kinds: [],
  symbol_kinds: [],
}

export const FILE_KINDS: [FileKind, string][] = [
  ['source', 'Source'],
  ['test', 'Tests'],
  ['docs', 'Documentation'],
  ['config', 'Configuration'],
  ['manifest', 'Package manifests'],
  ['other', 'Other'],
]

export const SYMBOL_KINDS: [SymbolKind, string][] = [
  ['function', 'Functions'],
  ['method', 'Methods'],
  ['class', 'Classes'],
  ['interface', 'Interfaces'],
  ['type', 'Types'],
  ['enum', 'Enums'],
  ['constant', 'Constants'],
]
