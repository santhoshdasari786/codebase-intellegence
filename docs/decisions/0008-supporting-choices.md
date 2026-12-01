# 0008: Supporting technical choices

**Status**: Accepted by the owner. The choices were accepted with the plan on 2026-12-01
and recorded here the same day.

## Context

Five smaller choices shape security and how the application runs.

## Decision drivers

Safety, few moving parts, exact line numbers and easy local running.

## Options considered and chosen approach

| Topic | Chosen | Alternatives | Why |
| --- | --- | --- | --- |
| GitHub download | Commit ZIP over HTTPS | `git clone`, tar archive | One safety path with ZIP; no git binary, hooks or submodules |
| Secret detection | Own file name list and patterns | `detect-secrets` (latest release 2024), gitleaks binary | Line-preserving redaction with no extra dependency |
| Database access | Standard `sqlite3` and numbered SQL migrations | SQLAlchemy and Alembic | Virtual tables suit plain SQL |
| Answer streaming | Server-sent events over POST | WebSockets, polling | One direction is enough |
| Containers | One image and one service; a separate compose file for development | Separate web server | Fewest parts |

## Tradeoffs

Our own secret patterns catch fewer secrets than a dedicated scanner. Plain SQL means
writing mapping code. Anonymous GitHub access is rate limited.

## Consequences

The pattern list in [ingestion](../architecture/ingestion.md#secrets) must be maintained.
The interface says secret removal can miss secrets.

## Reconsideration criteria

A real secret is missed in the fixtures or in use; a second database is adopted; or
two-way communication is needed.
