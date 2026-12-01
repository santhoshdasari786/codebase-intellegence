---
name: "speckit-docs-update"
description: "Update README summary, status, notes and docs after functionality is completed. Run as the after_implement and after_converge hook."
compatibility: "Requires spec-kit project structure with .specify/ directory"
metadata:
  author: "project"
  source: ".specify/extensions.yml"
---

# Update docs and notes for completed work

Rules come from `AGENTS.md` ("Definition of done", "Documentation", "Notes and the
owner's voice"). This skill changes documents only. Never change application code, and
never commit.

## 1. Find what was completed

- Read `.specify/feature.json`, then that feature's `tasks.md` and `spec.md`.
- Compare with the changed files (`git status`, `git diff`) and this session's check
  results.
- A piece of functionality is completed only if its tasks are ticked, its checks ran and
  passed, and it was exercised in the running app. Otherwise call it "in progress" and
  say what is missing.
- If nothing was completed since the newest README note, report that and stop.

## 2. Ask for the owner's thinking

Ask the owner one short question: what they thought or decided about this work, and why.
Record their answer in their words. If they give none, record only what happened. Never
invent reasons, opinions or experiences, and never turn an accepted recommendation into
the owner's own reasoning.

## 3. Update the documents

| File | Change |
| --- | --- |
| `README.md` Summary | A few plain sentences on what works now |
| `README.md` Status | State of each step or user story |
| `README.md` Setup | Commands that were actually run and work |
| `README.md` Limits and deferred work | Skipped edge cases and deferred items |
| `README.md` Notes | A dated entry, newest first, under each matching heading |
| `docs/features/` | The story's implementation and testing notes: built, tested, skipped, known problems |
| `docs/` | Pages that no longer match the code; new pages listed in `mkdocs.yml` |
| `AGENTS.md` | Current state and commands, if they changed |
| `.env.example` | New or removed settings, if the file exists |

Never write the "Owner to write" cells. You may add facts or questions beside them.

Notes use short sentences, first person only for what the owner said, and concrete
detail. No marketing words, filler or emoji.

If a requirement changed, say so. It goes to `spec.md` first.

## 4. Verify and report

Run `uvx --with mkdocs-material mkdocs build --strict`. Report the files changed, the
build result, anything marked in progress, and any check that was not run.
