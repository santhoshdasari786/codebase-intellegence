# LLD B: API

Endpoints, schemas, events and error codes are in the [API reference](../../reference/api.md).

## Request path

```mermaid
flowchart TB
  REQ[Request] --> HOST[Host check] --> ORIGIN[Origin check for changes] --> TRACE[Assign trace id]
  TRACE --> VALID[Pydantic validation] --> ROUTE[Thin route] --> SVC[Service]
  SVC --> RESP[Response schema]
  HOST & ORIGIN & VALID & SVC -.error.-> HANDLER[Central error handler] --> BODY[ErrorBody]
```

## Routers

| Router | Calls | Stage |
| --- | --- | --- |
| `system` (health, ready, system) | Settings, storage check | 1 |
| `repositories` | Repository service | 1, 3 |
| `conversations` (conversations, messages, the question stream, the trace) | Conversation and question services | 2, 3 |
| `explorer` (files, symbols, skipped) | Read queries | 3 (skipped list in 1) |
| `endpoints`, `packages` (dependencies and imports) | Read queries | 4 |

Routes hold no logic. Lists use opaque cursors. Unknown errors return `internal_error`
with the trace id only. The built web app is served from the same origin.
