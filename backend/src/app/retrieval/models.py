"""What is searched for and what is found."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.providers.llm import Usage
from app.retrieval.filters import SearchFilters

Intent = Literal["code", "endpoints", "dependencies", "relationships"]
Method = Literal["exact", "keyword", "semantic", "facts"]
Decision = Literal["enough", "insufficient"]
Tip = Literal["use_exact_name", "remove_filters", "open_closest_file"]
Service = Literal["rewrite", "embedding", "rerank", "answer"]


class _Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class SearchPlan(_Record):
    query: str
    identifiers: list[str] = Field(default_factory=list[str])
    # Chosen by the user.
    filters: SearchFilters = SearchFilters()
    # Read from the question; dropped if they find nothing.
    inferred: SearchFilters = SearchFilters()
    intent: Intent = "code"
    endpoint_id: UUID | None = None


class Candidate(_Record):
    chunk_id: int
    path: str
    file_id: str
    line_start: int
    line_end: int
    content: str
    methods: list[Method]
    rank: int
    # The reranker's score, when it scored the piece.
    score: float | None = None
    used: bool = False


class CallUsage(_Record):
    service: Service
    usage: Usage


class RetrievalResult(_Record):
    candidates: list[Candidate]
    # The pieces to use as evidence, best first.
    selected: list[Candidate]
    decision: Decision
    closest_files: list[str]
    tips: list[Tip]
    search_limited: bool
    # The version was indexed with another embedding model; re-indexing would help.
    model_mismatch: bool
    applied_filters: SearchFilters
    usage: list[CallUsage]
    timings_ms: dict[str, int]
