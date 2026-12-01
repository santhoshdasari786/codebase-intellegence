# NewPage Interview Assignment Constitution

## Core Principles

### I. Engineering Philosophy

- Software MUST be maintainable, secure, production-ready and able to scale.
- The simplest solution that meets the approved specification MUST be preferred. When
  any rule below pulls toward more complexity, this one decides.
- Every architectural decision MUST have a stated business or technical reason.
- Code MUST follow SOLID, DRY, KISS and separation of concerns.
- Premature optimization and overengineering MUST be avoided.

Rationale: the brief values a solid basic solution far above a complex one.

### II. Architecture and Design

- Clean Architecture and Domain-Driven Design SHOULD be applied where they solve a real
  problem in this application, and not otherwise.
- Domain, application, infrastructure and presentation concerns MUST have clear boundaries.
- Business logic MUST NOT depend on infrastructure implementations. Dependency inversion
  and dependency injection MUST be used at those boundaries.
- LLM, embedding and vector store clients MUST sit behind interfaces that tests can replace.
- Modules MUST have clear responsibilities and explicit contracts, with no circular
  dependencies.
- A design pattern MUST be used only when it solves an actual problem.

Rationale: clear boundaries keep the code testable and let model or store choices change.

### III. Coding Standards

- The backend MUST be written in Python and the frontend in TypeScript.
- Pyright and the TypeScript compiler MUST both run in strict mode.
- TypeScript MUST NOT use `any`. Python `Any` and `# type: ignore` MUST carry a comment
  saying why.
- Pydantic models MUST define every request, response, configuration and structured LLM
  output. Untyped dictionaries MUST NOT cross module boundaries.
- Naming MUST be consistent. Functions MUST be small and focused.
- Business logic MUST NOT be duplicated. Immutable data SHOULD be preferred where practical.
- Errors MUST be handled explicitly.
- Production-ready features MUST NOT contain TODOs or placeholder implementations.

Rationale: strict types and explicit errors catch faults before they reach a user.

### IV. Frontend Standards

- React components MUST be function components that are reusable and composable.
- UI components MUST be separated from business logic.
- State MUST be managed with the pattern that fits its scope, starting with the simplest.
- The UI MUST be responsive, follow WCAG guidelines and a consistent set of design
  conventions, and be styled with Tailwind utilities.
- Loading, empty, error and success states MUST be handled.
- Unnecessary re-renders and expensive computations MUST be avoided.
- API types MUST mirror the backend schema and SHOULD be generated from OpenAPI.
- Layouts MUST be checked in a real browser.

Rationale: the brief grades UI and UX, which tests alone cannot judge.

### V. Backend Standards

- Services MUST be modular. Route handlers MUST stay thin and services focused.
- Every incoming request MUST be validated.
- Exceptions MUST be handled centrally.
- API contracts MUST be explicit and use dedicated data transfer models.
- Configuration MUST come from environment variables.
- Collection endpoints that can grow without a fixed bound MUST paginate.
- Operations that must be atomic MUST use transactions.
- Public APIs that have been released MUST stay backward compatible.

Rationale: predictable contracts and error handling make the API safe to build against.

### VI. Database Standards

This principle applies only if a relational database is introduced.

- The schema MUST follow normalization principles, with explicit constraints and indexes.
- Schema changes MUST be made through explicit migrations.
- N+1 query problems MUST be avoided. Query performance and scale MUST be considered.
- Transactions MUST be used where consistency is required.
- Database entities MUST NOT be exposed directly through APIs.

Rationale: these rules must hold from the first table of the chosen database.

### VII. Security Standards

- The OWASP Top 10 recommendations MUST be followed.
- Credentials, tokens and secrets MUST NOT be hardcoded or committed.
- Untrusted input, including uploaded documents and user prompts, MUST be validated and
  sanitized.
- Dependencies MUST be scanned for known vulnerabilities.
- Documents containing personal data MUST NOT be committed.
- Sensitive data MUST be protected in transit, and at rest wherever it is stored.
- Where the design has users or protected resources, authentication, authorization and
  least privilege MUST be applied at the right boundaries.

