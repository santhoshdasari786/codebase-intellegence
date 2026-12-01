# 0009: Claude access through the subscription

**Status**: Accepted by the owner on 2026-12-01, then updated the same day when wrapper
0.3.2 and 0.3.3 were released. **Date**: 2026-12-01

Changes part of [0001](0001-llm-provider-and-model.md). The model stays `claude-opus-5-5`.

## Context

The owner wants answers to use their Claude subscription instead of an API key, through
their own wrapper, [claude-lite-llm](https://pypi.org/project/claude-lite-llm/). It runs
the Claude Code CLI once per call. Version 0.3.1 returned only finished text; the owner
chose to use it as it was, then released 0.3.2 and 0.3.3.

## Decision drivers

1. Use the owner's subscription and wrapper.
2. Citations that code can check.
3. Repository text must not be able to make the model act.
4. Reviewers and a later production setup need a standard route.

## Options considered

| Question | Options | Chosen |
| --- | --- | --- |
| How to call the subscription | Improve the wrapper first; use 0.3.1 as it was; own command line adapter | The wrapper, now 0.3.3 |
| How to cite | Markers in the text checked by code; structured JSON answer | Markers |
| API key route | Subscription only; both, chosen by setting | Both |

## Chosen approach

`LLM_PROVIDER` selects one of two `AnswerModel` adapters.

| | `subscription` (default) | `api` |
| --- | --- | --- |
| Client | `claude-lite-llm==0.3.3`, which runs the Claude Code CLI | `anthropic` SDK, as in 0001 |
| Credential | `CLAUDE_CODE_OAUTH_TOKEN`, or the machine's `claude` login | `ANTHROPIC_API_KEY` |
| Text | Streams | Streams |
| Citations | `[S2 L10-24]` markers, read by our parser | Native citations |
| Follow-up rewrite | The wrapper's JSON schema option, validated with Pydantic | Structured output |

Both produce the same citation values (source, first line, last line) for one checker.

## What the wrapper provides

Read in the 0.3.3 source: the prompt goes through stdin, so large prompts work; text
streams; closing or cancelling the stream ends the process; user, project and local
settings, other MCP servers and slash commands are excluded by default; a JSON schema can
be requested; effort can be set; the stop reason is passed on; `CLAUDE_CODE_OAUTH_TOKEN`
is read; `ANTHROPIC_API_KEY` is left out of the call by default; and the words
"unauthorized" or "session limit" count as errors only when the call has failed.

## What the app adds

The package is used as published, through its public interface, with the version pinned
exactly. Version 0.3.2 needed a subclass that overrode private methods; 0.3.3 removes
that need.

| Behaviour in 0.3.3 | Handling in the app |
| --- | --- |
| `ANTHROPIC_AUTH_TOKEN` is still passed to the call | In subscription mode, remove it from the app's environment after the client is created, which is when the wrapper loads `.env` |
| A stream can end with no final result and no error | Treat the answer as interrupted |

Calls run in an empty folder with no tools. The TypeScript wrapper is not used: the
browser never calls the model.

## Privacy and terms

- Data handling differs between a subscription and the API. With a consumer plan it depends
  on the account's privacy settings, including whether chats may be used for training.
  Check them before indexing private code. The no-training statement in 0001 applies to the
  API only.
- The system prompt, which holds no repository content, is visible to other processes on
  the machine while a call runs.
- Anthropic's [Agent SDK documentation](https://code.claude.com/docs/en/agent-sdk/overview)
  says third parties may not offer claude.ai login or rate limits in their products without
  approval. This setting is for the owner's own local use. Anyone else, and any hosted
  deployment, should use `api`.

## Tradeoffs and consequences

- A CLI start-up delay on every call.
- Markers depend on the model following the format; missed markers lower the share of
  supported answers.
- Session and weekly limits of the plan apply, and evaluation runs consume them.
- Containers need the Claude Code CLI installed at a pinned version and a token.
- Two adapters to build and test.

## Not yet verified

The wrapper was read, not run. The first build tasks check: that sign-in works with the
isolation options and that no personal instruction file or setting reaches a call; marker
compliance; time to first text and to completion; that Stop ends the process; and which
stop reasons appear for refusals and output limits.

## Reconsideration criteria

- The wrapper also leaves out `ANTHROPIC_AUTH_TOKEN`, or reports a stream with no final
  result as an error: remove that handling.
- Latency or marker compliance misses the targets: make `api` the default.
- The application is offered to other people: use `api` only.
