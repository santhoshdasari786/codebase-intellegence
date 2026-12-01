# Frontend

React 19, TypeScript, Tailwind CSS 4 and Vite, built to static files that FastAPI serves.

## Screens

| Route | Screen | States to design |
| --- | --- | --- |
| `/` | Repository list (the dashboard) and add form (link or ZIP), privacy and secret-removal notice | Empty, loading, adding, error, duplicate |
| `/repositories/:id` | Overview: indexing progress, then summary and skipped files | Queued, indexing, ready, failed |
| `/repositories/:id/chat/:conversationId?` | Conversations, answer stream, source panel | No conversations, suggested questions, older messages loading, rename, streaming, unverified, partly supported, not enough evidence with tips, limited search notice, stopped, failed, "How this was found" panel |
| `/repositories/:id/files/*` | File tree, code view, symbols, name search | Loading, empty search, skipped file |
| `/repositories/:id/endpoints` | Endpoint table and filters | None found, with supported frameworks |
| `/repositories/:id/dependencies` | Packages and per-file imports | None found, unresolved |

Every screen has loading, empty, error and success states. Desktop and tablet widths are
fully usable. At 375 px text is readable without sideways page scrolling; code blocks may
scroll and some controls may need a wider screen.

The privacy notice and the secret-removal limit sit beside the add form, with no tick box.
Delete asks for confirmation, names the repository and says data already sent outside cannot
be recalled. Progress shows the stage and counts. Long conversations say when older turns are
not used.

## Main journey

Add a repository, watch the stages, ask a question (typed, or chosen from up to four rule-based suggestions), read
the answer, select a citation, see the highlighted lines beside the chat. On screens narrower than 1280 pixels the source panel becomes a full-height sheet. Citations from an earlier version
show the saved excerpt with a notice.

## Structure

```text
frontend/src/
  app/        routes, layout, providers
  api/        generated types, client, SSE reader
  features/   repositories/ chat/ explorer/ endpoints/ dependencies/
  components/ shared UI
frontend/tests/
```

## Libraries

| Need | Choice | Reason |
| --- | --- | --- |
| Routing | `react-router` | Deep links to files and conversations |
| Server data | `@tanstack/react-query` | Loading, error, polling and caching |
| Streaming | Small `fetch` reader | `EventSource` cannot send a POST body |
| Markdown | `react-markdown`, raw HTML off | Safe rendering |
| Highlighting | `shiki` | Accurate for the three languages |
| Long files and lists | `@tanstack/react-virtual` | Keeps large files responsive |
| API types | `openapi-typescript` | Generated from the backend schema |

No global state library: server data lives in the query cache, the rest in components.

**TypeScript is pinned to 5.9.** The latest release (7.0) is outside the supported range
of `openapi-typescript` and `typescript-eslint` as published on 2026-11-30.

## Behaviour

- Screens for a repository share one frame with tabs. Until a version is published only the
  overview has content.
- Live answers are held by the chat screen. Leaving it closes the stream, which stops the
  answer.
- Citations are placed on the innermost formatted block that holds the end of the text they
  support. Server positions count characters and are converted for the browser.
- Colouring is loaded only when code is first shown, and uses no WebAssembly because the
  content security policy blocks it.

## Accessibility

The source panel takes focus when opened, closes with Escape and returns focus, and
announces highlighted lines without relying on colour.

Keyboard use for every journey, visible focus, labelled controls, a polite live region
that announces answer status rather than every token, status shown with text and not only
colour, and contrast to WCAG 2.1 AA. Layouts are checked in a real browser.
