# 0004: RAG orchestration

**Status**: Accepted by the owner on 2026-12-01. **Date**: 2026-11-30

## Context

The pipeline is fixed: understand the question, search, merge, rerank, build context,
generate, check citations. There is no agent loop.

## Decision drivers

1. Readable, testable code that can be explained line by line.
2. Control over line numbers, repository isolation and citation checks.
3. Strict typing with Pyright.
4. Few dependencies and little churn.

## Options considered

| Option | Gains | Costs |
| --- | --- | --- |
| Plain Python services and vendor SDKs | Full control, small dependency set | We write merging, chunking and retries |
| LlamaIndex (0.14) | Ready indexing, retrievers, code splitting | Its node and citation model must be adapted to ours |
| LangChain / LangGraph (core 1.8) | Many integrations, graph workflows | Abstractions a linear pipeline does not use |
| Haystack (3.5) | Explicit typed pipelines | Another model to learn for little gain here |

All are free and open source. Run-time cost and quality depend on the models and
retrieval, not on the framework.

## Chosen approach

No orchestration framework. `QuestionService` calls small components through typed
interfaces, with Pydantic models between steps.

## Privacy, integration and performance

No added network calls or telemetry. Async services plug directly into FastAPI. No
framework overhead.

## Tradeoffs and limitations

- Rank fusion, context budgeting and tracing are ours to write and test.
- Adding a new data source or provider takes a little more work.

## Future migration

Components are already separate, so each can be wrapped as a framework node later.

## Consequences

The team owns search fusion, context building, retries and tracing, and tests them
directly.

## Reconsideration criteria

- The assistant needs multi-step tool use, such as following references across files.
- Several providers or retrieval strategies must be switched often.
