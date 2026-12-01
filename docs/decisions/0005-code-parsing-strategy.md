# 0005: Code parsing strategy

**Status**: Accepted by the owner on 2026-12-01. **Date**: 2026-11-30

## Context

Python, TypeScript and JavaScript need symbols, endpoints (FastAPI, Flask, Express),
imports and code-aware chunks with exact line numbers. Broken files must not stop
indexing, and no repository code may run.

## Decision drivers

1. One approach for three languages.
2. Tolerance of syntax errors.
3. Exact positions.
4. Never executes or installs repository code.
5. Works offline and in containers.

## Options considered

| Option | Languages | Error tolerance | Notes |
| --- | --- | --- | --- |
| tree-sitter with official grammar packages | All three | Yes, partial trees | Syntax only, no types |
| `tree-sitter-language-pack` | Hundreds | Yes | Far more than needed; grammar delivery not verified here |
| Python `ast` plus the TypeScript compiler | All three | `ast` fails on any error | Needs Node in the backend |
| LibCST plus a JavaScript parser | Mixed | Limited | Two models to maintain |
| Language servers | All three | Yes | Heavy, may need project dependencies |
| ctags | All three | Yes | Weak endpoint and import detail |
| Regular expressions | Any | n/a | Fragile |

All options are free and local, so no code leaves the machine for parsing.

## Chosen approach

`tree-sitter` 0.27 with `tree-sitter-python` 0.25, `tree-sitter-javascript` 0.25 and
`tree-sitter-typescript` 0.23 (TypeScript and TSX). Manifests are read with `tomllib`,
`packaging` and `json`.

Changed on 2026-12-01, accepted by the owner: the first design used query files for each
language. Measured with `tree-sitter` 0.27, a query on broken input is quadratic
(200,000 open brackets took 20 s), so a repository could stall indexing. One linear walk
collects the nodes, with their parents, and the extractors read that. The same walk takes
0.01 s on that input.

Checked on 2026-11-30: these versions load together, return correct lines for decorators,
classes, methods and calls, parse TSX, and flag a broken Python file while still returning
the definitions before the error. The broken class itself was not returned.

## Python and FastAPI integration

A `LanguageParser` interface per language returns Pydantic results. Parsing runs in a
worker thread so the API stays responsive.

## Tradeoffs and limitations

- No type resolution, so call graphs and dynamic imports are out of reach.
- Endpoint paths built at run time are marked unresolved.
- Router prefixes are joined only when written as literal text where the router is made
  or mounted. A prefix held in a named constant, as in `prefix=API_PREFIX`, is shown as
  `{?}` and the route is marked unresolved.
- TypeScript path aliases are not resolved.
- Where a definition is lost to a syntax error, the text is still chunked by line windows.

## Future migration

Add a grammar and an extractor for a new language. Type-aware analysis could use SCIP or
language servers behind the same interface.

## Consequences

Each new language needs a grammar and an extractor. Questions that need type information
cannot be answered from analysis alone.

## Reconsideration criteria

- Endpoint recall is below 90% or dependency recall below 95% on fixtures.
- Users need cross-file call graphs.
