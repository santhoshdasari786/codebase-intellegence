# 0007: Hybrid retrieval and reranking

**Status**: Accepted by the owner on 2026-12-01. **Date**: 2026-11-30

## Context

Retrieval must find exact identifiers and concepts, merge both, and know when evidence is
too weak to answer.

## Decision drivers

Exact definitions never lost, better ordering of merged results, a usable relevance score
for declining, latency and cost.

## Options considered

| Option | Quality | Cost | Privacy |
| --- | --- | --- | --- |
| Rank fusion only | Good baseline, no calibrated score | Free | Local |
| Voyage `rerank-3` | Relevance score per piece | $0.05 per million tokens, 200M free | Hosted, same vendor as embeddings |
| Voyage `rerank-3-lite` | Lighter | $0.02 per million, 200M free | Hosted |
| Local cross-encoder (for example through `fastembed`) | Depends on model; general text models are weak on code | Free | Local, adds model download and CPU time |
| Ask the LLM to rank | Good | Highest, slow | Hosted |

Reranker quality was not measured for this record.

## Chosen approach

1. Exact symbol, file, endpoint and package matches; FTS5 BM25; vector search.
2. Reciprocal rank fusion (k = 60), keeping the top 40.
3. Rerank with `rerank-3`. Up to three exact definition matches are always kept.
4. If there is no exact match and the best score is below `EVIDENCE_MIN_SCORE`, answer
   "not enough evidence" without calling the LLM.

`RERANK_ENABLED=false` falls back to fusion order. The threshold is set from the
evaluation set, not guessed. Until trial runs set it, no score cut-off applies.

## Privacy and integration

Code pieces go to Voyage under the same terms as [0002](0002-embedding-model.md). A
`Reranker` interface with a pass-through implementation. About 40 pieces per question.

## Tradeoffs and limitations

- One more network call and its latency.
- A threshold tuned on two repositories may not suit others.
- With reranking off, only the model and the citation check can decline.

## Future migration

Swap in a local cross-encoder through the interface.

## Consequences

Each question makes one more external call. The decline threshold has to be maintained
with the evaluation set.

## Reconsideration criteria

Reranking does not improve recall or declining on the evaluation set, or adds more than
1 s at the 90th percentile.

## Measured results (2026-12-02)

Reranking raised the mean reciprocal rank from 0.87 to 0.98 and provides the scores the
evidence cut-off needs; recall was 100% either way on this set. The cut-off is 0.45 (see
[configuration](../reference/configuration.md#evidence-cut-off)). Piece sizes of 400, 800 and
1,500 tokens gave identical results on files this small, so that choice is untested.
