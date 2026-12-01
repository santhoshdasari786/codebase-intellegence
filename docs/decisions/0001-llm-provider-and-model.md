# 0001: LLM provider and model

**Status**: Accepted by the owner on 2026-12-01. **Date**: 2026-11-30

The access method below is now the `api` choice. The default is the subscription
([0009](0009-claude-subscription-access.md)).

## Context

The assistant answers questions about a codebase from retrieved evidence. Answers must
stream, cite file and line ranges, decline when evidence is missing, and resist
instructions hidden in repository files. The owner allows code to be sent to an external
service once secrets are removed.

## Decision drivers

1. Citations that can be mapped to exact lines and checked by code.
2. Quality on code questions.
3. Confidentiality terms.
4. Latency (first text within 5 s, finished within 20 s).
5. Cost for development, evaluation and review.
6. A simple, typed Python integration.
7. A reviewer can run it with little setup.

## Options considered

Prices are US dollars per million input and output tokens, from Anthropic's model table
cached 2026-11-03. The per-question figure is an estimate for about 22k input and 1.5k
output tokens, not a measurement.

| Option | Quality for this task | Cost | Privacy | Notes |
| --- | --- | --- | --- | --- |
| Claude Opus 5.5 (`claude-opus-5-5`) | Highest of the practical options | $4 / $20, about $0.12 per question | Hosted | 1M context, native citations; thinking cannot be turned off |
| Claude Sonnet 5.5 (`claude-sonnet-5-5`) | Strong, faster | $2 / $10, about $0.06 | Hosted | Same integration |
| Claude Haiku 5.5 (`claude-haiku-5-5`) | Lower, needs evaluation | $0.10 / $0.50, under $0.01 | Hosted | Same integration |
| Other hosted providers (OpenAI, Google) | Comparable class; not evaluated here | Varies | Hosted | Citations would need a prompt convention that we parse ourselves |
| Open-weight model run locally (for example with Ollama) | Depends on size; a laptop limits it | No token fee | Code stays local | Containers on macOS cannot use the GPU; large download for reviewers |
| Claude through AWS Bedrock or Google Cloud | Same models | Cloud pricing | Cloud provider is the processor | Needs cloud accounts and setup |

Other providers were not benchmarked or priced for this record. The deciding factor is the
citation feature, which is verified below.

## Chosen approach

Anthropic Claude API through the official `anthropic` Python SDK, default model
`claude-opus-5-5`, set by `LLM_MODEL`. Effort starts at `low` (`LLM_EFFORT`) and is raised
only if the evaluation misses its quality target.

- **Citations**: each retrieved piece is sent as a custom-content document with citations
  enabled, one content block per source line group. The API returns block ranges, which map
  back to lines with no parsing of model prose.
- **Streaming**: text and `citations_delta` events are streamed. Citations are held back
  until checked.
- **Query rewriting**: follow-ups use a separate call with a Pydantic structured output.
  Citations and structured outputs cannot be combined in one request.
- **Refusals**: `stop_reason` is checked before content is read. The server-side
  `fallbacks: "default"` option (beta) is enabled so a declined request is retried on
  another model. It can be turned off.
- No tools are given to the model, so text in a repository cannot make it act.

## Privacy and confidentiality

Anthropic states that commercial API inputs and outputs are not used for training by
default, and that conversation content is not retained by default for models outside its
"Covered Models" list. Flagged content may be kept longer. Citations are eligible for zero
data retention. Check the current terms before indexing confidential code:
[API and data retention](https://platform.claude.com/docs/en/manage-claude/api-and-data-retention).

## Python and FastAPI integration

An `AnswerModel` interface wraps the async streaming client. A FastAPI route relays
events as server-sent events. SDK retries (two by default) cover rate limits and server
errors before streaming starts. Tests use a scripted fake.

## Tradeoffs

- Best quality costs the most per question.
- Thinking is always on for Opus 5.5, which may delay the first text.
- Citation behaviour ties the answer path to one provider more than plain text would.
- A hosted model needs an API key and a network connection.

## Limitations

- The token overhead of many small content blocks is not yet measured. The first build task
  measures it and the first-text latency; larger line groups are the fallback.
- The citation check proves location, not that the lines support the statement.
- The model does not accept sampling settings such as temperature.

## Future migration

Another provider needs a new `AnswerModel` implementation that returns the same events.
Without native citations it would prompt for evidence identifiers and map them to lines;
the checker stays the same. Bedrock or Vertex need only a different client class.

## Consequences

An Anthropic key and network access are needed to ask questions. Answers depend on its
citation feature. Other providers were not priced or benchmarked, so this is not a
proven cost or quality ranking.

## Reconsideration criteria

- First text within 5 s (90th percentile) or cost per question is missed: try Sonnet 5.5.
- Sonnet 5.5 or Haiku 5.5 match the evaluation scores: switch to the cheaper one.
- Code must stay on the machine: adopt a local model and re-run the evaluation.

## Evaluation status (2026-12-02)

Opus 5.5 meets the answer targets on the made-up question set except first text (5.8 s
against 5 s). The Sonnet 5.5 and Haiku 5.5 comparison was started and stopped when the
Claude subscription's usage limit was reached, so the choice above is unchanged and
unconfirmed. Haiku 5.5 has no server-side fallback, so the answer adapter does not send it
the option.

