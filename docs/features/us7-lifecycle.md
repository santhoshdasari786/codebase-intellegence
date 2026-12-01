# US7: re-index and delete repositories

**State on 2026-12-01: in progress.** Delete and the re-index service are built. The
screen offers a new run only after a failure.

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

## Not done yet

- Re-index buttons for a ready repository and notices on earlier citations (phase 7).
- Search tables do not exist yet; phase 5 must remove their rows explicitly.
- AC-17 is not complete until the above is done.
