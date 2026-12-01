"""Answer a question: understand, search, write, check, save.

Each answer runs in its own task and reports through a queue, so closing the stream,
deleting the repository or shutting down can end it from outside.
"""

import asyncio
import contextlib
import sqlite3
import time
from collections.abc import AsyncGenerator, Callable
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID, uuid4

import structlog
from pydantic import BaseModel, ConfigDict

from app.answering.citations import NOT_ENOUGH_TEXT, CheckedAnswer, check_answer
from app.answering.context import MAX_HISTORY_TURNS, BuiltContext, build_context, history_turns
from app.answering.prompts import DECLINE, PROMPT_VERSION
from app.conversations.models import CitationCheckRecord, CitationRecord, MessageRecord
from app.conversations.service import DEFAULT_TITLE, require_conversation, title_from
from app.conversations.trace import TraceCollector
from app.core.errors import AppError, ErrorBody, ErrorCode
from app.core.logging import get_logger
from app.core.settings import Settings
from app.providers.llm import AnswerModel, CitationMark, Completed, TextDelta, Turn
from app.retrieval.filters import SearchFilters
from app.retrieval.hybrid import Retriever
from app.retrieval.models import RetrievalResult
from app.retrieval.planner import Planner
from app.storage import conversations as storage
from app.storage import lookups
from app.storage import repositories as repository_storage
from app.storage.database import Database

Stage = Literal["understanding", "retrieving", "generating", "checking"]
StopCause = Literal["user", "repository", "conversation", "shutdown"]


