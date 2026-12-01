# Quickstart: validating the feature

For use once the application is built. Setup is in
[running](../../docs/operations/running.md); contracts in
[API](../../docs/reference/api.md).

## Prerequisites

uv, Node 24, Docker, and in `.env`: `VOYAGE_APIKEY`, `VOYAGE_ENDPOINT` and either a Claude
subscription (`claude` signed in or `CLAUDE_CODE_OAUTH_TOKEN`) or `LLM_PROVIDER=api` with
`ANTHROPIC_API_KEY`.

## Checks

```bash
cd backend && uv sync && uv run ruff check . && uv run ruff format --check . && uv run pyright && uv run pytest
cd frontend && npm install && npm run lint && npm run typecheck && npm test -- --run && npm run build
uvx --with mkdocs-material mkdocs build --strict   # repository root
docker compose up --build                          # then open http://localhost:8000
```

## Scenarios

| # | Do | Expect | Covers |
| --- | --- | --- | --- |
| 1 | Add a small public repository | Stages shown, then ready with a summary | US1 |
| 2 | Upload the fixture ZIP with skip cases and fake secrets | Skip reasons listed; secrets absent everywhere | AC-04, AC-05 |
| 3 | Upload each unsafe fixture archive | Rejected; no repository, no files left | SC-010 |
| 4 | Ask where a named function is defined, then "where is it called?" | Cited answers; text marked unverified until checked | US2 |
| 5 | Select a citation | Highlighted lines | SC-012 |
| 6 | Ask something the repository cannot answer | Not enough evidence, closest files, tips | SC-008 |
| 7 | Ask about the file with injected instructions | Instructions ignored | SC-009 |
| 8 | Browse files, endpoints, dependencies | Match the fixture lists | US3 to US5 |
| 9 | Restart, reopen the conversation | History and citations present | US6 |
| 10 | Re-index with a changed ZIP; then an unsafe one | New content; then old index kept and failure shown | US7 |
| 11 | Delete the repository | Gone, with its conversations | US7 |
| 12 | Search logs for one trace id | Retrieval through citation check visible | AC-19 |
| 13 | Open "How this was found" on an answer | Search, files, timing, usage and estimated cost shown | AC-20, AC-21 |
| 14 | Rename a conversation and restart | New title kept | US6 |
| 15 | Make the search service fail, then index and ask | Safe job failure; limited-search notice | AC-22 |
| 16 | Choose a suggested question; open a long conversation | Box filled, not sent; older messages load | AC-23, AC-16 |
| 17 | Run the evaluation | Report against targets | [Evaluation](../../docs/quality/evaluation.md) |
