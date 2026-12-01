import type { FileNode } from '../../api/explorer'

export interface Folder {
  folders: Map<string, Folder>
  files: { name: string; file: FileNode }[]
}

export function buildTree(files: FileNode[]): Folder {
  const root: Folder = { folders: new Map(), files: [] }
  for (const file of files) {
    const parts = file.path.split('/')
    const name = parts.pop() ?? file.path
    let folder = root
    for (const part of parts) {
      let next = folder.folders.get(part)
      if (!next) {
        next = { folders: new Map(), files: [] }
        folder.folders.set(part, next)
      }
      folder = next
    }
    folder.files.push({ name, file })
  }
  return root
}
