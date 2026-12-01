# US5: dependencies and relationships

**State on 2026-12-01: built.** Data (phases 4 and 5) and screen (phase 7). Checked in a
browser on a made-up repository.

## Built

Dependencies from `pyproject.toml` (including Poetry), requirements files and
`package.json`, each with its manifest and lines. Imports resolved to a repository file, a
declared package, the standard library, or marked unresolved.

## Tests

`backend/tests/analysis/test_manifests.py` and `test_imports.py`: every declared
dependency of the fixtures is listed (target 95%).

## Screen (phase 7)

Declared packages with constraint, scope and manifest line, the files that import each
one, and for a chosen file what it imports and what imports it. Tests:
`frontend/tests/features/dependencies/`.

## Known problems

- A package that is only installed through another one, such as `starlette` with FastAPI,
  is shown as unresolved.
- TypeScript path aliases are not resolved. An import of a generated file that was
  skipped is unresolved.
