# US7: re-index and delete repositories

**State on 2026-12-01: built.** Backend (phases 2, 3 and 5) and screens (phases 2 and 7).

## Built (phase 2)

Delete asks for confirmation by name and says that data already sent outside cannot be
recalled. The service hides the repository and cancels its job, removes uploaded and work
files, then removes its rows in one transaction. If it stops part way the repository stays
hidden; adding the same source again finishes the deletion first.

## Tests

- `backend/tests/repositories/test_delete.py`: no rows or files left (every table is
  checked, so later tables are covered), other repositories untouched, unfinished
  deletion.
- Frontend tests and a run in the browser: Cancel and Escape keep the repository and
  return focus; after deleting, focus moves to the list heading.

## Added in phase 3

- Delete stops a running job and waits for it before removing anything.
- An interrupted deletion is finished at the next start.
- `POST /repositories/{id}/reindex` and `/reindex/zip`: refused while a job runs; the
  published version stays until the new one succeeds; a ZIP belonging to another
  repository is refused. Tests: `backend/tests/repositories/test_reindex.py`.

## Added in phase 5

- A new version, with its search data, is invisible until it is published in one step. A
  failed run keeps the old index.
- Delete removes search rows, and deleted code is overwritten on disk. Deleting a
  repository at the 2,000-file limit took about 6 seconds.

## Added in phase 6

- Deleting a repository removes its conversations and ends an answer being written.
- A re-index marks earlier citations stale; their saved excerpt is kept.

## Screens (phase 7)

Re-index on the overview (a new file for uploads), progress while the earlier version stays
in use, notices on the list and other tabs, and delete from the overview. Tests:
`frontend/tests/features/repositories/Lifecycle.test.tsx`. In a browser and its test
container: re-index, a refused unsafe re-index with the old version kept, earlier
citations marked, and delete.
