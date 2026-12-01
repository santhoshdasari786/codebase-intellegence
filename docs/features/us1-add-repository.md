# US1: add a repository and see it indexed

**State on 2026-12-01: in progress.** A repository is fetched, unpacked, filtered,
stripped of secrets, stored and shown as ready. Code analysis and search data are not
built (phases 4 and 5), so symbols, endpoints and dependencies are zero, and
repositories added now must be re-indexed after those phases.

## Built

| Part | Behaviour |
| --- | --- |
| GitHub link | Form checked, then repository and ref checked with GitHub before anything is stored; the commit is downloaded as ZIP without credentials |
| ZIP upload | Size capped while read; entry list and limits checked before anything is stored |
| Extraction | Every entry checked again while written; links never created; files private and not executable |
| Filtering | All twelve skip reasons, nested `.gitignore` files, manifests read despite ignore rules |
| Secrets | Secret files left out; patterns replaced without changing line numbers, before storage |
| Jobs | One at a time, stage and file counts, stopped by delete, marked interrupted on shutdown or restart |
| Publishing | One transaction; a failed run leaves no rows or files |
| Screens | Add form, list that updates, overview with progress, failure with retry, summary and skipped files |

## Tests

- `backend/tests/sources/`, `ingestion/`, `jobs/`: unsafe archives, GitHub with faked
  HTTP, every skip reason on a made-up repository with planted fake secrets, hostile text
  for the redaction rules, failures in each stage, delete and shutdown during a job.
- `frontend/tests/features/repositories/`: form, list, progress, failure, retry, summary.
- Run by hand in the container on 2026-12-01: all 14 unsafe archives rejected with
  nothing left; the made-up repository gave 19 indexed and 29 skipped files with no
  planted secret in the database or logs; `pallets/itsdangerous` became ready in about 3
  seconds (49 files); a missing repository and a missing branch were reported at once;
  a failed ZIP was retried from the screen.

## Acceptance criteria

AC-01, AC-02, AC-03 and AC-05 are met for what is built. AC-04 holds for stored
content and logs; nothing is shown in a source viewer or sent to an AI service yet, so
those parts are checked later.

## Known problems

- The pattern rules also remove harmless sample values. In `pallets/itsdangerous`, 8
  test and documentation values such as `secret_key="..."` were replaced.
- Adding a GitHub repository makes two API calls and its job two more, against GitHub's
  limit of 60 an hour without sign-in.
- While an upload is parsed, a temporary copy also sits in the system temporary folder.
- The restart recovery is covered by unit tests, not tried by stopping a running
  container.
- Narrow layouts were checked at 508 pixels, not 375.
- "Open the existing repository" opens it; offering a re-index there comes in phase 7.