Rationale: the application handles uploaded content that cannot be trusted.

### VIII. Testing and Quality

- A failing test MUST be written first for new behaviour and bug fixes.
- Every business-critical feature and all business logic MUST have automated unit tests.
- Tests MUST cover positive, negative, error, edge and guardrail cases.
- External dependencies MUST be faked or mocked. Unit tests MUST NOT make network calls
  or real LLM calls.
- Existing tests MUST NOT be weakened to get a passing build.
- All tests MUST pass before a feature is complete.
- Integration tests for module boundaries and end-to-end tests for critical user journeys
  are deferred. The deferral MUST be recorded in the README.
- Retrieval and generation quality MUST be evaluated separately from unit tests.

Rationale: fast, repeatable tests come first; wider coverage is added by amendment.

### IX. Observability and Reliability

- Logs MUST be structured and detailed enough to trace a question through retrieval to
  the answer.
- Errors MUST carry meaningful context without exposing secrets.
- The service MUST provide health checks, shut down gracefully and release resources.
- Retries, where used, MUST have limits.
- Metrics and distributed tracing SHOULD be supported where they help operate the app.
- Operations that can be repeated by a client or a retry MUST be idempotent where a
  repeat would cause harm.

Rationale: a wrong answer can only be fixed if its path can be reconstructed.

### X. Documentation and Delivery

- Technical documentation MUST live in `docs/` and build with MkDocs.
- Significant architectural decisions MUST be recorded as ADRs in `docs/decisions/`.
- API documentation, configuration and environment variables MUST be documented.
- README setup instructions and notes MUST stay current.
- Every feature MUST include implementation and testing notes.
- Documentation MUST change when architecture or behaviour changes.
- README notes MUST be in plain language and record only what happened or what the owner
  said. Sections marked "Owner to write" MUST be left to the owner.

Rationale: reviewers judge the reasoning as much as the code.

## Technology and Quality Constraints

The current stack is Python 3.11+, FastAPI, Pydantic v2, uv and Pyright for the backend,
and React, TypeScript and Tailwind for the frontend. The LLM, embedding model, vector
store and orchestration choices are the accepted records in `docs/decisions/`, and any
change to them MUST be recorded as an ADR.

Backend checks are Ruff, Pyright and pytest. Frontend checks are ESLint, Prettier,
TypeScript, Vitest and a production build.

Source and tests MUST stay in separate directories. The submitted application MUST run in
containers.

A conditional rule applies once the design has the thing it governs. If the application
has that thing and the rule is skipped, the README MUST say so.

## Development Workflow and Definition of Done

Every feature MUST start from an approved specification. The owner chooses the assignment
option and provides requirements before implementation begins. Agents MUST relay gaps and
questions without answering them for the owner.

Features proceed through: constitution, specify, clarify, plan, checklist, tasks, analyze,
implement, converge and verification. A requirement change MUST update the specification
before the plan, tasks and code.

Owner approval is required after the constitution, clarify, plan and analyze steps, and
after verification.

A feature is complete only when:

- Requirements and acceptance criteria are satisfied.
- Architecture and coding standards are followed.
- Security implications are addressed.
- Unit tests are implemented and passing.
- Linting, formatting and type checks pass, with output shown.
- No critical or high-severity issues are introduced.
- The feature has been exercised in the running app.
- The implementation has been reviewed against its specification.
- Documentation, `.env.example` and README notes are updated.
- `mkdocs build --strict` passes.

## Governance

This constitution supersedes agent-specific practices. `AGENTS.md` is the shared
operational rulebook and MUST NOT contradict it.

Amendments require a stated reason, owner approval and a consistent update to `AGENTS.md`
and `README.md` where relevant, in the same change.

Versions follow semantic versioning: MAJOR for removing or redefining a principle, MINOR
for adding or materially expanding one, PATCH for wording and clarifications.

Compliance MUST be checked at the plan, analyze and verification steps. Any exception MUST
be justified in writing in the feature's plan.

**Version**: 2.0.1 | **Ratified**: 2026-11-30 | **Last Amended**: 2026-12-01
