# US1: add a repository and see it indexed

**State on 2026-12-01: in progress.** A repository can be submitted and listed. Nothing is
fetched, unpacked or indexed yet (phase 3 onwards), so every new repository stays
`queued`.

## Built (phase 2)

| Part | Behaviour |
| --- | --- |
| GitHub link | Only `https://github.com/{owner}/{repo}`, optional `.git`; branch or tag names are checked for form |
| ZIP upload | Request size capped while it is read; type, entry list and limits checked before anything is stored |
| Duplicates | Same owner, repository and ref, or same ZIP content, gives `duplicate_repository` with the existing id |
| Names | `owner/repo[@ref]`, or the ZIP file name, which can be changed when uploading |
| List | Newest first, paged by cursor, with state in words |
| Screen | Add form beside the list, privacy notice, error messages by field, link to an existing duplicate |

## Tests

- `backend/tests/sources/`: accepted and rejected links and refs; corrupt, encrypted,
  unsafe, clashing and over-limit archives.
- `backend/tests/repositories/test_service.py`: storage, duplicates, names, derived
  state, paging, nothing left after a rejected upload.
- `backend/tests/api/test_repositories.py`: status codes, error bodies, size cap with and
  without a declared length.
- `frontend/tests/features/repositories/AddRepository.test.tsx`: form, errors, list.
- Run by hand in the container: add by link, duplicate, ZIP upload, unsafe ZIP, a 101 MB
  upload, a link to another site.

## Not done yet

- AC-01 (a link and a ZIP reach ready) and AC-02 (stage shown while indexing) need the
  ingestion work of phases 3 to 5.
- A GitHub link is not checked against GitHub, so a missing or private repository or a
  missing branch is accepted (ES-002, ES-021 arrive with T057).
- "Open the existing repository" leads to the overview screen, which is not built. Offering
  a re-index for a duplicate also comes later (ES-010).

## Known problems

- While an upload is parsed, a temporary copy sits in the system temporary folder, as
  well as the stored copy in `DATA_DIR/uploads/`.
- Files left by a crash during an upload are not cleaned up until startup cleanup is
  built (T064).
- Narrow layouts were checked at 508 pixels, the smallest the browser window allowed, not
  at 375.
