# Security

## Threats and controls

| Threat | Control |
| --- | --- |
| Malicious archive | [Safe extraction](../architecture/ingestion.md#safe-extraction) |
| Server made to fetch other addresses | Only fixed GitHub hosts; redirects checked |
| Running repository code | Never executed, built or installed |
| Secrets leaving the machine | Secret files excluded, values redacted before storage |
| Prompt injection | [Answer controls](../architecture/retrieval-and-answers.md#prompt-injection) |
| Script or data leak in the browser | No raw HTML, no images or auto-loaded links, content security policy |
| Another website calling the local API | Host and origin checks, no cross-origin access |
| Network exposure | Port published on `127.0.0.1` only; add authentication before exposing |
| Secrets in logs or errors | Redacting log processor; no internal detail in responses |
| Vulnerable dependencies | Lock files, `pip-audit`, `npm audit` |
| Resource exhaustion | Size, count, ratio, length and time limits |
| Reaching another repository's data | Every request checked against its repository, including direct identifiers |

## External data flow

| Service | Receives |
| --- | --- |
| GitHub | Repository name and ref |
| Voyage | Redacted code pieces and questions |
| Anthropic, by subscription or API | Redacted evidence, conversation text and questions |

Data handling differs between the subscription and the API
([0009](../decisions/0009-claude-subscription-access.md)). Voyage is reached through MongoDB.

## Known gaps

- With the subscription, the system prompt (no repository content) is visible to other
  processes on the machine during a call.
- No authentication (single local user).
- With the subscription and no token (the machine's `claude` login), the CLI adds the
  account email to what the model sees. Setting a token avoids this: the CLI then uses a
  private settings folder ([0009](../decisions/0009-claude-subscription-access.md)).
- The CLI adds the working folder path, which can include the machine's user name.
- The database is not encrypted by the application; use disk encryption. The owner
  accepted this exception on 2026-12-01.
- Pattern based redaction misses unusual secrets, and also replaces some harmless
  sample values.
- Prompt injection cannot be fully prevented.
- Data already sent to outside services cannot be recalled by deleting a repository.
