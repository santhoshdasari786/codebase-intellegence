# US5: dependencies and relationships

**State on 2026-12-01: in progress.** The data is extracted and stored (phase 4). There is no screen or read API yet.

## Built

Dependencies from `pyproject.toml` (including Poetry), requirements files and
`package.json`, each with its manifest and lines. Imports resolved to a repository file, a
declared package, the standard library, or marked unresolved.

## Tests

`backend/tests/analysis/test_manifests.py` and `test_imports.py`: every declared
dependency of the fixtures is listed (target 95%).

## Not done yet

- The dependency screen and relationship views (phases 5 and 7).
- A package that is only installed through another one, such as `starlette` with FastAPI,
  is shown as unresolved.
- TypeScript path aliases are not resolved. An import of a generated file that was
  skipped is unresolved.
