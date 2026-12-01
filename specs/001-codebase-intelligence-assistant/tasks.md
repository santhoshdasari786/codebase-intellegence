# Tasks: Codebase Intelligence Assistant

**Input**: Design documents from `/specs/001-codebase-intelligence-assistant/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md),
[data-model.md](data-model.md), [contracts/](contracts/rest-api.md),
[quickstart.md](quickstart.md). Canonical technical pages are in `docs/`; "data-model.md"
below means [docs/reference/data-model.md](../../docs/reference/data-model.md), "API"
means [docs/reference/api.md](../../docs/reference/api.md).

**Organization**: The nine phases requested by the owner. Story labels (`[US1]` to `[US7]`)
mark tasks that serve one user story; shared, quality and documentation tasks have none.
This replaces the template's one-phase-per-story layout.

**Spec Kit note**: phases follow the owner's list, so a phase can hold several stories.
The story table at the end gives each story's independent test and acceptance criteria.

**Tests**: Unit tests are required and written first. Integration and end-to-end tests are
deferred by constitution 2.0.1 and listed without checkboxes in Phase 8.

## Format: `[ID] [P?] [Story?] Description`

- **[P]**: can run in parallel with its neighbours (different files, nothing pending)
- **[OWNER]**: only the owner can do or finish it
- Each phase ends with validation tasks. A task is done only when its checks pass.

## Rules for every task

- Write the listed test first and see it fail.
- No network and no real model in unit tests.
- Settings come from environment variables; update `.env.example` with any new one.
- Add the log events in `docs/operations/observability.md` for the step you build.
- Do not add technologies that are not in the plan or decision records.

---

## Phase 1: Foundation

**Purpose**: Both applications build, lint, type check, test and run. Blocks everything.

- [X] T001 Create uv project with Python 3.12, runtime and dev dependencies from the plan, and package `app` in `backend/pyproject.toml`
- [X] T002 Configure Ruff lint and format and strict Pyright in `backend/pyproject.toml` and `backend/pyrightconfig.json`
- [X] T003 [P] Scaffold Vite React app with TypeScript 5.9 in strict mode in `frontend/package.json`, `frontend/tsconfig.json` and `frontend/vite.config.ts`, proxying `/api` to port 8000
- [X] T004 Configure Tailwind CSS and base design tokens in `frontend/src/index.css` and `frontend/vite.config.ts`
- [X] T005 Configure ESLint and Prettier with `lint`, `typecheck` and format scripts in `frontend/eslint.config.js`, `frontend/.prettierrc` and `frontend/package.json`
- [X] T006 [P] Configure pytest with a no-network guard in `backend/tests/conftest.py`
- [X] T007 [P] Configure Vitest and React Testing Library with a fetch fake in `frontend/vitest.config.ts` and `frontend/tests/setup.ts`
- [X] T008 Write settings tests (defaults, limits, price table, missing keys, secrets hidden) in `backend/tests/core/test_settings.py` (FR-009, FR-049). Refuse an embedding model outside the supported list (FR-021)
- [X] T009 Implement pydantic-settings with every variable in `docs/reference/configuration.md` in `backend/src/app/core/settings.py` and `.env.example`. Include the default price table and the embedding model list
- [X] T010 [P] Write tests for error bodies, trace ids and log redaction in `backend/tests/core/test_errors_logging.py` (AC-19)
- [X] T011 Implement structured logging with trace id and secret redaction in `backend/src/app/core/logging.py` (FR-046)
- [X] T012 Implement `ErrorBody`, error codes from the API page and the central handler in `backend/src/app/core/errors.py` (ES-018)
- [X] T013 Write tests for host and origin rejection and security headers in `backend/tests/api/test_security_middleware.py` (AC-18)
- [X] T014 Implement allowed-host and origin checks, content security policy and no cross-origin access in `backend/src/app/api/security.py` (FR-045)
- [X] T015 Write tests for connection setup and migration ordering in `backend/tests/storage/test_database.py`
- [X] T016 Implement SQLite connection factory (WAL, foreign keys, sqlite-vec, thread pool) and numbered SQL migration runner in `backend/src/app/storage/database.py` and `backend/src/app/storage/migrate.py`
- [X] T017 Define `Health`, `Readiness`, `SystemInfo` and `Limits` in `backend/src/app/api/schemas/system.py` from the API page
- [X] T018 Write tests for `/health`, `/ready` and `/system` including each failed check and no external call in `backend/tests/api/test_system.py` (AC-19)
- [X] T019 Implement the FastAPI app, dependency wiring, system routes and static file serving in `backend/src/app/main.py` and `backend/src/app/api/system.py` (FR-047)
- [X] T020 Write tests for layout, routing and loading and error states in `frontend/tests/app/Layout.test.tsx`
- [X] T021 Implement layout, routes, query client and shared loading, empty and error components in `frontend/src/app/` and `frontend/src/components/`
- [X] T022 Write API client tests (typed errors, error bodies, aborts) in `frontend/tests/api/client.test.ts`
- [X] T023 Add type generation from OpenAPI and a typed API client in `frontend/src/api/client.ts` and `frontend/package.json`
- [X] T024 Create the two-stage image with the Claude Code CLI at a pinned version, non-root, one server process, port published on 127.0.0.1 with a data volume in `Dockerfile`, `compose.yaml` and `.dockerignore` (NFR-010, FR-052)
- [X] T025 Add the development compose file with live reload and ports on 127.0.0.1 in `compose.dev.yaml` (NFR-010)
- [X] T026 [OWNER] Put the Voyage model API key and either a Claude subscription token or an Anthropic API key in `.env`, and check both services' data settings
- [X] T027 With throwaway scripts, check subscription sign-in and isolation, marker compliance, time to first text and completion, that stop ends the process, reported stop reasons, Voyage rate limits and client base URL, and API citation token overhead if a key exists; record results in `docs/decisions/0009-claude-subscription-access.md` and `docs/decisions/0002-embedding-model.md` (SC-002, SC-003, FR-052)

### Validation

- [X] T028 Run every backend and frontend command in `AGENTS.md`, then `docker compose up --build` and `docker compose -f compose.dev.yaml up`; record results and correct commands in `AGENTS.md`
- [X] T029 Run the `speckit-docs-update` skill for Phase 1, updating `README.md` and `docs/operations/running.md`

**Checkpoint**: empty application runs locally and in a container; all checks pass.

---

## Phase 2: Repository management (US1, US7)

**Goal**: Repositories can be submitted, listed and removed.

**Independent test**: Submit a link and a ZIP, see them queued, delete one.

### Tests first

- [X] T030 [P] [US1] Write GitHub URL and ref validation tests, accepted and rejected forms, in `backend/tests/sources/test_github_url.py` (AC-01, ES-001). Include the accepted link form in spec FR-001
- [X] T031 [P] [US1] Write repository storage, duplicate identity and derived state tests in `backend/tests/repositories/test_service.py` (AC-02, ES-010). Include automatic naming from spec FR-005
- [X] T032 [P] [US1] Write API tests for create (link, ZIP), list with paging, get, delete and ZIP size and type errors in `backend/tests/api/test_repositories.py` (AC-01, ES-004, ES-006). A rejected ZIP returns the right error and leaves no repository or file (ES-004, ES-005, ES-006)
- [X] T033 [P] [US1] Write archive entry list check tests: corrupt, encrypted, unsafe, duplicate and case-clashing paths, declared limits in `backend/tests/sources/test_archive_check.py` (ES-004 to ES-006)
- [X] T034 [P] [US1] Write add form, list, duplicate, privacy notice and delete confirmation tests in `frontend/tests/features/repositories/AddRepository.test.tsx` (AC-15)

### Implementation

- [X] T035 [US1] Create migration `backend/src/app/storage/migrations/001_repositories.sql` for data-model.md `repository.source_type`, `repository.source_key`, `repository.source_url`, `repository.ref`, `repository.current_version_id`, `repository.delete_requested_at`, `repository_version.id`, `repository_version.status`, `ingestion_job.kind`, `ingestion_job.status`, `ingestion_job.stage`, `ingestion_job.version_id`, `ingestion_job.error_code`, `ingestion_job.error_message`, `ingestion_job.error_details`, `ingestion_job.started_at`, `ingestion_job.finished_at`, `repository_version.indexed_at`, with the one-active-job index
- [X] T036 [P] [US1] Define domain models in `backend/src/app/repositories/models.py` using data-model.md `repository.*`, `repository_version.*` and `ingestion_job.*`
- [X] T037 [P] [US1] Define `GitHubRepositoryCreate`, `Repository`, `JobStatus`, `VersionSummary` and `Page` in `backend/src/app/api/schemas/repositories.py` from the API page
- [X] T038 [US1] Implement repository storage with cursor paging in `backend/src/app/storage/repositories.py`
- [X] T039 [P] [US1] Implement URL and ref validation in `backend/src/app/sources/github_url.py` (FR-001, FR-002)
- [X] T040 [P] [US1] Implement streamed ZIP receipt with size cap, type check and content hash in `backend/src/app/sources/zip.py` (FR-003, FR-009). Accept an optional name (FR-005)
- [X] T041 [US1] Implement the entry list check run during upload, before anything is stored, in `backend/src/app/sources/archive_check.py` (FR-008)
- [X] T042 [US1] Implement create, duplicate detection, naming, derived state and list in `backend/src/app/repositories/service.py` (FR-004 to FR-006). Call the archive check and delete a rejected upload
- [X] T043 [US7] Implement delete removing every row and temporary file, verified by a no-rows-left test, in `backend/src/app/repositories/service.py` and `backend/tests/repositories/test_delete.py` (FR-044, AC-17)
- [X] T044 [US1] Implement repository routes in `backend/src/app/api/repositories.py`
- [X] T045 [US1] Regenerate API types and build the add form (link or ZIP) with privacy and secret-removal notices and error messages in `frontend/src/features/repositories/AddRepository.tsx` (NFR-005, ES-001, ES-010)
- [X] T046 [US1] Build the repository list as the dashboard, with states, summaries, empty state and delete confirmation in `frontend/src/features/repositories/RepositoryList.tsx`. The delete confirmation names the repository and says sent data cannot be recalled (FR-044)

### Validation

- [X] T047 Run all checks, exercise add and delete in the running app in a browser, and run the `speckit-docs-update` skill on `README.md` and `docs/features/` (AC-01, AC-02)

**Checkpoint**: submissions are stored as queued jobs; nothing is indexed yet.

---

## Phase 3: Ingestion (US1)

**Goal**: A submission is fetched, extracted safely, filtered and tracked to success or failure.

**Independent test**: Index a public repository and each fixture ZIP; unsafe ones leave nothing.

### Tests first

- [X] T048 [P] [US1] Create fixture repositories (skip cases, planted fake secrets) and a generator for unsafe archives in `backend/tests/fixtures/` (AC-03, AC-05)
- [X] T049 [P] [US1] Write safe extraction tests: traversal, absolute paths, links inside and outside, special files, nested archives, bomb ratio, each limit, encrypted, corrupt, single top folder, case-colliding names, in `backend/tests/sources/test_archive.py` (AC-03, ES-004 to ES-006). Reject duplicate and case-clashing paths and strip a single top folder (FR-003)
- [X] T050 [P] [US1] Write GitHub source tests with faked HTTP: private, not found, missing ref, rate limit, redirect to an unexpected host, size cap, ZIP download and wrapper folder removal in `backend/tests/sources/test_github.py` (ES-002, ES-003). Cover `ref_not_found` and the 30 s timeout with 2 retries (ES-021)
- [X] T051 [P] [US1] Write filtering, language, file kind and encoding tests covering every skip reason in `backend/tests/ingestion/test_discovery.py` (AC-05, ES-007, ES-008). Cover nested ignore files, ignored manifests and the extension table (FR-011, FR-013)
- [X] T052 [P] [US1] Write redaction tests including unchanged line count and nothing in logs in `backend/tests/ingestion/test_redaction.py` (AC-04)
- [X] T053 [P] [US1] Write job queue tests: one running job, progress, stop on delete, restart recovery, re-index refused while active in `backend/tests/jobs/test_worker.py` (ES-009, ES-017)
- [X] T054 [P] [US1] Write ingestion runner tests: stage order, progress, failure and cleanup at each stage with fakes in `backend/tests/ingestion/test_runner.py` (ES-009)
- [X] T055 [P] [US1] Write temporary file cleanup and graceful shutdown tests: success, failure, delete, startup after interruption, job marked interrupted, database closed in `backend/tests/jobs/test_shutdown_cleanup.py` (AC-04, ES-009)

### Implementation

- [X] T056 [US1] Implement extraction reusing `archive_check.py`, rechecking while writing with all limits and temporary folder cleanup in `backend/src/app/sources/archive.py` (FR-007 to FR-009)
- [X] T057 [US1] Implement metadata check, commit resolution and capped ZIP download with the wrapper folder removed in `backend/src/app/sources/github.py`, and call the check from create in `backend/src/app/repositories/service.py` (FR-001, FR-002, FR-005)
- [X] T058 [US1] Create migration `backend/src/app/storage/migrations/002_files.sql` and storage in `backend/src/app/storage/files.py` for data-model.md `file.path`, `file.language`, `file.kind`, `file.status`, `file.skip_reason`, `file.parse_status`, `file.line_count`, `file.content`, `file.redaction_count`
- [X] T059 [US1] Implement filtering, ignore rules, binary, generated and minified detection and manifest exceptions in `backend/src/app/ingestion/discovery.py` (FR-011, FR-012, FR-015)
- [X] T060 [P] [US1] Implement language and file kind detection in `backend/src/app/ingestion/languages.py` (FR-013)
- [X] T061 [P] [US1] Implement secret file exclusion and line-preserving redaction in `backend/src/app/ingestion/redaction.py` (FR-010)
- [X] T062 [US1] Implement the persisted job queue, worker, stop and startup recovery in `backend/src/app/jobs/worker.py` (NFR-003)
- [X] T063 [US1] Implement the staged runner with progress, limited retries, failure codes and staging cleanup in `backend/src/app/ingestion/runner.py` (FR-004, FR-016, ES-009)
- [X] T064 [US1] Implement upload and work folder cleanup after jobs, on delete and at startup in `backend/src/app/jobs/cleanup.py` (FR-010, FR-044)
- [X] T065 [US1] Implement graceful shutdown that stops the worker, marks the running job interrupted and closes the database in `backend/src/app/main.py` and `backend/src/app/jobs/worker.py` (NFR-003)
- [X] T066 [US1] Stop the active job before delete and start the worker with the app in `backend/src/app/repositories/service.py` and `backend/src/app/main.py` (ES-017)
- [X] T067 [US1] Define `SkippedFile` and its page in `backend/src/app/api/schemas/explorer.py` from the API page
- [X] T068 [US1] Implement the skipped files route in `backend/src/app/api/explorer.py` with tests in `backend/tests/api/test_skipped_files.py` (FR-012)
- [X] T069 [P] [US1] Write progress, failure, retry and summary tests in `frontend/tests/features/repositories/Progress.test.tsx`
- [X] T070 [US1] Build the overview screen with polling, stages, failure with retry, summary and skipped files in `frontend/src/features/repositories/RepositoryOverview.tsx` (FR-004)

### Validation

- [X] T071 Run all checks, index one real public repository and every unsafe fixture in the running app, and run the `speckit-docs-update` skill on `README.md` and `docs/features/` (AC-03 to AC-05, SC-010)

**Checkpoint**: files are stored redacted; runs report success or a clear failure.

Two choices by the owner on 2026-12-01: T103 (re-index routes) was built in this phase
because retry needs it, and a run publishes the stored files before analysis and search
exist. T091 stays open for its search checks; its switching and failure cases are tested.

---

## Phase 4: Code intelligence (US1, US3, US4, US5)

**Goal**: Symbols, imports, endpoints and dependencies with exact line ranges.

**Independent test**: Analysis of fixture repositories matches expected lists.

### Tests first

- [X] T072 [P] [US3] Create Python, FastAPI, Flask, Express TypeScript and mixed fixtures with expected results in `backend/tests/fixtures/code/` (AC-06, AC-07, SC-011)
- [X] T073 [P] [US3] Write Python symbol and parse status tests, including decorators, nesting and broken files, in `backend/tests/analysis/test_python.py` (AC-06). Use the symbol kinds and line rules in spec FR-014
- [X] T074 [P] [US3] Write TypeScript, TSX and JavaScript symbol tests, including arrow functions and broken files, in `backend/tests/analysis/test_typescript.py` (AC-06). Use the symbol kinds and line rules in spec FR-014
- [X] T075 [P] [US4] Write endpoint tests for prefixes, mounts, multiple methods, anonymous handlers and unresolved paths in `backend/tests/analysis/test_endpoints.py` (AC-07). Cover one row per method and joined literal prefixes (FR-017)
- [X] T076 [P] [US5] Write manifest tests for every supported section and invalid or duplicate entries in `backend/tests/analysis/test_manifests.py` (AC-07). An invalid manifest never fails indexing (FR-018)
- [X] T077 [P] [US5] Write import resolution tests for file, package, standard library and unresolved in `backend/tests/analysis/test_imports.py` (AC-07)

### Implementation

- [X] T078 [US3] Define `ParsedFile` models, the `LanguageParser` interface and tree-sitter loading in `backend/src/app/analysis/parsers/base.py` (FR-014)
- [X] T079 [P] [US3] Implement Python symbols and imports in `backend/src/app/analysis/parsers/python.py` and `python.scm`
- [X] T080 [P] [US3] Implement TypeScript, TSX and JavaScript symbols and imports in `backend/src/app/analysis/parsers/typescript.py` and `typescript.scm`
- [X] T081 [US3] Create migration `backend/src/app/storage/migrations/003_analysis.sql` and storage in `backend/src/app/storage/analysis.py` for data-model.md `symbol.kind`, `symbol.parent_id`, `symbol.signature`, `symbol.line_start`, `symbol.line_end`, `endpoint.framework`, `endpoint.resolved`, `endpoint.handler`, `dependency.ecosystem`, `dependency.constraint`, `dependency.scope`, `dependency.line_start`, `dependency.line_end`, `import_edge.line_end`, `import_edge.target_file_id`, `import_edge.dependency_id`, `import_edge.resolution`
- [X] T082 [P] [US4] Implement FastAPI and Flask extraction in `backend/src/app/analysis/endpoints/python.py` (FR-017)
- [X] T083 [P] [US4] Implement Express extraction in `backend/src/app/analysis/endpoints/express.py` (FR-017)
- [X] T084 [P] [US5] Implement manifest reading with line numbers in `backend/src/app/analysis/dependencies/manifests.py` (FR-018)
- [X] T085 [US5] Implement import resolution in `backend/src/app/analysis/dependencies/imports.py` (FR-019)
- [X] T086 [US1] Add the analysing stage to `backend/src/app/ingestion/runner.py`, continuing past parse failures (FR-016, ES-008)

### Validation

- [X] T087 Run all checks, compare fixture results with the 90% endpoint and 95% dependency targets, and run the `speckit-docs-update` skill on `README.md` and `docs/features/` (AC-06, AC-07, SC-011)

**Checkpoint**: analysis results are stored in the staging version.

T079 and T080 were built without `.scm` query files: a single tree walk replaced the
queries, for the reason recorded in decision 0005.

---

## Phase 5: Indexing (US1, US2, US3, US4, US5, US7)

**Goal**: Searchable, published versions, safe re-indexing and read APIs for explorers.

**Independent test**: Index, re-index with changes and with a failure; read results by API.

### Tests first

- [ ] T088 [P] [US2] Write chunking tests: exact lines, whole functions, oversize splitting and overlap, docs headings, windows, metadata in `backend/tests/analysis/test_chunking.py` (AC-08)
- [ ] T089 [P] [US2] Write embedder tests with a faked client: batching, retries, usage, failure in `backend/tests/providers/test_embeddings.py` (AC-22, ES-019). Request 1,024 dimensions and fail on any other size (FR-021)
- [ ] T090 [P] [US2] Write vector and keyword storage tests: filters, version isolation, deletion in `backend/tests/storage/test_search_indexes.py` (AC-10)
- [ ] T091 [P] [US7] Write publish and re-index tests: atomic switch, failure keeps old version, model mismatch in `backend/tests/repositories/test_reindex.py` (AC-17). A successful ZIP re-index updates the source key; a file of another repository is refused (FR-006)
- [ ] T092 [P] [US1] Extend runner tests for chunking, embedding and publishing stages and parse problem counts in `backend/tests/ingestion/test_runner_indexing.py` (ES-019)
- [ ] T093 [P] [US2] Write suggested question tests: each template, at most four, none without facts in `backend/tests/ingestion/test_suggestions.py` (AC-23)
- [ ] T094 [P] [US3] Write read API tests for tree, file detail, symbol search, endpoints, dependencies and relationships in `backend/tests/api/test_explorer.py` (AC-15, NFR-001). A file or dependency identifier from another repository is refused (FR-026)

### Implementation

- [ ] T095 [US2] Implement symbol-aware chunking and metadata in `backend/src/app/analysis/chunking.py` (FR-020)
- [ ] T096 [P] [US2] Define the `Embedder` interface and Voyage adapter with a deterministic fake in `backend/src/app/providers/embeddings.py` and `backend/tests/fakes.py` (FR-021, NFR-008)
- [ ] T097 [US2] Create migration `backend/src/app/storage/migrations/004_search.sql` for data-model.md `chunk.symbol_id`, `chunk.language`, `chunk.file_kind`, `chunk.symbol_kind`, `chunk.line_start`, `chunk.line_end`, `chunk_vector.embedding`, `chunk_fts.content`, `repository_version.embedding_model`, `repository_version.embedding_dimensions`
- [ ] T098 [P] [US2] Implement `VectorIndex` in `backend/src/app/storage/vectors.py`
- [ ] T099 [P] [US2] Implement `KeywordIndex` in `backend/src/app/storage/keywords.py` (FR-022)
- [ ] T100 [US7] Implement atomic publish, old version removal and full deletion of search rows in `backend/src/app/storage/versions.py` (FR-026, FR-044). Update the ZIP source key on publish (FR-006)
- [ ] T101 [US1] Add chunking, embedding and publishing stages with summary counts to `backend/src/app/ingestion/runner.py` (FR-005, FR-013)
- [ ] T102 [US2] Implement rule-based suggested questions stored in the version summary in `backend/src/app/ingestion/suggestions.py` (FR-051)
- [X] T103 [US7] Implement GitHub and ZIP re-index routes, refused while a job runs, in `backend/src/app/repositories/service.py` and `backend/src/app/api/repositories.py` (FR-042, ES-017). Run the archive check and refuse another repository's ZIP (ES-010)
- [ ] T104 [US3] Define explorer, endpoint, dependency and relationship models in `backend/src/app/api/schemas/explorer.py`, `endpoints.py` and `packages.py` from the API page
- [ ] T105 [US3] Implement tree, file detail and symbol search in `backend/src/app/api/explorer.py` with paging (FR-036)
- [ ] T106 [P] [US4] Implement the endpoints route with filters and supported frameworks in `backend/src/app/api/endpoints.py` (FR-037)
- [ ] T107 [P] [US5] Implement dependency, importing-files and relationships routes in `backend/src/app/api/packages.py` (FR-038)

### Validation

- [ ] T108 Run all checks, time indexing of a 500 file repository and explorer reads at the size limit, and run the `speckit-docs-update` skill on `README.md` and `docs/features/` (AC-08, AC-17, SC-002, NFR-001)

**Checkpoint**: repositories reach ready and can be searched and re-indexed.

---

## Phase 6: Retrieval and answers (US2, US6)

**Goal**: Cited, checked, streamed answers with saved history.

**Independent test**: Through the API, ask exact, conceptual, follow-up and unanswerable questions.

### Tests first

- [ ] T109 [P] [US2] Write search plan tests: identifiers, intent, follow-up rewrite and its failure in `backend/tests/retrieval/test_planner.py` (AC-11)
- [ ] T110 [P] [US2] Write exact, keyword, vector, fusion, filter precedence, endpoint context and isolation tests in `backend/tests/retrieval/test_hybrid.py` (AC-09, AC-10)
- [ ] T111 [P] [US2] Write rerank, kept exact definitions, evidence gate and limited search tests in `backend/tests/retrieval/test_rerank_gate.py` (AC-12, AC-22). Cover an embedding model mismatch and search timeouts (FR-021, NFR-003)
- [ ] T112 [P] [US2] Write context budget, merging, history, line map and facts-as-evidence tests in `backend/tests/answering/test_context.py` (AC-11). Cover the history-trimmed flag
- [ ] T113 [P] [US2] Write citation mapping and outcome tests for every row of the check table, invalid ranges and stale versions in `backend/tests/answering/test_citations.py` (AC-12, ES-014). Cover General note paragraphs with and without repository names (FR-029)
- [ ] T114 [P] [US2] Write API adapter tests with a faked client: streaming, citations, usage, refusal, retries, missing key in `backend/tests/providers/test_claude_api.py` (ES-011, ES-012, AC-24)
- [ ] T115 [P] [US2] Write subscription adapter tests with a faked process: isolation options, private settings folder when a token is set, the output limit error reported as a shortened answer, both API key variables absent from the call, effort, empty working folder, streaming, structured rewrite, successful answers containing "unauthorized" or "session limit", sign-in and limit errors, first text and total timeouts, stop ending the process, a stream with no final result, missing program in `backend/tests/providers/test_claude_subscription.py` (FR-052, AC-24, ES-011, ES-012)
- [ ] T116 [P] [US2] Write marker parser tests: valid, malformed, unknown source, out-of-range, in-code and split-across-chunk markers in `backend/tests/answering/test_markers.py` (FR-030, FR-031, AC-12)
- [ ] T117 [P] [US2] Write prompt injection tests: evidence only in documents, no tools, instructions not revealed in `backend/tests/answering/test_injection.py` (AC-13)
- [ ] T118 [P] [US6] Write conversation, rename, saving, stop, retry, concurrent answer, trace and cost tests in `backend/tests/conversations/test_service.py` (AC-16, AC-20, AC-21)
- [ ] T119 [P] [US2] Write API tests for conversation routes, message paging, event order, invalid retry, unknown endpoint, errors and trace in `backend/tests/api/test_conversations.py` (AC-14). Cover the page limit maximum of 100 and access across repositories (FR-026)
- [ ] T120 [P] [US2] Write question service tests: stages, weak evidence skips the model, stop, retry, provider failures and shutdown of open streams in `backend/tests/answering/test_service.py` (AC-12, AC-14, AC-22). Cover deletion and version change during an answer, declined answers and timeouts (ES-020, ES-022)
- [ ] T121 [P] Write evaluation scoring tests for each metric on known inputs in `backend/tests/evals/test_scoring.py` (NFR-009)
- [ ] T122 [P] [US7] Write startup recovery tests: pending questions become stopped and marked repositories are deleted in `backend/tests/jobs/test_startup_recovery.py` (FR-044)

### Implementation

- [ ] T123 [US2] Define `AnswerModel`, its Pydantic events and provider selection in `backend/src/app/providers/llm.py` (FR-052)
- [ ] T124 [US2] Implement the subscription adapter on `ClaudeClient` with the handling and follow-ups in decision 0009, pinning `claude-lite-llm==0.3.4` in `backend/src/app/providers/claude_subscription.py` (FR-052, FR-034)
- [ ] T125 [US2] Implement the streaming marker parser in `backend/src/app/answering/markers.py` (FR-030, FR-031)
- [ ] T126 [P] [US2] Implement the API adapter (stream, citations, structured rewrite, refusal fallback, usage) in `backend/src/app/providers/claude_api.py` (FR-052)
- [ ] T127 [US2] Define `SearchPlan` and `RetrievalResult` and implement the planner, including `endpoint_id` context in `backend/src/app/retrieval/planner.py` (FR-025, FR-028)
- [ ] T128 [P] [US2] Implement exact and keyword retrieval in `backend/src/app/retrieval/keyword.py` (FR-022)
- [ ] T129 [P] [US2] Implement vector retrieval in `backend/src/app/retrieval/semantic.py` (FR-023)
- [ ] T130 [US2] Implement rank fusion, metadata filters, server-set version and endpoint, dependency and import facts and the chosen endpoint's source in `backend/src/app/retrieval/hybrid.py` (FR-024 to FR-027)
- [ ] T131 [US2] Implement `Reranker` (Voyage and pass-through), evidence gate, closest files, rule-based tips and limited search in `backend/src/app/retrieval/rerank.py` (FR-032, FR-050, ES-013)
- [ ] T132 [US2] Implement context construction and versioned prompts in `backend/src/app/answering/context.py` and `backend/src/app/answering/prompts/` (FR-029, FR-033, NFR-011)
- [ ] T133 [US2] Implement the pure citation checker and outcomes in `backend/src/app/answering/citations.py` (FR-030, FR-031)
- [ ] T134 [US2] Implement the trace collector and cost estimate in `backend/src/app/conversations/trace.py` (FR-048, FR-049)
- [ ] T135 [US2] Implement the question service with stages, stop and retry in `backend/src/app/answering/service.py` (FR-034)
- [ ] T136 [US6] Create migration `backend/src/app/storage/migrations/005_conversations.sql` and storage in `backend/src/app/storage/conversations.py` for data-model.md `conversation.title` (1 to 200 per API), `message.role`, `message.status`, `message.outcome`, `message.version_id`, `message.model`, `message.prompt_version`, `message.search_limited`, `message.history_trimmed`, `message.content`, `message.tips`, `message.truncated`, `citation.line_start`, `citation.line_end`, `citation.version_id`, `answer_trace.citation_check`, `answer_trace.estimated_cost_usd`
- [ ] T137 [US6] Define conversation, message, citation, question and trace models in `backend/src/app/api/schemas/conversations.py` from the API page
- [ ] T138 [US6] Implement conversations, history, title default, rename, delete, one answer at a time, stale citations in `backend/src/app/conversations/service.py` (FR-040, FR-041, FR-043)
- [ ] T139 [US2] Implement conversation routes, paged messages, server-sent events closed on shutdown, `endpoint_id` and `retry_of` checks, 2,000 character limit and trace route in `backend/src/app/api/conversations.py` (ES-015, ES-016)
- [ ] T140 [US7] Implement startup recovery of pending questions and requested deletions in `backend/src/app/jobs/recovery.py` (FR-044)

### Trial evaluation

- [ ] T141 Create at least 30 evaluation questions (8 unanswerable) over two pinned repositories and 10 injection cases in `backend/evals/questions/` (SC-005 to SC-009)
- [ ] T142 Implement the evaluation runner reporting retrieval and answer metrics, latency, tokens and cost in `backend/evals/run.py` (NFR-009)
- [ ] T143 [US2] Run trial evaluations, choose a fair starting `EVIDENCE_MIN_SCORE` from the scores of answerable and unanswerable questions, and record it with the evidence in `docs/reference/configuration.md`, `.env.example` and `backend/evals/reports/` (SC-008)

### Validation

- [ ] T144 Run all checks, ask a sample of the question set by hand through the API with real providers, confirm one trace id covers retrieval to check, and run the `speckit-docs-update` skill on `README.md` and `docs/features/` (AC-09 to AC-14, AC-19 to AC-22)

**Checkpoint**: answers work end to end through the API.

---

## Phase 7: Frontend (US2 to US7)

**Goal**: Complete user journeys with loading, empty, error and success states.

**Independent test**: Each story below can be exercised in the browser on its own.

- [ ] T145 Regenerate API types in `frontend/src/api/schema.ts`
- [ ] T146 [P] [US2] Write code view tests (line numbers, highlight, large file, no script execution) in `frontend/tests/components/CodeView.test.tsx`, then build it with highlighting and virtual scrolling in `frontend/src/components/CodeView.tsx` (FR-035, SC-012)
- [ ] T147 [P] [US2] Write event stream reader tests (split chunks, error, abort) in `frontend/tests/api/sse.test.ts`, then implement `frontend/src/api/sse.ts`
- [ ] T148 [P] [US2] Build safe markdown with raw HTML, images and automatic links off, tested with hostile content in `frontend/src/components/Markdown.tsx` and `frontend/tests/components/Markdown.test.tsx` (FR-035, AC-13)
- [ ] T149 [US2] Write chat state tests for every answer state and suggested questions in `frontend/tests/features/chat/Chat.test.tsx` (AC-12, AC-14, AC-23)
- [ ] T150 [US2] Build chat with streaming, unverified marking, stop, retry, filters, outcomes, unsupported marking, tips, limited search notice and suggested questions in `frontend/src/features/chat/Chat.tsx` (FR-025, FR-031, FR-032, FR-050). Show the history-trimmed notice and General note paragraphs (FR-029)
- [ ] T151 [US2] Build citation navigation, source panel, narrow screen sheet and stale excerpt with tests in `frontend/src/features/chat/SourcePanel.tsx` and `frontend/tests/features/chat/SourcePanel.test.tsx` (FR-039, FR-043). The panel takes focus, closes with Escape and returns focus (NFR-007)
- [ ] T152 [US2] Build the "How this was found" panel with usage and estimated cost, with tests, in `frontend/src/features/chat/AnswerTrace.tsx` and `frontend/tests/features/chat/AnswerTrace.test.tsx` (AC-20, AC-21)
- [ ] T153 [US6] Build conversation list, start, open, continue, rename, delete and loading older messages, with tests, in `frontend/src/features/chat/Conversations.tsx` and `frontend/tests/features/chat/Conversations.test.tsx` (AC-16)
- [ ] T154 [P] [US3] Build tree, file view, symbols, name search and empty states, with tests, in `frontend/src/features/explorer/Explorer.tsx` and `frontend/tests/features/explorer/Explorer.test.tsx` (FR-036, AC-15)
- [ ] T155 [P] [US4] Build the API explorer with filters, source opening, ask about endpoint and none-found state, with tests, in `frontend/src/features/endpoints/Endpoints.tsx` and `frontend/tests/features/endpoints/Endpoints.test.tsx` (FR-037, AC-15)
- [ ] T156 [P] [US5] Build packages and per-file imports with unresolved marking, with tests, in `frontend/src/features/dependencies/Dependencies.tsx` and `frontend/tests/features/dependencies/Dependencies.test.tsx` (FR-038, AC-15)
- [ ] T157 [US7] Write tests, then add re-index (including new ZIP), failure with old version kept, earlier-version notices and delete to `frontend/src/features/repositories/RepositoryList.tsx` and `RepositoryOverview.tsx` with `frontend/tests/features/repositories/Lifecycle.test.tsx` (AC-17)
- [ ] T158 Review keyboard use, focus, live status announcements, contrast and desktop, tablet and phone layouts in a browser, and fix findings in `frontend/src/` (NFR-006, NFR-007). Phones need readable text only, as in NFR-006

### Validation

- [ ] T159 Run all frontend and backend checks, walk quickstart scenarios 1 to 11 and 13 to 16 in a browser, and run the `speckit-docs-update` skill on `README.md` and `docs/features/` (AC-15, SC-001, SC-012)

**Checkpoint**: all seven stories usable in the app.

---

## Phase 8: Quality

- [ ] T160 [P] Review pytest coverage against the table in `docs/quality/testing.md` and add missing unit tests in `backend/tests/`
- [ ] T161 [P] Review Vitest component coverage against `docs/quality/testing.md` and add missing tests in `frontend/tests/`
- [ ] T162 Tune chunk size and `EVIDENCE_MIN_SCORE` on half the questions and report on the other half in `backend/evals/reports/` (AC-09, SC-006, SC-008)
- [ ] T163 [OWNER] Judge answer correctness against the source in `backend/evals/reports/` (SC-007). Use the rubric in `docs/quality/evaluation.md`
- [ ] T164 Compare Opus 5.5, Sonnet 5.5 and Haiku 5.5 and record the result in `docs/decisions/0001-llm-provider-and-model.md` (SC-003)
- [ ] T165 Validate citations across the evaluation run: every selectable and saved current citation resolves; record in `backend/evals/reports/` (SC-004, AC-12)
- [ ] T166 Run the security pass (unsafe archives, planted secrets in views, answers, logs and outbound requests, injection, hostile markdown, foreign origin) and record it in `docs/operations/security.md` (AC-03, AC-04, AC-13, AC-18)
- [ ] T167 [P] Run `pip-audit` on the exported lock file and `npm audit`, fix critical and high findings, record the rest in `README.md` (NFR-004)
- [ ] T168 Run Ruff lint and format check and strict Pyright in `backend/` with no unexplained ignores
- [ ] T169 [P] Run ESLint, Prettier check and TypeScript check in `frontend/`
- [ ] T170 Validate the production build and containers from a clean checkout with no cached data using `compose.yaml` (NFR-010)
- [ ] T171 Check capacity with 10 repositories including one at the file limit and record timings in `docs/quality/evaluation.md` (NFR-002, NFR-001)

### Validation

- [ ] T172 Run every check with output shown, all quickstart scenarios, log trace and success criteria report, and run the `speckit-docs-update` skill on `README.md` and `docs/features/` (SC-001 to SC-012)

### Deferred: not executable

Constitution 2.0.1 defers these; the owner kept that decision on 2026-12-01. They have no
checkboxes so `/speckit-implement` and `/speckit-converge` do not treat them as work.
Starting one needs a constitution amendment, then a task with a checkbox.

- D01 Integration: ZIP upload to ready (US1) in `backend/tests/integration/test_ingest.py`
- D02 Integration: question to saved cited answer (US2) in `backend/tests/integration/test_ask.py`
- D03 Integration: re-index success and failure, delete, isolation, restart (US6, US7) in `backend/tests/integration/test_lifecycle.py`
- D04 End to end with Playwright: add fixture ZIP, ask, follow a citation (US1, US2) in `frontend/e2e/ask.spec.ts`
- D05 End to end with Playwright: re-index and delete (US7) in `frontend/e2e/lifecycle.spec.ts`

---

## Phase 9: Documentation and delivery

- [ ] T173 [P] Verify navigation, diagrams in the Material theme and the strict build in `mkdocs.yml`
- [ ] T174 [P] Update the high-level design, stages and every low-level design to match the code in `docs/architecture/`
- [ ] T175 [P] Update retrieval, prompts, guardrails and measured quality in `docs/architecture/retrieval-and-answers.md` and `docs/quality/evaluation.md`
- [ ] T176 [P] Update decision records with measured results and any changed choice in `docs/decisions/`
- [ ] T177 [P] Reconcile endpoints and schemas with the generated OpenAPI document in `docs/reference/api.md`, `docs/reference/data-model.md` and `docs/reference/configuration.md`
- [ ] T178 Write setup, run, test and backup instructions, verified on a clean machine, in `docs/operations/running.md` and `README.md` (brief item a, NFR-012)
- [ ] T179 [P] List facts and open questions on production, scaling and cloud deployment, without answering for the owner, in `docs/operations/productionisation.md` and add it to `mkdocs.yml`
- [ ] T180 [OWNER] Write brief items b to h in `README.md` in your own words, including productionisation (item c)
- [ ] T181 Update summary, status, limits, skipped work and notes in `README.md` (item i is the owner's check)
- [ ] T182 [P] Capture screenshots of each screen into `docs/assets/screenshots/` and link them from `README.md`
- [ ] T183 [OWNER] Record a short demo video if time permits and link it from `README.md`

### Validation

- [ ] T184 Check every item a to i in `assignment.md` is covered, run all checks and `mkdocs build --strict`, and report anything incomplete in `README.md`
- [ ] T185 [OWNER] Review the final submission in `README.md`, then approve commit and push

---

## Dependencies and execution order

```mermaid
flowchart LR
  P1[1 Foundation] --> P2[2 Repositories] --> P3[3 Ingestion] --> P4[4 Code intelligence] --> P5[5 Indexing] --> P6[6 Answers] --> P7[7 Frontend] --> P8[8 Quality] --> P9[9 Delivery]
