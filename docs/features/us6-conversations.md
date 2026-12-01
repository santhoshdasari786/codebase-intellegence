# US6: keep and manage conversations

**State on 2026-12-01: built.** Backend (phase 6) and screens (phase 7).

## Built (phase 6)

| Part | Behaviour |
| --- | --- |
| Saving | Question saved before answering; answer, citations and trace saved in one step |
| Titles | The first question, shortened to 80 characters; rename to 1 to 200 |
| Lists | Conversations most recently used first; messages newest first, 30 a page, at most 100 |
| Retry | A stopped or failed question is asked again as saved, with its answer placed after it |
| One at a time | A second question while an answer is being written gets `409` |
| Re-index | Citations from an earlier version are marked stale and keep their saved excerpt |
| Delete | Removes messages, citations and traces, and ends a running answer |
| Restart | Questions still waiting become stopped |

## Tests

`backend/tests/conversations/test_service.py`, `api/test_conversations.py`,
`answering/test_service.py` and `jobs/test_startup_recovery.py`. In a container, a
stopped question stayed stopped and could be retried, and messages were still there after
a restart.

## Screens (phase 7)

The list beside the chat, new conversation, rename in place, delete with confirmation and
"Load older messages". Tests: `frontend/tests/features/chat/Conversations.test.tsx`.
