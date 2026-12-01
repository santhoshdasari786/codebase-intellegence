/** Syntax colouring, loaded only when code is first shown. */

import type { HighlighterCore, LanguageInput } from 'shiki/core'

export interface Token {
  content: string
  style: Record<string, string>
}

const GRAMMARS: Record<string, () => LanguageInput> = {
  python: () => import('shiki/dist/langs/python.mjs'),
  typescript: () => import('shiki/dist/langs/typescript.mjs'),
  tsx: () => import('shiki/dist/langs/tsx.mjs'),
  javascript: () => import('shiki/dist/langs/javascript.mjs'),
  jsx: () => import('shiki/dist/langs/jsx.mjs'),
  json: () => import('shiki/dist/langs/json.mjs'),
  toml: () => import('shiki/dist/langs/toml.mjs'),
  yaml: () => import('shiki/dist/langs/yaml.mjs'),
  markdown: () => import('shiki/dist/langs/markdown.mjs'),
}

const BY_SUFFIX: Record<string, string> = {
  py: 'python',
  ts: 'typescript',
  tsx: 'tsx',
  js: 'javascript',
  mjs: 'javascript',
  cjs: 'javascript',
  jsx: 'jsx',
  json: 'json',
  toml: 'toml',
  yml: 'yaml',
  yaml: 'yaml',
  md: 'markdown',
}

/** Colouring a very large file would freeze the page, so it is shown plain. */
export const MAX_HIGHLIGHT_CHARS = 200_000

export function grammarFor(path: string, language: string | null): string | null {
  const suffix = path.slice(path.lastIndexOf('.') + 1).toLowerCase()
  const name = BY_SUFFIX[suffix] ?? language
  return name !== null && name in GRAMMARS ? name : null
}

let highlighter: Promise<HighlighterCore> | undefined

async function create(): Promise<HighlighterCore> {
  // The JavaScript engine needs no WebAssembly, which the content policy would block.
  const [{ createHighlighterCore }, { createJavaScriptRegexEngine }] = await Promise.all([
    import('shiki/core'),
    import('shiki/engine/javascript'),
  ])
  return createHighlighterCore({
    themes: [
      import('shiki/dist/themes/github-light-default.mjs'),
      import('shiki/dist/themes/github-dark-default.mjs'),
    ],
    langs: [],
    engine: createJavaScriptRegexEngine({ forgiving: true }),
  })
}

/** The tokens of each line, coloured for both themes. */
export async function tokenize(code: string, grammar: string): Promise<Token[][]> {
  const load = GRAMMARS[grammar]
  if (!load) throw new Error(`no grammar for ${grammar}`)
  highlighter ??= create()
  const shiki = await highlighter
  await shiki.loadLanguage(load())
  const { tokens } = shiki.codeToTokens(code, {
    lang: grammar,
    themes: { light: 'github-light-default', dark: 'github-dark-default' },
    defaultColor: false,
  })
  return tokens.map((line) =>
    line.map((token) => ({ content: token.content, style: token.htmlStyle ?? {} })),
  )
}
