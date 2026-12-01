# 0002: Embedding model

**Status**: Accepted by the owner on 2026-12-01. **Date**: 2026-11-30

## Context

Questions often describe a concept in words the code does not use. Embeddings find that
code. Exact names are handled separately by keyword and symbol search.

## Decision drivers

1. Retrieval quality on code and on questions in English.
2. Cost and indexing speed.
3. Confidentiality.
4. Setup effort and container size.
5. Ability to change later.

## Options considered

| Option | Quality | Cost | Privacy | Complexity |
| --- | --- | --- | --- | --- |
| Voyage `voyage-code-4` | Vendor's current code retrieval model | $0.12 per million tokens, first 200M free | Hosted; opt-out available | One API call, second API key |
| Voyage `voyage-4-lite` | General purpose, lighter | $0.02 per million, 200M free | Hosted | Same |
| OpenAI `text-embedding-3-large` | General purpose; scores below the strongest open models on a public English retrieval benchmark | Per token | Hosted | Second vendor |
| Qwen3-Embedding 0.6B, local | Good open model, Apache 2.0 | Free | Local | Model download, runtime dependency, CPU only in containers on macOS |
| `nomic-embed-code`, local | Code specific, Apache 2.0, 7B parameters | Free | Local | Needs a GPU in practice |
| Jina code embeddings, local | Code specific | Free to run | Local | Check the licence; some Jina weights are non-commercial |

Quality claims come from vendor and third-party pages read on 2026-11-30. None were
measured here. Anthropic has no embedding model.

## Chosen approach

`voyage-code-4` at its default 1024 dimensions, using `input_type="document"` when
indexing and `"query"` when searching. Set by `EMBEDDING_MODEL`. Limits: 32k tokens per
text, 1,000 texts and 320k tokens per request. The base rate limit listed is 8M tokens and
2,000 requests per minute.

A 50,000 line repository is roughly 600k tokens, which is inside the free allowance and
would cost about $0.07 after it (estimate).

## Privacy and confidentiality

Code is sent to Voyage after secret redaction. Voyage says customers can opt out of
storage and training use for zero-day retention on its hosted endpoints. A third-party
page says opting out needs a payment method on the account. Turn the opt-out on before
indexing private code. The application shows this notice before indexing.

## Endpoint

The owner uses the same models through MongoDB's Embedding and Reranking API, with a model
API key (`VOYAGE_APIKEY`) and the host in `VOYAGE_ENDPOINT` (`ai.mongodb.com`). Its
[documentation](https://www.mongodb.com/docs/voyageai/api-reference/overview/), read on
2026-12-01, lists `voyage-code-4` and `rerank-3`, and limits a free trial without a payment
method to 3 requests and 10,000 tokens a minute, far too slow for indexing a real
repository. Data terms are those of the MongoDB service; check them, including training
opt-out, before indexing private code.

Measured on 2026-12-01 with the owner's model API key and made-up sample code:

| Check | Result |
| --- | --- |
| Client address | `voyageai.AsyncClient(base_url="https://ai.mongodb.com/v1")` works |
| `voyage-code-4` | 1,024 dimensions for documents and queries; two short texts in 0.45 s |
| `rerank-3` | Ranked the matching snippet first; 0.40 s |
| Rate limits | 8 requests in 3.1 s, then one batch of 24 texts and 24,792 tokens in 1.2 s, all accepted, so the free trial limits above did not apply to this key |

The actual limits of the account were not read.

Indexing a made-up repository of 500 files and 44,564 lines in the container took 148
seconds, of which 144 were embedding: 6,174 pieces, 490,106 tokens, no retries. The
target is 300 seconds (SC-002). Batches are sent one at a time.

## Python and FastAPI integration

The `voyageai` async client sits behind an `Embedder` interface. Indexing sends batches
with limited retries. Tests use a deterministic fake based on token hashing.

## Tradeoffs and limitations

- A second vendor and key.
- Changing model or dimension means re-indexing; the model name is stored on each version
  and a mismatch is reported.
- Rate limits for new accounts may be lower than listed.

## Future migration

A local implementation of `Embedder` (Qwen3-Embedding or Voyage's open-weight
`voyage-4-nano`) removes the external call. Re-index and compare on the evaluation set.

## Consequences

A second key is needed. Every version records its embedding model, and changing the
model means re-indexing.

## Reconsideration criteria

- Conceptual retrieval is below 80% on the evaluation set.
- Code must not leave the machine.
- Indexing misses the 5 minute target because of rate limits.

## Measured results (2026-12-02)

On the 35 made-up questions the expected file was among the 40 candidates for all 26
answerable ones and in the final evidence for all 26 (`voyage-code-4`). Indexing 500 files took
148 s and 2,000 files 282 s, mostly waiting for the service. The set is small and easy.
