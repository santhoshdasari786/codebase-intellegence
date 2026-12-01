# Configuration

Read from environment variables with pydantic-settings. `.env.example` holds the keys and
provider choice. Keys are secrets and are never logged.

| Variable | Default | Purpose |
| --- | --- | --- |
| `LLM_PROVIDER` | `subscription` | `subscription` or `api` ([0009](../decisions/0009-claude-subscription-access.md)) |
| `CLAUDE_CODE_OAUTH_TOKEN` | none | Subscription token from `claude setup-token`; optional where `claude` is signed in, required in containers |
| `CLAUDE_BIN` | found on `PATH` | Path to the Claude Code CLI |
| `ANTHROPIC_API_KEY` | none | Required for `api` only |
| `VOYAGE_APIKEY` | none | Model API key for embeddings and reranking |
| `VOYAGE_ENDPOINT` | `ai.mongodb.com` | Host name; the app calls `https://{host}/v1` |
| `LLM_MODEL` | `claude-opus-5-5` | Answer model |
| `QUERY_MODEL` | same as `LLM_MODEL` | Follow-up rewriting |
| `LLM_EFFORT` | `low` | Thinking depth |
| `LLM_MAX_OUTPUT_TOKENS` | `16000` | Includes thinking |
| `LLM_FALLBACKS_ENABLED` | `true` | `api` only: retry declined requests on another model |
| `EMBEDDING_MODEL` | `voyage-code-4` | Must give 1,024 dimensions: `voyage-code-4`, `voyage-4`, `voyage-4-lite` or `voyage-4-large`. Others stop startup. Changing it requires re-indexing |
| `RERANK_ENABLED` | `true` | |
| `RERANK_MODEL` | `rerank-3` | |
| `EVIDENCE_MIN_SCORE` | `0.45` | Below this best rerank score a question is declined without asking the model. `0` turns the cut-off off. See below |
| `EVIDENCE_MAX_PIECES` | `12` | |
| `EVIDENCE_MAX_TOKENS` | `20000` | |
| `HISTORY_MAX_TOKENS` | `4000` | |
| `DATA_DIR` | `./data` | Database and temporary files |
| `STATIC_DIR` | unset | Folder of the built web app to serve; set in the container |
| `MAX_ZIP_BYTES` | 100 MB | |
| `MAX_EXTRACTED_BYTES` | 500 MB | |
| `MAX_ARCHIVE_FILES` | `10000` | |
| `MAX_INDEXABLE_FILES` | `2000` | |
| `MAX_FILE_BYTES` | 1 MB | |
| `MAX_EXPANSION_RATIO` | `100` | |
| `MAX_QUESTION_CHARS` | `2000` | May only be lowered |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1` | |
| `GITHUB_TIMEOUT_SECONDS` | `30` | 2 retries |
| `SEARCH_TIMEOUT_SECONDS` | `30` | Embedding and reranking, 3 retries |
| `ANSWER_FIRST_TEXT_TIMEOUT_SECONDS` | `60` | Retries before text starts: `api` 2, `subscription` 1 |
| `ANSWER_TOTAL_TIMEOUT_SECONDS` | `120` | `subscription` only: ends the `claude` process |
| `LOG_LEVEL` | `INFO` | |
| `PRICE_TABLE` | list prices below | US dollars per million tokens by model, for cost estimates |

The default `PRICE_TABLE` is this JSON; setting the variable replaces it:
`{"claude-opus-5-5": {"input": 4, "output": 20}, "claude-sonnet-5-5": {"input": 2, "output": 10}, "claude-haiku-5-5": {"input": 0.1, "output": 0.5}, "voyage-code-4": {"input": 0.12}, "rerank-3": {"input": 0.05}}`.
These list prices were read on 2026-11-30 (Sonnet and Haiku checked against Anthropic's table
cached 2026-11-03), may be out of date and ignore free allowances. A model without a
price shows token usage only.

## Evidence cut-off

`EVIDENCE_MIN_SCORE` was chosen on 2026-12-01 from a
search-only trial run (in `backend/evals/reports/`) over the 35 evaluation questions with
`voyage-code-4` and `rerank-3`.

| Questions | Best rerank score |
| --- | --- |
| 26 answerable | 0.548 to 0.936 |
| 9 unanswerable | 0.258 to 0.430 |

0.45 declines all nine unanswerable questions and none of the others. It sits nearer the
unanswerable scores than the midpoint (0.49), because the model and the citation check can
still decline later, while a question cut off here gets no answer. A question that names a
definition or a chosen endpoint is never cut off. The set is small and was written for this
project, so treat the value as a starting point. It does not carry over to another
reranking model.

