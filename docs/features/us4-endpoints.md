# US4: API explorer

**State on 2026-12-01: in progress.** The data is extracted, stored and readable
through the API (phases 4 and 5). There is no screen yet.

## Built

FastAPI, Flask and Express routes, one row per method, with prefixes and mounts written
as literal text joined across files. Paths built at run time are marked unresolved.

## Tests

`backend/tests/analysis/test_endpoints.py`: every endpoint of the three fixture
applications is listed (target 90%). On this project's own code all 13 routes were found,
11 of them marked unresolved because their prefix is a named constant.

## Not done yet

- The endpoint screen (phase 7).
- Prefixes held in constants or settings are not worked out.