```

- Phases run in order. Within a phase: tests, then models and storage, then services, then
  routes, then interface, then validation.
- Migrations are numbered in phase order and run in that order.
- Phase 7 tasks for US3, US4 and US5 need only Phase 5; they may start before Phase 6.

### Story completion

| Story | Priority | Finished by phases | Needs | Independent test | Acceptance |
| --- | --- | --- | --- | --- | --- |
| US1 Add and index | P1 | 2, 3, 5, overview and dashboard | Foundation | Add a repository and a ZIP; unsafe archive rejected | AC-01 to AC-08 |
| US2 Ask | P1 | 6, chat tasks in 7 | US1 | Fixed question set with citations checked | AC-09 to AC-14, AC-20 to AC-23 |
| US3 Explore files | P2 | 4, 5, 7 | US1 | Browse to a file and jump to a symbol | AC-06, AC-15 |
| US4 API explorer | P2 | 4, 5, 7 | US1 | Compare with known endpoints | AC-07, AC-15 |
| US5 Dependencies | P3 | 4, 5, 7 | US1 | Compare with known manifests and imports | AC-07, AC-15 |
| US6 Conversations | P2 | 6, 7 | US2 | Restart and reopen | AC-16 |
| US7 Re-index and delete | P2 | 2, 5, 7 | US1 | Change, re-index, fail, delete | AC-17 |

## Parallel examples

| Where | Run together |
| --- | --- |
| Phase 1 | Backend tooling, frontend scaffold, test setup |
| Phase 3 | The seven test files; then language detection and redaction |
| Phase 4 | Python and TypeScript parsers; then endpoint and manifest extractors |
| Phase 5 | Vector and keyword storage; then endpoint and dependency routes |
| Phase 6 | The twelve test files; then keyword and vector retrieval |
| Phase 7 | Explorer, API explorer and dependency screens |

## Implementation strategy

1. **Smallest useful release (US1 and US2)**: Phases 1 to 6, then in Phase 7 the type
   generation, code view, event reader, chat, markdown, source panel and trace tasks.
   Stop and validate before the rest. Phase 4 endpoint and dependency tasks (labelled US4,
   US5) may be postponed if time is short.
2. Then US3, US6 and US7; then US4; then US5, following the spec's cut order.
3. Phases 8 and 9 apply to whatever was delivered. Anything cut is recorded in the README.

## Notes

- Commit only when the owner asks.
- Mark a task `[X]` only after its checks pass.
- The `speckit-docs-update` skill also runs as a hook after `/speckit-implement`.
