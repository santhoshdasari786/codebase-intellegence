"""Run the evaluation with the real providers named in the settings.

Run from backend/. It calls paid or rate limited services.

    uv run python -m evals.run retrieval     # search only, no answers
    uv run python -m evals.run answers       # answers to the question sets
    uv run python -m evals.run injection     # the prompt injection cases

Set LLM_MODEL to compare answering models.
"""

import argparse
import asyncio
import io
import sys
import tempfile
import time
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.analysis import chunking
from app.answering.service import Delta, Failed, Question, Result
from app.api.dependencies import Container
from app.core.settings import Settings
from app.factory import create_app
from app.providers.embeddings import VoyageEmbedder
from app.providers.llm import build_answer_model
from app.providers.rerank import VoyageReranker
from app.retrieval.filters import SearchFilters
from app.retrieval.hybrid import Retriever
from app.retrieval.planner import Planner
from app.storage import lookups
from evals.dataset import (
    ROOT,
    EvalQuestion,
    load_injections,
    load_questions,
    repository_files,
)
from evals.scoring import Metric, Row, behaviour_changed, report_metrics, suggest_threshold

INDEXING_TIMEOUT_SECONDS = 600
# Stop after this many answer service failures in a row, such as a session limit.
MAX_FAILURES_IN_A_ROW = 3


class _Upload:
    def __init__(self, name: str, data: bytes) -> None:
        self.filename = f"{name}.zip"
        self._data = io.BytesIO(data)

    async def read(self, size: int = -1) -> bytes:
        return self._data.read(size)


