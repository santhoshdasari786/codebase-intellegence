# US4: API explorer

**State on 2026-12-01: built.** Data (phases 4 and 5) and screen (phase 7). Checked in a
browser on a made-up repository.

## Built

FastAPI, Flask and Express routes, one row per method, with prefixes and mounts written
as literal text joined across files. Paths built at run time are marked unresolved.

## Tests

`backend/tests/analysis/test_endpoints.py`: every endpoint of the three fixture
applications is listed (target 90%). On this project's own code all 13 routes were found,
11 of them marked unresolved because their prefix is a named constant.

## Screen (phase 7)

A table with filters by path and method, a link to each source, unresolved paths marked,
and "Ask", which opens a new question about that endpoint without sending it. Tests:
`frontend/tests/features/endpoints/`.

## Known problems

- Prefixes held in constants or settings are not worked out.
