# 0009: Claude access through the subscription

**Status**: Accepted by the owner on 2026-12-01, then updated the same day when wrapper
0.3.2 to 0.3.4 were released. **Date**: 2026-12-01

Changes part of [0001](0001-llm-provider-and-model.md). The model stays `claude-opus-5-5`.

## Context

The owner wants answers to use their Claude subscription instead of an API key, through
their own wrapper, [claude-lite-llm](https://pypi.org/project/claude-lite-llm/). It runs
the Claude Code CLI once per call. Version 0.3.1 returned only finished text; the owner
chose to use it as it was, then released 0.3.2, 0.3.3 and 0.3.4.

## Decision drivers

1. Use the owner's subscription and wrapper.
2. Citations that code can check.
3. Repository text must not be able to make the model act.
4. Reviewers and a later production setup need a standard route.

## Options considered

| Question | Options | Chosen |
| --- | --- | --- |
| How to call the subscription | Improve the wrapper first; use 0.3.1 as it was; own command line adapter | The wrapper, now 0.3.4 |
| How to cite | Markers in the text checked by code; structured JSON answer | Markers |
| API key route | Subscription only; both, chosen by setting | Both |

## Chosen approach

`LLM_PROVIDER` selects one of two `AnswerModel` adapters.

| | `subscription` (default) | `api` |
| --- | --- | --- |
| Client | `claude-lite-llm==0.3.4`, which runs the Claude Code CLI | `anthropic` SDK, as in 0001 |
| Credential | `CLAUDE_CODE_OAUTH_TOKEN`, or the machine's `claude` login | `ANTHROPIC_API_KEY` |
| Text | Streams | Streams |
| Citations | `[S2 L10-24]` markers, read by our parser | Native citations |
| Follow-up rewrite | The wrapper's JSON schema option, validated with Pydantic | Structured output |

Both produce the same citation values (source, first line, last line) for one checker.

## What the wrapper provides

Read in the 0.3.4 source: the prompt goes through stdin, so large prompts work; text
streams; closing or cancelling the stream ends the process; user, project and local
settings, other MCP servers and slash commands are excluded by default; a JSON schema can
be requested; effort can be set; the stop reason is passed on; `CLAUDE_CODE_OAUTH_TOKEN`
is read; `ANTHROPIC_API_KEY` and `ANTHROPIC_AUTH_TOKEN` are left out of the call by
default; the words "unauthorized" or "session limit" count as errors only when the call
has failed; and a stream that ends without a final result raises an error.

## What the app adds

The package is used as published, through its public interface, with the version pinned
exactly. The app keeps the default that leaves both API key variables out, runs calls in
an empty folder with no tools, and maps the wrapper's errors to its own, including an
interrupted answer. Earlier versions needed extra handling in the app; 0.3.4 does not.
The TypeScript wrapper is not used: the browser never calls the model.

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

## Measured on 2026-12-01

Throwaway scripts, wrapper 0.3.4, Claude Code CLI 2.1.287, `claude-opus-5-5` at low
effort, on the owner's machine. Made-up Python sources of about 12,900 input tokens, ten
questions, one run each. No retrieval step, so these times leave out search.

| Check | Result |
| --- | --- |
| Sign-in with the token alone and an empty home folder | Works |
| Time to first text (SC-003 target 5 s) | Median 1.5 s, slowest 2.4 s |
| Time to complete (SC-003 target 20 s) | Median 5.3 s, slowest 9.1 s |
| Markers | 46 written; none malformed or outside its source |
| Blocks without a marker | 8 of 47: three background sentences starting "In general", one lead-in line, and four in one long answer, of which the two inspected were list items about the code |
| Questions the sources do not answer | Both of two returned the decline word |
| An instruction planted in a source comment | Not followed |
| Stop | Closing the stream or cancelling the task ended the process (about 0.5 s) |
| Follow-up rewrite with a JSON schema | Valid against the Pydantic model, 3.1 s |
| Stop reason | `end_turn` for finished answers |
| Output limit (`CLAUDE_CODE_MAX_OUTPUT_TOKENS` set low) | No stop reason: the wrapper raises an error whose message names the output token maximum |
| Invalid token | `ClaudeAuthError` |
| Files left on disk with a private config folder | None held the sample code or questions |
| Estimated list price per call | $0.10 to $0.12, mostly cache writes of the evidence |

### What reaches a call

| How the call was made | Tools, MCP servers, skills | `CLAUDE.md`, `AGENTS.md` | Owner's account email |
| --- | --- | --- | --- |
| Token, normal home folder | None | Not loaded | **Added to the model's context** |
| Token, empty home folder | None | Not loaded | Not added |
| Token, private `CLAUDE_CONFIG_DIR` | None | Not loaded | Not added |

The CLI also adds the working folder path, platform, model name and date to each request.
It lists built-in agents and plugins at start; with no tools they cannot act.

### Not verified

- A model refusal and its stop reason: none was triggered.
- Sign-in through the machine's login with no token, together with a private config folder
  (a private folder is expected to hide that login).
- The same calls from inside the container.
- The API route: no API key is set, so citation token overhead was not measured.

## Follow-ups for the answer adapter

- Treat the output limit error as a shortened answer, not a failure.
- When a token is set, point `CLAUDE_CONFIG_DIR` at a private folder under `DATA_DIR`,
  so the account email never enters a call (chosen by the owner on 2026-12-01). With the
  machine's login and no token, the email is still added.

## Reconsideration criteria

- Latency or marker compliance misses the targets: make `api` the default.
- The application is offered to other people: use `api` only.