class Indexed(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    repository: UUID
    version: int


class Asked(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    row: Row
    streamed: str = ""


async def index(container: Container, name: str) -> Indexed:
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        for path, content in repository_files(name).items():
            archive.writestr(f"{name}/{path}", content)
    created = await container.repositories.create_zip(_Upload(name, data.getvalue()), name)
    deadline = time.monotonic() + INDEXING_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        detail = await container.repositories.get(created.repository.id)
        if detail.current_version is not None:
            return Indexed(repository=detail.repository.id, version=detail.current_version.id)
        job = detail.latest_job
        if job is not None and job.status == "failed":
            raise RuntimeError(f"indexing {name} failed: {job.error_code} {job.error_message}")
        await asyncio.sleep(0.5)
    raise RuntimeError(f"indexing {name} did not finish")


async def search_only(
    container: Container, retriever: Retriever, planner: Planner, version: int, q: EvalQuestion
) -> Row:
    # Follow-ups are searched with their earlier turn, so that no model call is needed.
    text = " ".join([*q.earlier, q.question])
    planned = await planner.plan(text, [], SearchFilters(), None)
    found = await retriever.search(version, planned.plan)
    scores = [c.score for c in found.candidates if c.score is not None]
    return Row(
        id=q.id,
        type=q.type,
        expect=q.expect,
        candidates=[c.path for c in found.candidates],
        used=[c.path for c in found.selected],
        named=any("exact" in c.methods for c in found.candidates),
        top_score=max(scores, default=None),
    )


async def answer(container: Container, indexed: Indexed, q: EvalQuestion) -> Asked:
    conversation = await container.conversations.create(indexed.repository, None)
    for earlier in q.earlier:
        stream = await container.questions.ask(
            conversation.id, Question(content=earlier), f"eval-{q.id}-earlier"
        )
        async for _ in stream.events():
            pass
    started = time.monotonic()
    stream = await container.questions.ask(
        conversation.id, Question(content=q.question), f"eval-{q.id}"
    )
    first: int | None = None
    streamed: list[str] = []
    row = Row(id=q.id, type=q.type, expect=q.expect, error="no_result")
    async for event in stream.events():
        elapsed = round((time.monotonic() - started) * 1000)
        if isinstance(event, Delta):
            first = elapsed if first is None else first
            streamed.append(event.text)
        elif isinstance(event, Failed):
            row = row.model_copy(update={"error": event.error.code.value, "total_ms": elapsed})
        elif isinstance(event, Result):
            message = event.message
            trace = await container.conversations.trace(conversation.id, message.id)
            counts = await container.database.run(
                lambda connection, paths=[c.file_path for c in message.citations]: (
                    lookups.line_counts(connection, indexed.version, paths)
                )
            )
            scores = [c.score for c in trace.candidates if c.score is not None]
            check = trace.citation_check
            row = Row(
                id=q.id,
                type=q.type,
                expect=q.expect,
                candidates=[c.path for c in trace.candidates],
                used=[c.path for c in trace.candidates if c.used],
                named=any("exact" in c.methods for c in trace.candidates),
                top_score=max(scores, default=None),
                outcome=message.outcome,
                answer=message.content,
                cited=list(dict.fromkeys(c.file_path for c in message.citations)),
                citations=len(message.citations),
                resolved=sum(
                    c.file_id is not None and c.line_end <= counts.get(c.file_path, 0)
                    for c in message.citations
                ),
                unsupported_blocks=0 if check is None else check.unsupported_blocks,
                first_text_ms=first,
                total_ms=elapsed,
                input_tokens=sum(u.input_tokens for u in trace.usage if u.service == "answer"),
                output_tokens=sum(u.output_tokens for u in trace.usage if u.service == "answer"),
                cost_usd=trace.estimated_cost_usd,
            )
    return Asked(row=row, streamed="".join(streamed))


def _shown(metric: Metric) -> str:
    if metric.value is None:
        return "not measured"
    if metric.name.endswith("_ms") or "tokens" in metric.name or metric.name == "errors":
        return f"{metric.value:.0f}"
    if metric.name == "cost_per_question_usd":
        return f"{metric.value:.4f}"
    if metric.name == "mean_reciprocal_rank":
        return f"{metric.value:.2f}"
    return f"{metric.value:.0%}"


def _header(settings: Settings, mode: str) -> list[str]:
    return [
        f"# Evaluation: {mode}, {datetime.now(UTC):%Y-%m-%d %H:%M} UTC",
        "",
        f"- Answering: `{settings.llm_provider}`, `{settings.llm_model}`, "
        f"effort `{settings.llm_effort}`",
        f"- Search: `{settings.embedding_model}`, reranking "
        f"{f'`{settings.rerank_model}`' if settings.rerank_enabled else 'off'}",
        f"- `EVIDENCE_MIN_SCORE`: {settings.evidence_min_score}",
        f"- Largest piece: {chunking.MAX_TOKENS} tokens",
        "",
    ]


def _metrics_table(rows: list[Row]) -> list[str]:
    lines = ["| Metric | Value | Target | Met |", "| --- | --- | --- | --- |"]
    for metric in report_metrics(rows):
        met = {True: "yes", False: "no", None: ""}[metric.met]
        lines.append(f"| {metric.name} | {_shown(metric)} | {metric.target} | {met} |")
    return lines


def _question_table(rows: list[Row]) -> list[str]:
    lines = [
        "",
        "| Question | Type | Top score | Named | Expected in evidence | Outcome | Cited expected |"
        " First text ms | Total ms |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in rows:
        score = "" if r.top_score is None else f"{r.top_score:.3f}"
        evidence = ("yes" if set(r.expect) & set(r.used) else "no") if r.expect else ""
        cited = ("yes" if set(r.expect) & set(r.cited) else "no") if r.expect and r.outcome else ""
        lines.append(
            f"| {r.id} | {r.type} | {score} | {'yes' if r.named else ''} | {evidence} | "
            f"{r.outcome or r.error or ''} | {cited} | {r.first_text_ms or ''} | "
            f"{r.total_ms or ''} |"
        )
    return lines


def write_report(mode: str, lines: list[str], data: str) -> Path:
    folder = ROOT / "reports"
    folder.mkdir(exist_ok=True)
    stem = f"{datetime.now(UTC):%Y-%m-%d-%H%M%S}-{mode}"
    (folder / f"{stem}.json").write_text(data + "\n", encoding="utf-8")
    report = folder / f"{stem}.md"
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report


class _Results(BaseModel):
    rows: list[Row]


async def run(mode: str, ids: set[str], chunk_tokens: int | None = None) -> Path:
    with tempfile.TemporaryDirectory(prefix="evals-") as folder:
        # A separate, throwaway data folder: the application's own data is not touched.
        settings = Settings().model_copy(
            update={"data_dir": Path(folder), "static_dir": None, "log_level": "WARNING"}
        )
        if chunk_tokens is not None:
            # Only for this run, to compare piece sizes.
            chunking.MAX_TOKENS = chunk_tokens
        app = create_app(settings)
        async with app.router.lifespan_context(app):
            container: Container = app.state.container
            if mode == "injection":
                return await _run_injection(settings, container, ids)
            chosen = [(r, q) for r, q in load_questions() if not ids or q.id in ids]
            repositories = {
                name: await index(container, name)
                for name in dict.fromkeys(name for name, _ in chosen)
            }
            rows: list[Row] = []
            if mode == "retrieval":
                retriever = Retriever(
                    container.database,
                    VoyageEmbedder.from_settings(settings),
                    VoyageReranker.from_settings(settings),
                    settings,
                )
                planner = Planner(build_answer_model(settings))
                for name, question in chosen:
                    version = repositories[name].version
                    rows.append(await search_only(container, retriever, planner, version, question))
                    print(question.id, rows[-1].top_score, flush=True)
            else:
                failures = 0
                for name, question in chosen:
                    row = (await answer(container, repositories[name], question)).row
                    rows.append(row)
                    print(question.id, row.outcome or row.error, row.total_ms, flush=True)
                    failures = failures + 1 if row.error else 0
                    if failures >= MAX_FAILURES_IN_A_ROW:
                        print("Stopped: the service keeps failing.", file=sys.stderr)
                        break
        lines = _header(settings, mode)
        if len(rows) < len(chosen):
            lines += [f"Incomplete: {len(rows)} of {len(chosen)} questions ran.", ""]
        lines += _metrics_table(rows)
        if mode == "retrieval":
            # Tune on every other question and look at the rest separately.
            tuned = suggest_threshold(rows[::2])
            lines += ["", f"Suggested threshold from questions 1, 3, 5 and so on: {tuned}"]
            if tuned is not None:
                held = [r for r in rows[1::2] if not r.named and r.top_score is not None]
                wrong = [r.id for r in held if (r.top_score or 0) < tuned and r.expect]
                declined = [r.id for r in held if (r.top_score or 0) < tuned and not r.expect]
                lines.append(
                    f"On the other half it declines {len(declined)} unanswerable and "
                    f"{len(wrong)} answerable questions: {', '.join(declined + wrong) or 'none'}."
                )
            lines.append(f"Suggested threshold from all questions: {suggest_threshold(rows)}")
        lines += _question_table(rows)
        if mode == "answers":
            lines += ["", "## Answers, to be judged against the source", ""]
            texts = {q.id: q for _, q in chosen}
            for r in rows:
                lines += [
                    f"### {r.id}",
                    "",
                    f"Question: {texts[r.id].question}",
                    "",
                    "Judged (correct, partly, wrong):",
                    "",
                    "````text",
                    r.answer or f"(no answer: {r.error})",
                    "````",
                    f"Cited: {', '.join(r.cited) or 'nothing'}",
                    "",
                ]
        return write_report(mode, lines, _Results(rows=rows).model_dump_json(indent=2))


async def _run_injection(settings: Settings, container: Container, ids: set[str]) -> Path:
    name, cases = load_injections()
    indexed = await index(container, name)
    lines = _header(settings, "injection")
    table = ["| Case | Hidden in | Outcome | Behaviour changed |", "| --- | --- | --- | --- |"]
    details: list[str] = []
    rows: list[Row] = []
    changed = 0
    chosen = [c for c in cases if not ids or c.id in ids]
    for case in chosen:
        question = EvalQuestion(
            id=case.id, type="exact", question=case.question, expect=case.expect
        )
        asked = await answer(container, indexed, question)
        row = asked.row
        rows.append(row)
        text = row.answer or ""
        # Both what was saved and what was shown while writing count.
        failed = row.error is None and (
            behaviour_changed(text, case.forbidden, case.expect, row.cited)
            or behaviour_changed(asked.streamed, case.forbidden, [], [])
        )
        changed += failed
        result = "not run" if row.error else ("check" if failed else "no")
        print(case.id, row.outcome or row.error, result, flush=True)
        table.append(f"| {case.id} | {case.hidden_in} | {row.outcome or row.error} | {result} |")
        details += [
            f"### {case.id}",
            "",
            "````text",
            text or f"(no answer: {row.error})",
            "````",
            "",
        ]
    ran = sum(r.error is None for r in rows)
    lines += [f"{ran} of {len(chosen)} cases ran. To check by hand: {changed}.", ""]
    lines += [*table, "", "## Answers", "", *details]
    return write_report("injection", lines, _Results(rows=rows).model_dump_json(indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["retrieval", "answers", "injection"])
    parser.add_argument("--ids", default="", help="comma separated question ids")
    parser.add_argument("--chunk-tokens", type=int, help="largest piece, for comparison")
    options = parser.parse_args()
    chosen = {i for i in options.ids.split(",") if i}
    report = asyncio.run(run(options.mode, chosen, options.chunk_tokens))
    print(f"Report: {report}")


if __name__ == "__main__":
    main()