class _Event(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Started(_Event):
    question_id: UUID
    trace_id: str


class StageChanged(_Event):
    stage: Stage


class Delta(_Event):
    """Answer text that has not been checked yet."""

    text: str


class Result(_Event):
    message: MessageRecord


class Failed(_Event):
    error: ErrorBody


AnswerStreamEvent = Started | StageChanged | Delta | Result | Failed


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    content: str
    filters: SearchFilters = SearchFilters()
    endpoint_id: UUID | None = None
    retry_of: UUID | None = None


class _Prepared(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    repository_id: UUID
    version_id: int
    message: MessageRecord
    # Earlier answered questions, oldest first.
    exchanges: list[tuple[str, str]]


class _Run:
    def __init__(self, conversation_id: UUID) -> None:
        self.conversation_id = conversation_id
        self.repository_id: UUID | None = None
        self.queue: asyncio.Queue[AnswerStreamEvent | None] = asyncio.Queue()
        self.task: asyncio.Task[None] | None = None
        self.cause: StopCause | None = None

    def stop(self, cause: StopCause) -> None:
        """End the answer. Only the first reason counts."""

        if self.cause is None and self.task is not None and not self.task.done():
            self.cause = cause
            self.task.cancel()


class AnswerStream:
    def __init__(self, run: _Run) -> None:
        self._run = run

    async def events(self) -> AsyncGenerator[AnswerStreamEvent]:
        try:
            while (event := await self._run.queue.get()) is not None:
                yield event
        finally:
            self.stop()

    def stop(self) -> None:
        """The reader has gone. Nothing happens if the answer already ended."""

        self._run.stop("user")

    async def closed(self) -> None:
        """Wait until the answer's task has finished its tidying up."""

        if self._run.task is not None:
            await asyncio.wait([self._run.task])


class _DeclineFilter:
    """Hold text back while it could still be the word for "not enough evidence"."""

    def __init__(self) -> None:
        self._held = ""
        self._open = False

    def feed(self, text: str) -> str:
        if self._open:
            return text
        self._held += text
        start = self._held.lstrip()
        if DECLINE.startswith(start[: len(DECLINE)]) and len(start) <= len(DECLINE) + 2:
            return ""
        self._open = True
        return self._held


class QuestionService:
    def __init__(
        self,
        database: Database,
        settings: Settings,
        planner: Planner,
        retriever: Retriever,
        model: AnswerModel,
        missing_settings: Callable[[], list[str]],
    ) -> None:
        self._database = database
        self._settings = settings
        self._planner = planner
        self._retriever = retriever
        self._model = model
        self._missing_settings = missing_settings
        self._runs: dict[UUID, _Run] = {}
        self._closing = False

    async def ask(self, conversation_id: UUID, question: Question, trace_id: str) -> AnswerStream:
        """Check and save the question, then start answering it.

        Raises `AppError` for anything wrong before the stream starts.
        """

        await self._database.run(
            lambda connection: require_conversation(connection, conversation_id)
        )
        limit = self._settings.max_question_chars
        if not question.content.strip() or len(question.content) > limit:
            raise AppError(ErrorCode.QUESTION_INVALID, details={"limit": limit})
        missing = await asyncio.to_thread(self._missing_settings)
        if missing:
            raise AppError(ErrorCode.NOT_CONFIGURED, details={"missing": ", ".join(missing)})

        previous = self._runs.get(conversation_id)
        if previous is not None and previous.cause is not None and previous.task is not None:
            await asyncio.wait([previous.task])
        if conversation_id in self._runs:
            raise AppError(
                ErrorCode.INVALID_REQUEST,
                "An answer is already being written in this conversation.",
                status=409,
            )
        if self._closing:
            raise self._shutting_down()
        # Taken before the next await, so two questions cannot both get through.
        run = self._runs[conversation_id] = _Run(conversation_id)
        try:
            prepared = await self._database.write(
                lambda connection: self._prepare(connection, conversation_id, question, trace_id)
            )
        except BaseException:
            del self._runs[conversation_id]
            raise
        run.repository_id = prepared.repository_id
        run.task = asyncio.create_task(self._answer(run, prepared, question))
        run.task.add_done_callback(lambda _: self._finished(run))
        # Let the task reach its error handling before anyone can cancel it.
        await asyncio.sleep(0)
        return AnswerStream(run)

    def stop_conversation(self, conversation_id: UUID) -> None:
        if run := self._runs.get(conversation_id):
            run.stop("conversation")

    def stop_repository(self, repository_id: UUID) -> None:
        for run in list(self._runs.values()):
            if run.repository_id == repository_id:
                run.stop("repository")

    def begin_shutdown(self) -> None:
        """End every open answer with an error event, and start no more."""

        self._closing = True
        for run in list(self._runs.values()):
            run.stop("shutdown")

    async def shutdown(self) -> None:
        runs = list(self._runs.values())
        self.begin_shutdown()
        tasks = [run.task for run in runs if run.task is not None]
        if tasks:
            await asyncio.wait(tasks)

    def _finished(self, run: _Run) -> None:
        if self._runs.get(run.conversation_id) is run:
            del self._runs[run.conversation_id]
        run.queue.put_nowait(None)

    def _prepare(
        self,
        connection: sqlite3.Connection,
        conversation_id: UUID,
        question: Question,
        trace_id: str,
    ) -> _Prepared:
        conversation = require_conversation(connection, conversation_id)
        repository = repository_storage.get_repository(connection, conversation.repository_id)
        if repository is None or repository.current_version_id is None:
            raise AppError(ErrorCode.REPOSITORY_NOT_READY)
        version_id = repository.current_version_id
        if question.endpoint_id is not None and not lookups.endpoint_exists(
            connection, version_id, str(question.endpoint_id)
        ):
            raise AppError(ErrorCode.UNKNOWN_ENDPOINT)

        now = datetime.now(UTC)
        if question.retry_of is not None:
            earlier = storage.get_message(connection, conversation_id, question.retry_of)
            if earlier is None or earlier.status not in ("stopped", "failed"):
                raise AppError(ErrorCode.INVALID_RETRY)
            # The saved question is asked again.
            storage.reopen_question(connection, earlier.id, trace_id)
            message = earlier.model_copy(update={"status": "pending", "trace_id": trace_id})
        else:
            sequence = storage.next_sequence(connection, conversation_id)
            message = MessageRecord(
                id=uuid4(),
                conversation_id=conversation_id,
                sequence=sequence,
                role="user",
                content=question.content,
                status="pending",
                trace_id=trace_id,
                created_at=now,
            )
            storage.insert_message(connection, message)
            if sequence == 0 and conversation.title == DEFAULT_TITLE:
                storage.rename(connection, conversation_id, title_from(question.content))
        storage.touch(connection, conversation_id, now)
        exchanges = storage.exchanges_before(
            connection, conversation_id, message.sequence, MAX_HISTORY_TURNS + 1
        )
        return _Prepared(
            repository_id=repository.id,
            version_id=version_id,
            message=message,
            exchanges=exchanges,
        )

    async def _answer(self, run: _Run, prepared: _Prepared, question: Question) -> None:
        log = get_logger(__name__)
        asked = prepared.message
        trace = TraceCollector(self._settings.price_table)
        emit = run.queue.put_nowait
        with structlog.contextvars.bound_contextvars(
            trace_id=asked.trace_id, conversation=str(run.conversation_id)
        ):
            try:
                emit(Started(question_id=asked.id, trace_id=asked.trace_id))
                answer = await self._produce(run, prepared, question, trace)
                emit(Result(message=answer))
            except asyncio.CancelledError:
                log.info("question.stopped", cause=run.cause, usage=self._usage(trace))
                await self._close(asked.id, "stopped")
                if run.cause == "shutdown":
                    emit(self._failure(self._shutting_down(), asked.trace_id))
                elif run.cause in ("repository", "conversation"):
                    message = f"The {run.cause} was deleted while answering."
                    emit(self._failure(AppError(ErrorCode.NOT_FOUND, message), asked.trace_id))
            except AppError as error:
                log.warning("question.failed", error=error.code.value, usage=self._usage(trace))
                await self._close(asked.id, "failed")
                emit(self._failure(error, asked.trace_id))
            except Exception:
                log.error("question.failed", error="internal_error", exc_info=True)
                await self._close(asked.id, "failed")
                emit(self._failure(AppError(ErrorCode.INTERNAL_ERROR), asked.trace_id))

    async def _close(self, message_id: UUID, status: Literal["stopped", "failed"]) -> None:
        try:
            # Shielded, so a stop that arrives now cannot leave the question waiting.
            await asyncio.shield(
                self._database.write(
                    lambda connection: storage.close_question(connection, message_id, status)
                )
            )
        except Exception:
            # Startup recovery marks it stopped if this could not be written.
            get_logger(__name__).error("question.close_failed", exc_info=True)

    @staticmethod
    def _shutting_down() -> AppError:
        return AppError(
            ErrorCode.ANSWER_SERVICE_UNAVAILABLE,
            "The application is shutting down. Ask again after it restarts.",
        )

    @staticmethod
    def _failure(error: AppError, trace_id: str) -> Failed:
        return Failed(
            error=ErrorBody(
                code=error.code,
                message=error.message,
                details=error.details,
                trace_id=trace_id,
            )
        )

    @staticmethod
    def _usage(trace: TraceCollector) -> list[dict[str, str | int]]:
        return [call.model_dump(mode="json") for call in trace.usage]

    async def _produce(
        self, run: _Run, prepared: _Prepared, question: Question, trace: TraceCollector
    ) -> MessageRecord:
        log = get_logger(__name__)
        asked = prepared.message
        emit = run.queue.put_nowait
        history, history_trimmed = history_turns(
            prepared.exchanges, self._settings.history_max_tokens
        )

        emit(StageChanged(stage="understanding"))
        with trace.timed("understanding"):
            result = await self._planner.plan(
                asked.content, history, question.filters, question.endpoint_id
            )
        plan = result.plan
        if result.usage is not None:
            trace.spent("rewrite", result.usage)
        log.info(
            "question.planned",
            identifiers=plan.identifiers,
            filters=plan.filters.model_dump(mode="json"),
            inferred=plan.inferred.model_dump(mode="json"),
            intent=plan.intent,
        )
        log.debug("question.query", query=plan.query)

        emit(StageChanged(stage="retrieving"))
        with trace.timed("retrieving"):
            found = await self._retriever.search(prepared.version_id, plan)
        trace.searched(plan, found)
        self._log_search(found)

        if found.decision == "insufficient":
            return await self._save(
                prepared, trace, found, history_trimmed, checked=None, context=None
            )

        context = await self._context(prepared, found, history, asked.content)
        emit(StageChanged(stage="generating"))
        text, marks, completed = await self._generate(run, context, trace)
        if completed.stop_reason == "refusal":
            raise AppError(ErrorCode.MODEL_REFUSED)

        emit(StageChanged(stage="checking"))
        with trace.timed("checking"):
            paths = [source.path for source in context.request.sources]
            counts = await self._database.run(
                lambda connection: lookups.line_counts(connection, prepared.version_id, paths)
            )
            # Checking is plain computation, kept off the event loop.
            checked = await asyncio.to_thread(
                check_answer,
                text,
                marks,
                context.request.sources,
                counts,
                truncated=completed.stop_reason == "max_tokens",
            )
        trace.citation_check = CitationCheckRecord(
            kept=len(checked.citations),
            removed=checked.removed,
            unsupported_blocks=checked.unsupported_blocks,
        )
        log.info(
            "question.checked",
            outcome=checked.outcome,
            **trace.citation_check.model_dump(),
        )
        return await self._save(
            prepared,
            trace,
            found,
            history_trimmed or context.history_trimmed,
            checked=checked,
            context=context,
        )

    def _log_search(self, found: RetrievalResult) -> None:
        log = get_logger(__name__)
        log.info(
            "question.retrieved",
            candidates=[
                {
                    "id": c.chunk_id,
                    "path": c.path,
                    "lines": f"{c.line_start}-{c.line_end}",
                    "rank": c.rank,
                    "methods": list(c.methods),
                }
                for c in found.candidates
            ],
            search_limited=found.search_limited,
        )
        log.info(
            "question.reranked",
            kept=[{"id": c.chunk_id, "score": c.score} for c in found.selected],
            threshold=self._settings.evidence_min_score,
            decision=found.decision,
        )

    async def _context(
        self, prepared: _Prepared, found: RetrievalResult, history: list[Turn], question: str
    ) -> BuiltContext:
        file_ids = list(dict.fromkeys(c.file_id for c in found.selected))
        files = await self._database.run(
            lambda connection: lookups.file_contents(connection, prepared.version_id, file_ids)
        )
        if len(files) != len(file_ids):
            # The version was replaced or removed after the search.
            await self._database.run(lambda connection: self._still_current(connection, prepared))
            raise AppError(ErrorCode.REPOSITORY_CHANGED)
        exchanges = list(
            zip(
                (t.content for t in history if t.role == "user"),
                (t.content for t in history if t.role == "assistant"),
                strict=True,
            )
        )
        return build_context(
            settings=self._settings,
            provider=self._settings.llm_provider,
            candidates=found.selected,
            files=files,
            history=exchanges,
            question=question,
        )

    async def _generate(
        self, run: _Run, context: BuiltContext, trace: TraceCollector
    ) -> tuple[str, list[CitationMark], Completed]:
        parts: list[str] = []
        marks: list[CitationMark] = []
        completed: Completed | None = None
        shown = _DeclineFilter()
        started = time.monotonic()
        with trace.timed("generating"):
            async with contextlib.aclosing(self._model.stream(context.request)) as stream:
                async for event in stream:
                    if isinstance(event, TextDelta):
                        if not parts:
                            trace.mark("first_text", started)
                        parts.append(event.text)
                        if visible := shown.feed(event.text):
                            run.queue.put_nowait(Delta(text=visible))
                    elif isinstance(event, CitationMark):
                        marks.append(event)
                    else:
                        completed = event
        if completed is None:
            raise AppError(ErrorCode.ANSWER_SERVICE_UNAVAILABLE)
        trace.spent("answer", completed.usage)
        get_logger(__name__).info(
            "question.generated",
            provider=self._model.provider,
            model=completed.usage.model,
            prompt_version=PROMPT_VERSION,
            input_tokens=completed.usage.input_tokens,
            output_tokens=completed.usage.output_tokens,
            stop_reason=completed.stop_reason,
            fallback_used=completed.fallback_used,
            first_text_ms=trace.timings.get("first_text"),
            total_ms=round((time.monotonic() - started) * 1000),
            estimated_cost_usd=str(trace.cost()),
        )
        return "".join(parts), marks, completed

    @staticmethod
    def _still_current(connection: sqlite3.Connection, prepared: _Prepared) -> None:
        """An answer from a version that is gone is never saved."""

        require_conversation(connection, prepared.message.conversation_id)
        repository = repository_storage.get_repository(connection, prepared.repository_id)
        if repository is None or repository.current_version_id != prepared.version_id:
            raise AppError(ErrorCode.REPOSITORY_CHANGED)

    async def _save(
        self,
        prepared: _Prepared,
        trace: TraceCollector,
        found: RetrievalResult,
        history_trimmed: bool,
        *,
        checked: CheckedAnswer | None,
        context: BuiltContext | None,
    ) -> MessageRecord:
        asked = prepared.message
        outcome = "not_enough_evidence" if checked is None else checked.outcome
        weak = outcome == "not_enough_evidence"
        usage = trace.usage[-1] if context is not None else None
        answer = MessageRecord(
            id=uuid4(),
            conversation_id=asked.conversation_id,
            sequence=asked.sequence + 1,
            role="assistant",
            content=NOT_ENOUGH_TEXT if checked is None else checked.text,
            status="done",
            outcome=outcome,
            unsupported_spans=[] if checked is None else checked.unsupported_spans,
            closest_files=found.closest_files if weak else [],
            tips=found.tips if weak else [],
            truncated=checked is not None and checked.truncated,
            search_limited=found.search_limited,
            history_trimmed=history_trimmed,
            version_id=prepared.version_id,
            model=None if usage is None else usage.model,
            prompt_version=None if usage is None else PROMPT_VERSION,
            trace_id=asked.trace_id,
            created_at=datetime.now(UTC),
            citations=[]
            if checked is None
            else [
                CitationRecord(
                    ordinal=c.ordinal,
                    answer_start=c.answer_start,
                    answer_end=c.answer_end,
                    file_path=c.path,
                    line_start=c.line_start,
                    line_end=c.line_end,
                    excerpt=c.excerpt,
                    version_id=prepared.version_id,
                )
                for c in checked.citations
            ],
        )
        record = trace.finish(answer.id)

        def save(connection: sqlite3.Connection) -> MessageRecord:
            self._still_current(connection, prepared)
            storage.insert_message(connection, answer)
            storage.insert_trace(connection, record)
            storage.close_question(connection, asked.id, "done")
            storage.touch(connection, asked.conversation_id, answer.created_at)
            saved = storage.get_message(connection, asked.conversation_id, answer.id)
            assert saved is not None  # noqa: S101 - just written in this transaction
            return saved

        saved = await self._database.write(save)
        get_logger(__name__).info("question.answered", outcome=outcome)
        return saved
