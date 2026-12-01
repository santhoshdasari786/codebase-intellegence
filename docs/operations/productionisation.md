# Productionisation, scaling and cloud

Facts and open questions only. The answers belong to the owner (brief item c).

## What the application is today

- One Python process serves the API and the built web app; one background worker inside it
  runs one indexing job at a time.
- All data is in one SQLite file in WAL mode (with the sqlite-vec and FTS5 extensions), plus
  temporary files for uploads and downloads, in one volume.
- There is no sign-in. The port is published on `127.0.0.1` and requests for other host
  names or from other websites are refused.
- Code, after secret removal, goes to Voyage (through MongoDB's endpoint) and, with the
  evidence and question, to Claude. Nothing runs repository code.
- Answers use either a Claude subscription token (for one person's own use) or an Anthropic
  API key.

## Measured

| Fact | Value | Where |
| --- | --- | --- |
| Indexing 500 files | 148 s | phase 5 |
| Indexing 2,000 files (69,690 lines) | 282 s | [evaluation](../quality/evaluation.md#capacity-2026-12-02) |
| Reads on a 2,000-file repository | 2 to 13 ms usual, 173 ms at most | same |
| Deleting a 2,000-file repository | about 6 s | phase 5 |
| First text of an answer, 90th percentile | 5.8 s | evaluation |
| Cost of a question at list prices | about $0.015 | evaluation |
| Image size | 1.05 GB | clean build |

## What would break first, from the design

- The single worker: one large indexing run delays every other queued repository.
- One SQLite file and one process: the job worker and the running-answer list live inside
  the process, so a second server process would not know about the first one's work.
  Scaling out has not been tried.
- Voyage and Claude rate limits and the subscription's usage limit, which stopped a model
  comparison after 9 answers.
- Disk use: the database holds the redacted code, its pieces and its search data.

## Open questions for the owner

1. How many people and repositories is it for, and how large?
2. Where would it run (a laptop, a server, a cloud account), and who may reach it?
3. How should people sign in, and should repositories be shared between them?
4. Which storage fits that (a server database and a vector store, or the same file)?
5. Should indexing move to a separate worker or queue, and when?
6. Which Claude access fits: the subscription is for personal use; teams need an API key.
7. Is it acceptable that code leaves the machine (the privacy notice and the answer service
   terms apply), or must a local model replace the outside services?
8. What backup, monitoring and cost limits are wanted? Only logs exist today, no metrics.
