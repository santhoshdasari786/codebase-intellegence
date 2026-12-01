# LLD H: conversations and answer trace

## Question handling

```mermaid
flowchart TB
  ASK[Question] --> BUSY{Answer already running?}
  BUSY -->|yes| R409[409]
  BUSY -->|no| SAVE[Save question as pending; first one sets the title]
  SAVE --> RUN[Retrieve and answer, collecting the trace]
  RUN -->|result| TX[One transaction: answer, citations, trace; question done]
  RUN -->|stop| STOP[Question stopped, nothing else saved]
  RUN -->|error| ERR[Question failed, nothing else saved]
  TX --> SEND[Send result]
```

## Answer trace and cost

A `TraceCollector` is passed through the pipeline. Each step adds its facts: search plan,
candidates, citation check, timings and the usage each provider reports.

Estimated cost is the sum over calls of tokens multiplied by the configured price. If any
used model has no price, the total is empty and usage is still shown. Usage for stopped or
failed answers is logged but not saved, because no answer is saved.

## History

| Action | Rule |
| --- | --- |
| Title | First question, shortened; user may rename (1 to 200 characters) |
| Open | Newest 30 messages; older pages on request |
| Follow-up | Last 6 turns within the token budget |
| After re-index | Citations show their saved excerpt, marked as an earlier version |
| Delete | Removes messages, citations and traces |

Retrying a stopped or failed question reuses it through `retry_of`.

**Stages:** 2 adds conversations, saving, trace and cost. 3 adds the list, rename, delete
and earlier-version marking.
