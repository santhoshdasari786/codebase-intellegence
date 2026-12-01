/** Attach citations and unsupported marks to the blocks of a formatted answer. */

import type { Element, ElementContent, Root } from 'hast'
import type { Schemas } from '../api/client'

const BLOCKS = new Set(['p', 'li', 'pre', 'table', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6'])

/** Turn a count of characters (as the server counts) into a string position. */
function positions(content: string): (characters: number) => number {
  const units: number[] = [0]
  for (const character of content) units.push((units.at(-1) ?? 0) + character.length)
  return (characters) => units[characters] ?? content.length + 1
}

function blocksOf(node: Root | Element, found: Element[] = []): Element[] {
  for (const child of node.children) {
    if (child.type !== 'element') continue
    if (BLOCKS.has(child.tagName)) found.push(child)
    blocksOf(child, found)
  }
  return found
}

/** The innermost block holding a string position: later blocks in the list are deeper. */
function holding(blocks: Element[], offset: number): Element | undefined {
  return blocks.findLast((block) => {
    const start = block.position?.start.offset
    const end = block.position?.end.offset
    return start !== undefined && end !== undefined && start <= offset && offset < end
  })
}

function textOf(node: ElementContent): string {
  if (node.type === 'text') return node.value
  return node.type === 'element' ? node.children.map(textOf).join('') : ''
}

export interface Marks {
  content: string
  citations: Schemas['Citation'][]
  unsupported: Schemas['Span'][]
  /** Filled with the citations that matched no block. */
  unplaced: Schemas['Citation'][]
}

export function answerBlocks({ content, citations, unsupported, unplaced }: Marks) {
  return () => (tree: Root) => {
    const at = positions(content)
    const blocks = blocksOf(tree)
    unplaced.length = 0
    for (const citation of citations) {
      const block = holding(blocks, at(citation.answer_end) - 1)
      if (!block) {
        unplaced.push(citation)
        continue
      }
      const earlier = block.properties['dataCites']
      const list = typeof earlier === 'string' ? `${earlier} ` : ''
      block.properties['dataCites'] = `${list}${citation.ordinal}`
    }
    for (const span of unsupported) {
      const block = holding(blocks, at(span.end) - 1)
      if (block) block.properties['dataUnsupported'] = 'true'
    }
    for (const block of blocks) {
      if (block.tagName === 'p' && textOf(block).startsWith('General note:')) {
        block.properties['dataGeneral'] = 'true'
      }
    }
  }
}
