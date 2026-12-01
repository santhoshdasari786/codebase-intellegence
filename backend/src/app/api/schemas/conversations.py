"""Requests and responses for conversations. See docs/reference/api.md."""

from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.answering.citations import Outcome
from app.answering.service import Stage
from app.api.schemas.repositories import Page
from app.conversations.models import (
    CandidateRecord,
    CitationCheckRecord,
    ConversationPage,
    ConversationRecord,
    MessagePage,
    MessageRecord,
    MessageStatus,
    PlanRecord,
    TraceRecord,
    UsageRecord,
)
from app.retrieval.filters import SearchFilters
from app.retrieval.models import Tip


class _Schema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ConversationCreate(_Schema):
    title: str | None = Field(default=None, min_length=1, max_length=200)


class ConversationUpdate(_Schema):
    title: str = Field(min_length=1, max_length=200)


class Conversation(_Schema):
    id: UUID
    repository_id: UUID
    title: str
    updated_at: datetime

    @classmethod
    def from_record(cls, record: ConversationRecord) -> "Conversation":
        return cls(
            id=record.id,
            repository_id=record.repository_id,
            title=record.title,
            updated_at=record.updated_at,
        )


class Citation(_Schema):
    ordinal: int
    answer_start: int
    answer_end: int
    file_path: str
    file_id: UUID | None
    line_start: int
    line_end: int
    excerpt: str
    stale: bool


class Span(_Schema):
    start: int
    end: int


class Message(_Schema):
    id: UUID
    role: Literal["user", "assistant"]
    content: str
    status: MessageStatus
    outcome: Outcome | None
    citations: list[Citation]
    unsupported_spans: list[Span]
    closest_files: list[str]
    tips: list[Tip]
    truncated: bool
    search_limited: bool
    history_trimmed: bool
    created_at: datetime

    @classmethod
    def from_record(cls, record: MessageRecord) -> "Message":
        return cls(
            id=record.id,
            role=record.role,
            content=record.content,
            status=record.status,
            outcome=record.outcome,
            citations=[Citation(**c.model_dump(exclude={"version_id"})) for c in record.citations],
            unsupported_spans=[Span(start=a, end=b) for a, b in record.unsupported_spans],
            closest_files=record.closest_files,
            tips=record.tips,
            truncated=record.truncated,
            search_limited=record.search_limited,
            history_trimmed=record.history_trimmed,
            created_at=record.created_at,
        )


class QuestionCreate(_Schema):
    # The length is checked by the service, so that it reports `question_invalid`.
    content: str = Field(max_length=100_000, description="1 to 2,000 characters, not only spaces")
    filters: SearchFilters | None = None
    endpoint_id: UUID | None = None
    retry_of: UUID | None = Field(
        default=None, description="A stopped or failed question to ask again as saved"
    )


class AnswerTrace(_Schema):
    message_id: UUID
    plan: PlanRecord
    candidates: list[CandidateRecord]
    citation_check: CitationCheckRecord | None
    usage: list[UsageRecord]
    estimated_cost_usd: Decimal | None
    timings_ms: dict[str, int]

    @classmethod
    def from_record(cls, record: TraceRecord) -> "AnswerTrace":
        return cls.model_validate(record.model_dump())


# The data of each event in the question stream.
class StartedData(_Schema):
    question_id: UUID
    trace_id: str


class StageData(_Schema):
    stage: Stage


class DeltaData(_Schema):
    text: str


def conversation_page(page: ConversationPage) -> Page[Conversation]:
    return Page[Conversation](
        items=[Conversation.from_record(item) for item in page.items],
        next_cursor=page.next_cursor,
    )


def message_page(page: MessagePage) -> Page[Message]:
    return Page[Message](
        items=[Message.from_record(item) for item in page.items], next_cursor=page.next_cursor
    )
