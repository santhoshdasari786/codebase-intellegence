# Configuration

Read from environment variables with pydantic-settings. The scaffold adds `.env.example`
with these names. Keys are secrets and are never logged.

| Variable | Default | Purpose |
| --- | --- | --- |
| `ANTHROPIC_API_KEY` | none | Answers |
| `VOYAGE_API_KEY` | none | Embeddings and reranking |
| `LLM_MODEL` | `claude-opus-5-5` | Answer model |
| `QUERY_MODEL` | same as `LLM_MODEL` | Follow-up rewriting |
| `LLM_EFFORT` | `low` | Thinking depth |
| `LLM_MAX_OUTPUT_TOKENS` | `16000` | Includes thinking |
| `LLM_FALLBACKS_ENABLED` | `true` | Retry declined requests on another model |
| `EMBEDDING_MODEL` | `voyage-code-4` | Must give 1,024 dimensions: `voyage-code-4`, `voyage-4`, `voyage-4-lite` or `voyage-4-large`. Others stop startup. Changing it requires re-indexing |
| `RERANK_ENABLED` | `true` | |
| `RERANK_MODEL` | `rerank-3` | |
| `EVIDENCE_MIN_SCORE` | unset | Decline threshold, set after trial evaluation runs; unset means no score cut-off |
| `EVIDENCE_MAX_PIECES` | `12` | |
| `EVIDENCE_MAX_TOKENS` | `20000` | |
| `HISTORY_MAX_TOKENS` | `4000` | |
| `DATA_DIR` | `./data` | Database and temporary files |
| `MAX_ZIP_BYTES` | 100 MB | |
| `MAX_EXTRACTED_BYTES` | 500 MB | |
| `MAX_ARCHIVE_FILES` | `10000` | |
| `MAX_INDEXABLE_FILES` | `2000` | |
| `MAX_FILE_BYTES` | 1 MB | |
| `MAX_EXPANSION_RATIO` | `100` | |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1` | |
| `GITHUB_TIMEOUT_SECONDS` | `30` | 2 retries |
| `SEARCH_TIMEOUT_SECONDS` | `30` | Embedding and reranking, 3 retries |
| `ANSWER_FIRST_TEXT_TIMEOUT_SECONDS` | `60` | 2 retries before text starts |
| `LOG_LEVEL` | `INFO` | |
| `PRICE_TABLE` | list prices below | US dollars per million tokens by model, for cost estimates |

The default `PRICE_TABLE` is this JSON; setting the variable replaces it:
`{"claude-opus-5-5": {"input": 4, "output": 20}, "voyage-code-4": {"input": 0.12}, "rerank-3": {"input": 0.05}}`.
These list prices were read on 2026-11-30, may be out of date and ignore free allowances. A model without a
price shows token usage only.
