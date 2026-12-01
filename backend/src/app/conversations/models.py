"""Chats, messages, citations and answer traces."""

from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.answering.citations import Outcome
from app.retrieval.filters import SearchFilters
from app.retrieval.models import Intent, Method, Service, Tip

MessageStatus = Literal["pending", "done", "stopped", "failed"]


class _Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ConversationRecord(_Record):
    id: UUID
    repository_id: UUID
    title: str
    created_at: datetime
    updated_at: datetime


class CitationRecord(_Record):
    ordinal: int
    answer_start: int
    answer_end: int
    file_path: str
    line_start: int
    line_end: int
    excerpt: str
    version_id: int
    # Read time: the file in the current version, unless the citation is from an earlier one.
    file_id: UUID | None = None
    stale: bool = False


class MessageRecord(_Record):
    id: UUID
    conversation_id: UUID
    sequence: int
    role: Literal["user", "assistant"]
    content: str
    status: MessageStatus
    outcome: Outcome | None = None
    unsupported_spans: list[tuple[int, int]] = Field(default_factory=list[tuple[int, int]])
    closest_files: list[str] = Field(default_factory=list[str])
    tips: list[Tip] = Field(default_factory=list[Tip])
    truncated: bool = False
    search_limited: bool = False
    history_trimmed: bool = False
    version_id: int | None = None
    model: str | None = None
    prompt_version: str | None = None
    trace_id: str
    created_at: datetime
    citations: list[CitationRecord] = Field(default_factory=list[CitationRecord])


class PlanRecord(_Record):
    query: str
    identifiers: list[str]
    # The filters actually applied.
    filters: SearchFilters
    intent: Intent


class CandidateRecord(_Record):
    path: str
    line_start: int
    line_end: int
    methods: list[Method]
    rank: int
    score: float | None
    used: bool


class UsageRecord(_Record):
    service: Service
    model: str
    input_tokens: int
    output_tokens: int


class CitationCheckRecord(_Record):
    kept: int
    removed: int
    unsupported_blocks: int


class TraceRecord(_Record):
    message_id: UUID
    plan: PlanRecord
    candidates: list[CandidateRecord]
    # None when no answer was generated.
    citation_check: CitationCheckRecord | None
    usage: list[UsageRecord]
    estimated_cost_usd: Decimal | None
    timings_ms: dict[str, int]


class ConversationPage(_Record):
    items: list[ConversationRecord]
    next_cursor: str | None


class MessagePage(_Record):
    items: list[MessageRecord]
    next_cursor: str | None
