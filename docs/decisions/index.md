# Decisions

One record per significant decision, named `NNNN-title.md`, covering context, decision
drivers, options considered, chosen approach, tradeoffs, consequences (including future
migration) and reconsideration criteria.

The owner accepted all records below on 2026-12-01.

| Record | Decision | Choice |
| --- | --- | --- |
| [0001](0001-llm-provider-and-model.md) | LLM provider and model | Claude Opus 5.5 |
| [0002](0002-embedding-model.md) | Embedding model | `voyage-code-4` |
| [0003](0003-vector-database.md) | Vector database and storage | SQLite with sqlite-vec and FTS5 |
| [0004](0004-rag-orchestration.md) | RAG orchestration | No framework |
| [0005](0005-code-parsing-strategy.md) | Code parsing | tree-sitter |
| [0006](0006-background-jobs.md) | Background jobs | In-process worker |
| [0007](0007-retrieval-and-reranking.md) | Retrieval and reranking | Rank fusion and `rerank-3` |
| [0008](0008-supporting-choices.md) | Download, secrets, database access, streaming, containers | See record |
| [0009](0009-claude-subscription-access.md) | Claude access | Subscription by default, API key optional |
