# LLD A: web app

Screens, states and libraries are in [frontend](../frontend.md).

## Structure

```mermaid
flowchart TB
  ROUTES[Routes and layout] --> REPOS[repositories: add, progress, summary]
  ROUTES --> CHAT[chat: conversations, answer, sources, trace]
  ROUTES --> EXP[explorer: tree, code, symbols]
  ROUTES --> EPS[endpoints]
  ROUTES --> DEPS[dependencies]
  REPOS & CHAT & EXP & EPS & DEPS --> QUERY[api: typed client and query cache]
  CHAT --> SSE[api: event stream reader]
  CHAT --> CODE[components: code view]
  EXP --> CODE
```

## Answer states

```mermaid
stateDiagram-v2
  [*] --> Sending
  Sending --> Streaming: first delta
  Sending --> Checked: result with no delta
  Streaming --> Checked: result
  Streaming --> Stopped: user stops or connection drops
  Sending --> Failed: error
  Streaming --> Failed: error
  Stopped --> Sending: retry
  Failed --> Sending: retry
```

While `Streaming`, text is marked unverified and nothing is selectable. `Checked` replaces
it with the saved message: answered, partly supported or not enough evidence.

## Stages

| Stage | Adds |
| --- | --- |
| 1 | Layout, add form, progress, summary, delete |
| 2 | Chat, stream, source panel, tips, "How this was found" |
| 3 | File explorer, conversation list and rename, re-index |
| 4 | Endpoint and dependency screens |
