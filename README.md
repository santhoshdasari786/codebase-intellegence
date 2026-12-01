# NewPage Solutions Interview Assignment

A full-stack conversational AI assistant, built for the brief in
[assignment.md](assignment.md).

## Contents

[Summary](#summary) · [Demo video](codebase-intelligence-demo.mp4) · [How it works](#how-it-works) · [Setup](#setup) ·
[Using the app](#using-the-app) · [Folder structure](#folder-structure) ·
[Settings](#settings) · [Troubleshooting](#troubleshooting) · [Status](#status) ·
[Ways of working](#ways-of-working) · [Limits](#limits-and-deferred-work) ·
[Submission write-up](#submission-write-up) · [Screenshots](#screenshots) · [Notes](#notes)

## Summary

A Codebase Intelligence Assistant (option 2 of the brief). You add a public GitHub
repository or a ZIP file, ask questions about the code, and get answers that cite
files and lines. When the code does not support an answer, it says so. Python,
TypeScript and JavaScript are parsed in depth. It runs locally for one user.

You add a repository and watch it being indexed: it is unpacked safely, unwanted files
are left out, secrets are removed, and symbols, endpoints, dependencies and imports are
extracted. You then ask questions in a chat. The answer appears as it is written, marked
unverified, and its citations are checked against the files before they can be opened
beside the chat. You can see how each answer was found, browse files, endpoints and
dependencies, keep and rename conversations, re-index and delete. Quality checks are
mostly done (two tasks open) and the final write-up is in progress.

## How it works

The idea is called retrieval-augmented generation (RAG). A language model does not know
your code, and pasting a whole repository into it does not scale. So the app first
builds a searchable index of the code. For each question it finds the few pieces of code
that matter and gives only those to the model. The model must cite them, and the app
checks the citations before you trust them.

```mermaid
flowchart LR
  A[Add repository<br/>GitHub link or ZIP] --> B[Index<br/>filter, remove secrets,<br/>parse, split, embed]
  B --> C[(SQLite<br/>files, symbols,<br/>keyword and vector index)]
  Q[Your question] --> D[Search<br/>keyword + meaning,<br/>then rerank]
  C --> D
  D --> E{Enough<br/>evidence?}
  E -- no --> F[Say so and<br/>list closest files]
  E -- yes --> G[Claude writes the answer<br/>with source markers]
  G --> H[Check every citation<br/>against the files]
  H --> I[Answer with citations<br/>and a trace]
```

The terms used in this file and in the app:

| Term | Meaning |
| --- | --- |
| Index | The stored, searchable copy of a repository: files, symbols, endpoints, dependencies and code pieces. |
| Piece (chunk) | A part of a file, cut at function or class boundaries where possible, so each piece makes sense alone. |
| Embedding | A list of numbers that represents the meaning of a piece. Similar code gets similar numbers. Voyage (`voyage-code-4`) makes them. |
| Hybrid search | Keyword search (exact names) and vector search (meaning) run together, then merged. Each catches what the other misses. |
| Rerank | A second model (`rerank-3`) reorders the merged results by how well they answer the question. Its score also decides whether there is enough evidence. |
| Citation | A marker such as `[S2 L10-24]`: source 2, lines 10 to 24. The app removes the marker from the text and shows a chip you can open. |
| Citation check | Code, not the model, confirms each cited file and line range exists in the evidence. Claims with no citation are flagged "Not supported by a source". |
| Not enough evidence | If the best search score is below the cut-off (0.45), the app does not ask the model to guess. It declines and lists the closest files. |
| Trace | "How this was found": what was searched for, which files were considered, timings, tokens and an estimated cost. |

The answer models are Claude (Opus 5.5 by default, through your Claude subscription or
an API key). Search uses Voyage. Everything else runs in one FastAPI process with SQLite,
so there is nothing else to install or host. The reasons for each choice are in the
[decision records](docs/decisions/index.md); the design is in
[architecture](docs/architecture/overview.md) and
[retrieval and answers](docs/architecture/retrieval-and-answers.md).

## Setup

### What you need

| Need | Why | Check |
| --- | --- | --- |
| Docker with Compose | The easiest way to run everything (`docker-compose` also works) | `docker compose version` |
| A Voyage API key | Builds the search index and reranks results. Create a model API key in MongoDB Atlas | |
| Claude access | Writes the answers. Either a Claude subscription token or an Anthropic API key | `claude --version` |
| [uv](https://docs.astral.sh/uv/) and Node 24 | Only if you run without containers | `uv --version`, `node --version` |

Indexing sends redacted code to Voyage and questions send evidence to Claude, so check
both services' data settings before adding code you care about.

### Run it with containers (recommended)

1. Copy the settings file:

   ```bash
   cp .env.example .env
   ```

2. Open `.env` and set `VOYAGE_APIKEY`. Then choose how Claude is reached:
   - **Subscription (default):** run `claude setup-token` and paste the token after
     `CLAUDE_CODE_OAUTH_TOKEN=`. For my own local use only.
   - **API key:** set `LLM_PROVIDER=api` and `ANTHROPIC_API_KEY=your key`.
3. Build and start:

   ```bash
   docker compose up --build
   ```

4. Open <http://localhost:8000>. If port 8000 is taken, start with
   `APP_PORT=8100 docker compose up --build` and open that port instead.
5. Check that it is healthy: <http://localhost:8000/api/v1/health> should show
   `{"status":"ok"}`. Data is kept in a Docker volume, so it survives restarts.

A build from a clean copy with no cache took about 3 minutes on my machine; I have not
tried a second machine.

### Run it without containers

Use two terminals, with the same `.env` in place.

```bash
# Terminal 1: backend (http://localhost:8000)
cd backend && uv sync && uv run fastapi dev src/app/main.py

# Terminal 2: web app with live reload (http://localhost:5173)
cd frontend && npm install && npm run dev
```

For live reload inside containers, use `docker compose -f compose.dev.yaml up --build`
and open <http://localhost:5173>.

### Run the checks

```bash
cd backend  && uv run ruff check . && uv run ruff format --check . && uv run pyright && uv run pytest
cd frontend && npm run lint && npm run typecheck && npm test -- --run && npm run build
uvx --with mkdocs-material mkdocs build --strict       # from the repository root
```

Unit tests make no network calls. The answer-quality runs
(`uv run python -m evals.run retrieval`) use the real services and cost a little; see
[evaluation](docs/quality/evaluation.md). Every command, including single tests and the
dependency scans, is in [AGENTS.md](AGENTS.md). Backup, restore and container details
are in [running locally](docs/operations/running.md).

### Read the docs site

```bash
uvx --with mkdocs-material mkdocs serve                # http://127.0.0.1:8000
```

If the app is using port 8000, add `-a 127.0.0.1:8001`.

## Using the app

1. **Add a repository.** On the home page, paste a public GitHub link (for example
   `https://github.com/owner/repository`, with an optional branch or tag) or switch to
   the ZIP tab and upload an archive. Use a ZIP for private code.
2. **Wait for indexing.** The card shows the stage it is in. A small repository takes
   seconds; 500 files took about 2.5 minutes, mostly waiting for Voyage. If it fails, the
   message says why and offers a retry.
3. **Look around.** The **Overview** tab shows what was found and what was skipped.
   **Files** shows the tree, highlighted source and symbols. **Endpoints** and
   **Dependencies** list what the code declares, with a link to the line.
4. **Ask in Chat.** Pick a suggested question or type your own. Enter sends,
   Shift+Enter adds a line. You can narrow the search by language, folder or file kind
   under "Search filters". Follow-up questions use the earlier ones.
5. **Check the answer.** It streams in marked "Unverified", then the citations are
   checked and it becomes "Checked against sources", "Partly supported" or "Not enough evidence".
   Click a citation chip to open the cited lines beside the chat. Yellow "Not supported
   by a source" tags mark claims without a citation.
6. **See how it was found.** "How this was found" under an answer shows what was
   searched for, the files considered and their scores, timings, tokens and an estimated
   cost. With a Claude subscription the cost is an estimate, not a charge.
7. **Keep or clean up.** Conversations are saved and can be renamed or deleted.
   Re-index after the code changes, and delete a repository when you are done. Delete
   overwrites the stored code.

Try these on a repository that uses FastAPI: "What does the GET /health/live endpoint
do?", "How does the class IngestionService work?", or something the code does not
contain, such as "How does this project handle Stripe payments?", to see it decline.
A shot-by-shot walk-through for the demo video is in the
[demo script](docs/quality/demo-script.md).

## Folder structure

```text
.
├── README.md, AGENTS.md, CLAUDE.md   This file, and the one rulebook every coding agent follows
├── assignment.md                     The brief
├── compose.yaml, compose.dev.yaml    Run it: production-style and live-reload
├── Dockerfile                        One image: builds the web app, serves it from FastAPI
├── mkdocs.yml                        Docs site configuration
├── backend/
│   ├── pyproject.toml, uv.lock       Dependencies and tool settings (uv, Ruff, Pyright, pytest)
│   ├── src/app/
│   │   ├── main.py, factory.py       App entry point and wiring
│   │   ├── api/                      Thin routes and request/response models
│   │   ├── repositories/, sources/   Adding, listing, deleting; GitHub and ZIP intake
│   │   ├── ingestion/, jobs/         Safe unpacking, filtering, secret removal; the background worker
│   │   ├── analysis/                 Parsing: symbols, endpoints, dependencies, imports
│   │   ├── retrieval/                Pieces, embeddings, keyword and vector search, rerank
│   │   ├── answering/                Prompts, evidence, citation markers and checks
│   │   ├── conversations/            Saved chats, traces and cost estimates
│   │   ├── explorer/                 Read APIs behind the Files, Endpoints and Dependencies tabs
│   │   ├── providers/                Claude, Voyage and GitHub clients behind interfaces
│   │   ├── storage/                  SQLite, migrations, queries
│   │   └── core/, system/            Settings, logging, errors, shutdown; health routes
│   ├── tests/                        Unit tests, mirroring src/app
│   └── evals/                        Answer-quality runs, question sets and kept reports
├── frontend/
│   ├── src/api/, components/         Typed API client; shared pieces such as code view and markdown
│   ├── src/features/                 One folder per screen: repositories, chat, explorer, endpoints, dependencies
│   ├── src/app/, lib/                Layout, routes, helpers
│   └── tests/                        Vitest and React Testing Library
├── docs/                             All technical docs (MkDocs): architecture, decisions, reference, quality, operations, features
├── specs/001-codebase-intelligence-assistant/   Spec Kit: spec, plan, tasks, checklists
└── .specify/                         Spec Kit templates and the constitution
```

Source and tests live in separate folders. The data (SQLite file) is written to
`DATA_DIR`, which is a volume in containers and `backend/data` otherwise.

## Settings

Everything comes from environment variables, usually through `.env`. The ones you are
likely to touch:

| Setting | Default | What it does |
| --- | --- | --- |
| `VOYAGE_APIKEY` | none, required | Search index and reranking |
| `LLM_PROVIDER` | `subscription` | `subscription` uses `CLAUDE_CODE_OAUTH_TOKEN`; `api` uses `ANTHROPIC_API_KEY` |
| `LLM_MODEL` | `claude-opus-5-5` | The answering model; Sonnet and Haiku 5.5 also work and cost less |
| `EVIDENCE_MIN_SCORE` | `0.45` | Below this best score the app declines to answer; `0` turns it off |
| `DATA_DIR` | `./data` | Where the database lives |
| `APP_PORT`, `WEB_PORT` | `8000`, `5173` | Ports on your machine for the compose files |
| `MAX_INDEXABLE_FILES` | `2000` | Larger repositories are refused with a clear message |
| `LOG_LEVEL` | `INFO` | Logs are JSON, with a trace id you can follow from question to answer |

The full list, with limits and timeouts, is in [.env.example](.env.example) and
[configuration](docs/reference/configuration.md). The HTTP API is in the
[API reference](docs/reference/api.md).

## Troubleshooting

| What you see | What to do |
| --- | --- |
| "Port is already allocated" | Set `APP_PORT` (or `WEB_PORT`) to a free port and start again |
| Indexing fails straight away with a key message | `VOYAGE_APIKEY` is missing or wrong in `.env`. Fix it and restart the container |
| Answers fail or say the service is unavailable | Check the Claude token or `ANTHROPIC_API_KEY`. A subscription can also hit its usage limit; wait for it to reset |
| GitHub says too many requests | GitHub allows 60 anonymous requests an hour and each added repository uses four. Wait, or upload a ZIP |
| A repository added by an older build gives no answers | It must be re-indexed to be searchable |
| A size or file-count refusal | The limits protect your machine. Raise them in `.env` (see Settings) or upload a smaller ZIP |
| The page is blank after a code change | Rebuild with `docker compose up --build`, or use `compose.dev.yaml` for live reload |
| Start again from nothing | `docker compose down -v` removes the containers and the stored data |

Logs: `docker compose logs -f`. More in [running locally](docs/operations/running.md)
and [observability](docs/operations/observability.md).

## Status

| Step | State |
| --- | --- |
| Instructions and ways of working | Done |
| [Constitution](.specify/memory/constitution.md) 2.0.1 | Approved by me on 2026-12-01, then a wording amendment I asked for |
| [Specification](specs/001-codebase-intelligence-assistant/spec.md) | Approved by me on 2026-12-01, including checklist rules; later fixes were my choices |
| [Plan](specs/001-codebase-intelligence-assistant/plan.md) and [decision records](docs/decisions/index.md) | Approved by me on 2026-12-01 |
| [Requirements checklist](specs/001-codebase-intelligence-assistant/checklists/requirements-quality.md) | 75 of 75 ticked after I answered the open questions |
| [Tasks](specs/001-codebase-intelligence-assistant/tasks.md) | Phases 1 to 7 of 9 done (T001-T159); phases 8 and 9 are done apart from my tasks: T163 (judging answers), T180 (my write-up) and T185 (final review) |
| Analyze | Run twice, findings addressed; approved by me on 2026-12-01; I also approved the later answering service change |
| Build and verify | Phases 1 to 7 built and checked, accepted by me on 2026-12-01; `converge` not run yet |

## Ways of working

[AGENTS.md](AGENTS.md) has the detailed rules that coding agents follow. This is
the short version. Notes for each item are at the [end of this file](#notes).

### 1. Instructions before code

One instruction file for every agent. `AGENTS.md` is the source. `CLAUDE.md`
imports it and `.github/copilot-instructions.md` points to it, so Claude Code,
Copilot, Codex and Antigravity work from the same rules.

### 2. Spec-driven SDLC

I use GitHub Spec Kit and initialise it myself:
constitution, specify, clarify, plan, checklist, tasks, analyze, implement,
converge, then verification. I approve the key steps before work moves on. The
[constitution](.specify/memory/constitution.md) holds the engineering principles.
Significant technical choices get a [decision record](docs/decisions/index.md).
After `implement` and `converge`, a
[Spec Kit hook](.specify/extensions.yml) updates the summary, status, notes and
docs, and asks me for my thinking on the work.

### 3. Backend

Python 3.11+ and FastAPI, with Pydantic v2 and pydantic-settings. uv for packages,
Ruff for lint and format, Pyright for type checking.

### 4. Frontend

React with TypeScript, styled with Tailwind and built with Vite. ESLint and
Prettier for lint and format.

### 5. Testing

Unit tests with pytest, Vitest and React Testing Library, with lint and type checks
as part of "done". Integration and end-to-end tests are
[designed](docs/quality/testing.md) but deferred. Answer quality has its own
[evaluation](docs/quality/evaluation.md).

### 6. Documentation

Technical docs live in [docs/](docs/index.md) and are built with MkDocs and the
Material theme. This README holds the summary, setup, ways of working and notes.

### 7. Notes

Every way of working has a running notes section, written the way a person would
write it.

## How this started

The first request I gave the agent, using Claude Code's `/init` command, as
typed. The assignment text that followed it is in [assignment.md](assignment.md).

```text
/init i want to create the isntructions file to follow following instructions file

I want to embed all my ways of working and details including this "/init" into Readme, with sections tracking notes at the end of all my ways of working and always the notes ection humanize.

i want to use python, reactjs using typescript and for python also use pyright with pydantic

for python fastapi
for reactjs typescript with tailwind
unit testcases
ALL standard SDLC process with speckit tool

put all tech docs inside docs/ folder
use mkdocs for techdocs

i will initialze speckit, for you you update instructions to follow

i will give all requirements once we have this instructions file which will be used by agents like github copilot, claude, openai,codex, anitygravity

Assigment:- create this content in assignment.md
```

## Limits and deferred work

From the specification and the plan.

- Later stage: cancelling an indexing run without deleting the repository.
- No sign-in. One local user. Do not expose it to a network.
- Public GitHub repositories and ZIP files only.
- Deep parsing for Python, TypeScript and JavaScript. Endpoints for FastAPI, Flask
  and Express.
- Re-indexing rebuilds the whole repository.
- No code changes, IDE integration or microservices.
- Integration and end-to-end tests are deferred.
- With the machine's Claude login instead of a token, the CLI adds the account email
  to what the model sees.
- Not checked with real services: a model refusal, the output limit and the API key
  route. Unit tests cover them.
- First text took 5.8 seconds at the 90th percentile against a 5 second target.
- Answers have not been judged for correctness yet (task T163 is mine).
- Opus 5.5, Sonnet 5.5 and Haiku 5.5 were compared (T164). All cited the expected files and
  declined all 9 unanswerable questions; the cheaper two cost about half and a thirtieth as
  much. Whether they answer correctly is not known until I judge the answers, so the default
  is unchanged.
- First text was slower still in the rerun (Opus 20 s at the 90th percentile, Sonnet 6.6 s,
  Haiku 7.4 s), probably because the service was busy.
- Piece sizes made no difference on the question set, because its files are small. The
  default of 1,500 tokens is untested against larger files.
- The "not enough evidence" cut-off (0.45) was chosen and measured on the same 35
  questions about made-up repositories.
- The citation check proves where a citation points, not that the lines prove the
  sentence.
- Repositories added by an earlier build must be re-indexed to be searchable.
- Indexing needs a Voyage key and sends redacted code to Voyage. A 500-file
  repository took 148 seconds, mostly waiting for Voyage.
- Deleting a repository at the size limit takes about 6 seconds.
- Route prefixes held in constants or settings are not worked out; those routes are
  marked unresolved.
- Packages installed only through another package show as unresolved imports.
- Secret removal also replaces some harmless sample values.
- GitHub allows 60 anonymous requests an hour and each added repository uses four.
- On phones, wide tables scroll sideways inside their box.
- No screen reader was used to check the screens; names, focus and announcements were
  checked in a browser and in tests.
- Time from opening the app to a first cited answer (SC-001) has not been measured with a
  new user.
- Leaving the chat screen while an answer is being written stops it.
- The web app's main script is 595 kB (180 kB compressed), above the build tool's 500 kB
  warning.
- Stored code is not encrypted by the app and relies on the computer's disk
  encryption. I accepted this on 2026-12-01.
- Secret removal uses pattern rules and will miss unusual secrets.
- The subscription setting is for my own local use. Others should use an API key.
- Desktop first. Phones can read the app but some controls may need a wider screen.
- Deleting a repository cannot recall data already sent to outside services.
- A missed quality target is reported here and does not block delivery.

The full list is under "MVP Boundaries" in the
[specification](specs/001-codebase-intelligence-assistant/spec.md).

## Submission write-up

The brief asks for my own thinking here, so these are for me to write. The material
column is background drafted with AI help. The questions are prompts, not answers.

| Item | Topic | My answer | Material | Question to answer |
| --- | --- | --- | --- | --- |
| a | Quick setup | See [Setup](#setup) | [Running](docs/operations/running.md) | Does it work on a clean machine? |
| b | Architecture overview | Owner to write | [High-level design](docs/architecture/overview.md), [stages](docs/architecture/stages.md) | How would I explain it in one minute? |
| c | Productionising, scaling, cloud | Owner to write | [Current architecture and scaling proposal](docs/operations/productionisation.md), [plan risks](specs/001-codebase-intelligence-assistant/plan.md) | What breaks first with many users? |
| d | RAG/LLM approach | Owner to write | [Retrieval and answers](docs/architecture/retrieval-and-answers.md), [records](docs/decisions/index.md) | Why these models, and what did I give up? |
| e | Key technical decisions | Owner to write | [Records](docs/decisions/index.md) | Which choices would I defend, and which am I unsure of? |
| f | Standards followed and skipped | Owner to write | [Constitution](.specify/memory/constitution.md) | What did I skip on purpose? |
| g | How I used AI tools | Owner to write | [Notes](#notes), [how this started](#how-this-started) | What do I always check? What do I never delegate? |
| h | With more time | Owner to write | [Limits](#limits-and-deferred-work) | What would I do first? |

### Submission status (checked 2026-12-02 against the brief)

| Item | State |
| --- | --- |
| Code in a repository | Committed locally, not pushed |
| a Setup | Written; builds from a clean copy; one machine only |
| b Architecture | Material in the docs; my own write-up not done |
| c Productionising | Current architecture and a staged scaling proposal written; I have not yet put it in my own words |
| d RAG and LLM approach | Written in [retrieval and answers](docs/architecture/retrieval-and-answers.md) and the decision records, with measured results; my own summary not done |
| e, f, g, h | My own write-up not done |
| i Own thoughts | Waits on b, c, e, f, g and h |
| Screenshots | Done |
| Video | [Recorded](codebase-intelligence-demo.mp4) (26 MB, in the repository) |
| Open work | Judging answers (T163); success criteria SC-001 and SC-007 not measured; first text over target |

## Screenshots

Taken from the running app on a made-up repository (light theme, 1440 pixels wide). The
answers are real answers from Claude.

| | |
| --- | --- |
| ![Repositories](docs/assets/screenshots/repositories.png) Repositories and the add form | ![Overview](docs/assets/screenshots/overview.png) Overview |
| ![Answer](docs/assets/screenshots/chat-answer.png) A checked answer with citations | ![Source](docs/assets/screenshots/chat-source.png) A citation opened beside the chat |
| ![Trace](docs/assets/screenshots/chat-trace.png) How this was found | ![Declined](docs/assets/screenshots/chat-not-enough-evidence.png) Not enough evidence |
| ![Files](docs/assets/screenshots/files.png) Files and symbols | ![Endpoints](docs/assets/screenshots/endpoints.png) Endpoints |
| ![Dependencies](docs/assets/screenshots/dependencies.png) Dependencies | |

Demo video: [codebase-intelligence-demo.mp4](codebase-intelligence-demo.mp4) (26 MB). The shots
it follows are in the [demo script](docs/quality/demo-script.md).

## Notes

Newest entry first under each heading.

### Instructions before code

- 2026-11-30: I ran `/init` again because the setup seemed to be missing. The
  agent checked and found the instruction files in this project folder.
- 2026-11-29: I asked for the instructions first and will give requirements after.
  The agent set up `AGENTS.md` as the shared file so the rules are not copied
  four times.

### Spec-driven SDLC

- 2026-12-02: I ran Phase 9. I reviewed it and accepted it. My own tasks are still open: the
  write-up of items b, c and e to h, the video, and the final review.
- 2026-12-02: I ran Phase 8. I reviewed it, including the open task (my judging of answers)
  and the missed first-text target, and accepted it. The model comparison first hit my
  usage limit and was run again afterwards.
- 2026-12-01: I ran Phase 7. I reviewed it, including the scenarios not walked again,
  the screen reader gap and the large script file, and accepted it.
- 2026-12-01: I ran Phase 6. I reviewed it, including the 0.45 cut-off and the missed
  first-text target, and accepted it.
- 2026-12-01: I ran Phase 5. I reviewed it, including the two added relationship
  fields and the slower delete that overwrites code on disk, and accepted it.
- 2026-12-01: I ran Phase 4. I reviewed it, including the change from query files to
  a tree walk and the unresolved constant prefixes, and accepted it.
- 2026-12-01: I ran Phase 3. Asked how, I chose to build the re-index routes early so
  a failed run can be retried, and to show a repository as ready with its files before
  analysis and search exist. I reviewed Phase 3 and accepted it.
- 2026-12-01: I ran `implement` for Phase 2, again leaving the one checklist item
  that waits for the finished feature open. I reviewed Phase 2 and accepted it.
- 2026-12-01: I ran `implement` for Phase 1. I let it go ahead with the one checklist
  item that can only be ticked once the feature exists, allowed the planned downloads,
  and said I had checked both services' data settings before the live checks.
- 2026-12-01: I reviewed Phase 1 and accepted it.
- 2026-12-01: The live checks showed my account email being added to subscription
  calls. I chose a private settings folder when a token is set.
- 2026-12-01: claude-lite-llm 0.3.4 became available. It covers the last two points
  the app had to handle itself, and the documents now use it.
- 2026-12-01: claude-lite-llm 0.3.3 became available and I asked for it to be applied
  and committed. The app no longer needs to override parts of the wrapper.
- 2026-12-01: I approved the answering service changes and released
  claude-lite-llm 0.3.2. The documents now use 0.3.2.
- 2026-12-01: I asked for answers to use my Claude subscription through my
  claude-lite-llm wrapper instead of an API key, and for Voyage through its MongoDB
  endpoint. Asked how, I chose to use wrapper 0.3.1 as it is, to have source markers
  checked by code, and to also support an API key chosen by setting.
- 2026-12-01: I approved the analysis and asked for the first commit of the
  planning documents.
- 2026-12-01: I ran `analyze` again and answered its findings as questions. I
  approved the current specification, took the recommended fixes, and chose to
  show cost estimates using the list prices by default.
- 2026-12-01: I answered the open checklist items as grouped questions. I took
  the recommended rules on all of them except screens, where I chose desktop
  first: phones only need to be readable.
- 2026-12-01: I asked the agent to tick the checklist items that are clearly
  satisfied. 34 are ticked and 41 are still open.
- 2026-12-01: I ran `analyze`, then asked for its findings as questions I could
  answer in chat instead of reading a table.
- 2026-12-01: I approved the specification and constitution 2.0.0, and asked for
  a wording amendment, 2.0.1. I chose to page conversation messages, test all
  four untested parts, build shutdown handling in Phase 3, keep one notes page
  per story, merge the repository screens without a separate dashboard, add a
  Docker development setup and apply the smaller fixes. I asked to add simple
  suggested questions, where the agent had recommended removing them.
- 2026-12-01: For the "not enough evidence" cut-off, in my words: "you can
  evaluate by doing some runs and add it fair". It will be set from trial runs
  once search is built.
- 2026-12-01: I approved the plan and all seven decision records, and ran
  `tasks` with nine phases of my own, from foundation to delivery. In my words:
  "Do not invent additional technology requirements."
- 2026-12-01: I said I had reviewed the requirements checklist and to go ahead
  with the fixes. I accepted relying on disk encryption for stored code and kept
  Playwright for the deferred end-to-end tests, both as the agent recommended.
  The agent applied the four fixes and moved design rules into the spec.
- 2026-12-01: I ran `checklist` for requirements quality across onboarding to
  documentation. In my words: "Do not treat checklist completion as
  implementation completion." The agent wrote the items and noted likely
  conflicts. I have not reviewed it yet.
- 2026-12-01: I ran `clarify` again for the diagrams. In my words: "validate and
  see if it makes sense for the plan, if not create updated diagram and it should
  evolve over the time in different stages", with an HLD in the plan and an LLD
  for each part.
- 2026-12-01: I answered five questions. Cancelling a run is for a later stage,
  not the first release as the agent recommended. I took the recommendation on
  the other four: a "How this was found" view, renaming chats, simple tips when
  there is not enough evidence, and saving and showing estimated cost.
- 2026-11-30: I asked for hooks so documentation is updated when functionality is
  completed, and chose Spec Kit hooks. They run after `implement` and
  `converge`. They have not fired yet because nothing is built.
- 2026-11-30: Before any code, I asked for the documentation to be brought up to
  date, with my thinking in these notes and a short summary at the top.
- 2026-11-30: For `plan` I asked for each technology to be compared on quality,
  complexity, cost, performance and privacy. In my words: "Do not select
  technologies solely because they are popular." I also asked for no second
  backend framework, no unnecessary microservices, and something that runs
  locally.
- 2026-11-30: I ran `plan`. The agent proposed an architecture and seven
  decision records in `docs/`. I have not approved them yet.
- 2026-11-30: For `clarify` I asked for at most five questions a round, nothing I
  had already specified, and no model or database choices yet. I took the agent's
  recommended option on all five.
- 2026-11-30: I ran `clarify` and answered five questions. Code may go to an
  external AI service after secrets are removed. Answers stream first and are
  checked after. Unsupported claims get flagged. Endpoints are for FastAPI,
  Flask and Express. Re-indexing rebuilds everything.
- 2026-11-30: For the scope I wrote: "Prioritize a working MVP." No unnecessary
  enterprise infrastructure, microservices, IDE integrations or automatic code
  modification. I left the LLM, embedding model, vector database and
  orchestration framework open, to be decided with decision records.
- 2026-11-30: I picked option 2 and ran `specify`. The first version covers
  Python, TypeScript and JavaScript, public GitHub repositories and ZIP uploads,
  and one local user with no sign-in.
- 2026-11-30: My constitution draft starts from maintainable, secure,
  production-ready software, and says "Prefer simplicity over unnecessary
  abstraction." I also asked for the notes to be updated with it.
- 2026-11-30: I gave the agent my own draft of the constitution and it became
  version 2.0.0. I chose to apply the production extras, like database and auth
  rules, only when the app needs them. The agent updated `AGENTS.md` to match.
- 2026-11-30: I initialized Spec Kit and the first workspace pass seeded the
  repository constitution with the agreed engineering principles.
- 2026-11-29: I will run the Spec Kit init myself. Not done yet.

### Backend

- 2026-12-02: A bold label in an answer, such as the name of a function, was marked "not
  supported by a source" because it named code. Labels like that are no longer flagged. The
  screenshots showed it.
- 2026-12-02: Added Sonnet and Haiku prices for cost estimates, and stopped sending the
  fallback option to Haiku, which does not support it. The evaluation runner can now change
  the piece size and the model for a run.
- 2026-12-01: Phase 6 built: search, both answering adapters, the citation check,
  saved conversations and the answer stream. Real runs showed two faults, now fixed:
  stray commas where the model listed sources, and a restart cutting an answer off
  without an error.
- 2026-12-01: Phase 5 built: pieces, Voyage search data, vector and keyword indexes,
  atomic publishing, suggested questions and read APIs. Testing showed deleted code
  stayed in the database files, so it is now overwritten.
- 2026-12-01: Phase 4 built: symbols, endpoints, dependencies and imports. Timing
  tests showed that parser queries and a few lookups became very slow on broken or
  very large files, so they were replaced before release.
- 2026-12-01: Phase 3 backend built: GitHub download, safe extraction, filtering,
  secret removal, one job at a time with recovery, and re-index.
- 2026-12-01: Phase 2 backend built: GitHub link and ZIP checks, repository storage,
  duplicates, cursor paging and delete that leaves no rows or files.
- 2026-12-01: Phase 1 backend built: settings, JSON logs with secret removal, one
  error format, host and origin checks, SQLite with migrations, and health, readiness
  and system routes.
- 2026-11-30: I made Python 3.11+, FastAPI, Pydantic v2, pydantic-settings, uv,
  Ruff, Pyright and pytest mandatory.
- 2026-11-29: Stack chosen. The agent filled in uv, Ruff and pytest as default
  tools; I can still change them.

### Frontend

- 2026-12-02: Screenshots of every screen added to the docs and the README.
- 2026-12-01: Phase 7 built: chat with live answers and a source panel, conversation
  history, file, endpoint and dependency screens, re-index and delete. The browser check
  found one colour pair just under the contrast target on highlighted code, and phone
  tables breaking words apart. Both are fixed.
- 2026-12-01: Progress shows the two new stages and counts pieces while search data
  is built.
- 2026-12-01: The overview shows the reading-code stage, the counts found and files
  that could not be fully read.
- 2026-12-01: Overview screen built: stages, failure with retry, summary and skipped
  files. Looking at it in the browser showed raw reason codes in the failure message and
  a misaligned filter. Both are fixed.
- 2026-12-01: Phase 2 front end built: add form, repository list and delete
  confirmation. A run in the browser showed two problems the tests had missed, lost
  keyboard focus after delete and a stale "Added" message. Both are fixed with tests.
- 2026-12-01: Phase 1 front end built: layout, routes, light and dark colours,
  loading, empty and error states, and API types generated from the backend. Checked in
  Chrome on a wide and a narrow window.
- 2026-11-30: I made React, TypeScript, Tailwind CSS, Vite, ESLint, Prettier,
  Vitest and React Testing Library mandatory.
- 2026-11-29: Stack chosen. Vite, npm, ESLint, Prettier and Vitest are the
  agent's suggested defaults, open to change.

### Testing

- 2026-12-02: 1017 backend and 151 frontend tests pass. Backend line and branch coverage is
  97%. A new test plants nine fake secrets and checks that none reaches storage, the search
  and answer services, answers, traces or logs; it fails when redaction is switched off.
  Containers built from a clean copy with no cache took about 3 minutes. Ten repositories,
  one with 2,000 files, indexed in 282 seconds for the large one, and reads stayed under
  200 ms.
- 2026-12-01: 151 frontend and 1010 backend tests pass. In a browser: no page errors, no
  unnamed controls, visible focus when tabbing, and no sideways page scrolling at 375,
  768 and 1440 pixels in light and dark.
- 2026-12-01: 1010 backend and 65 frontend tests pass. With real services, all
  citations resolved, 9 of 9 unanswerable questions were declined and 11 injection
  cases changed nothing. The conversation layer's tests were written after its code.
- 2026-12-01: 742 backend and 65 frontend tests pass. With Voyage, 500 made-up files
  indexed in 148 seconds against a 300 second target. Reads on 2,000 files took 60 ms
  or less.
- 2026-12-01: 622 backend and 64 frontend tests pass. Every endpoint and dependency
  of the fixture applications is found. On this project's own code all 13 routes were
  found.
- 2026-12-01: 543 backend and 62 frontend tests pass. In the container all 14 unsafe
  archives were rejected, a public repository was indexed in about 3 seconds, and no
  planted fake secret reached the database or logs.
- 2026-12-01: 296 backend and 45 frontend tests pass, with lint and type checks.
- 2026-12-01: 114 backend and 22 frontend tests pass, with Ruff, strict Pyright,
  ESLint, Prettier and the TypeScript check. `pip-audit` and `npm audit` found nothing.
  Live checks of Claude and Voyage are recorded in decisions 0009 and 0002.
- 2026-12-01: I asked for integration and end-to-end tests in the task phases,
  then chose to keep both deferred. They are listed in the tasks but not counted.
- 2026-12-01: Playwright stays as the tool for end-to-end tests, which are still
  deferred.
- 2026-11-30: In the planning request I asked for integration tests, retrieval
  evaluation and end-to-end tests to be defined. They are designed in `docs/`.
  Building the integration and end-to-end ones is still deferred.
- 2026-11-30: I decided on unit tests only for now. Integration and end-to-end
  tests are deferred.
- 2026-11-30: No application tests yet because there is no application code or
  approved feature specification.
- 2026-11-29: No tests yet because there is no code.

### Documentation

- 2026-12-02: I recorded the demo video and asked for it to be committed and linked here.
  The agent drove the app through the scenes in the demo script while I recorded.
- 2026-12-02: I asked for the productionising page to describe the current architecture and
  propose what scaling would need and how to approach it, instead of listing questions for
  me. It now has the architecture as built, what breaks first, a four-step proposal, a
  cloud mapping for AWS, GCP, Azure and Cloudflare, and an order of work. It is a proposal,
  not built or tested.
- 2026-12-02: Rewrote the top of this README: a plain explanation of how it works and the
  terms used, step-by-step setup, using the app, a folder map, settings and troubleshooting.
  Facts were checked against the code and the compose files; the steps were not run from a
  second machine.
- 2026-12-02: Checked the architecture, API and decision pages against the code and the
  generated OpenAPI document, added measured results to four decision records, a page of
  facts and open questions on productionising, backup and restore commands, and nine
  screenshots taken from the running app. All 21 diagrams draw in the docs site.
- 2026-12-01: Updated the story notes, the screen design and the stages page for the
  screens.
- 2026-12-01: Added the conversation notes and the first evaluation results, and
  updated the API, answering, configuration and operations pages.
- 2026-12-01: Added the notes page for asking questions and updated the API, data
  model, ingestion and logging pages.
- 2026-12-01: Updated decision 0005 and added notes for the explorer, endpoint and
  dependency stories.
- 2026-12-01: Updated the story notes, ingestion rules, running and security pages for
  Phase 3.
- 2026-12-01: Added implementation and testing notes for adding repositories and for
  delete under `docs/features/`.
- 2026-12-01: Updated setup, running, configuration and API pages to match the Phase 1
  code.
- 2026-12-01: The sketches were reviewed and replaced by a high-level design,
  staged diagrams and ten low-level designs under `docs/architecture/`. The
  original images are kept.
- 2026-11-30: The README now has a summary, a status table, known limits and a
  guide to the sections I still have to write.
- 2026-11-30: I required `docs/` to be the single home for technical
  documentation.
- 2026-11-30: Added the proposed design pages under `docs/`: architecture,
  reference, quality, operations and decisions.
- 2026-11-30: Confirmed that the existing MkDocs site builds in strict mode.
- 2026-11-29: Started the MkDocs site with a home page and a place for decision
  records.

### Notes

- 2026-11-29: Set up one heading per way of working so entries have a home.
