"""Collect what happened while answering, and estimate what it cost."""

import time
from collections.abc import Generator, Mapping
from contextlib import contextmanager
from decimal import Decimal
from uuid import UUID

from app.conversations.models import (
    CandidateRecord,
    CitationCheckRecord,
    PlanRecord,
    TraceRecord,
    UsageRecord,
)
from app.core.settings import ModelPrice
from app.providers.llm import Usage
from app.retrieval.models import RetrievalResult, SearchPlan, Service

_MILLION = Decimal(1_000_000)
_PLACES = Decimal("0.000001")


def estimate_cost(usage: list[UsageRecord], prices: Mapping[str, ModelPrice]) -> Decimal | None:
    """Tokens times configured prices, or None if any used model has no price."""

    total = Decimal(0)
    for call in usage:
        price = prices.get(call.model)
        if price is None or (call.output_tokens and price.output is None):
            return None
        spent = call.input_tokens * price.input
        spent += call.output_tokens * (price.output or Decimal(0))
        total += spent / _MILLION
    return total.quantize(_PLACES)


class TraceCollector:
    """Each step adds its facts. It never holds instructions or file content."""

    def __init__(self, prices: Mapping[str, ModelPrice]) -> None:
        self._prices = prices
        self._started = time.monotonic()
        self._plan: PlanRecord | None = None
        self._candidates: list[CandidateRecord] = []
        self.usage: list[UsageRecord] = []
        self.timings: dict[str, int] = {}
        self.citation_check: CitationCheckRecord | None = None

    def spent(self, service: Service, usage: Usage) -> None:
        self.usage.append(
            UsageRecord(
                service=service,
                model=usage.model,
                input_tokens=usage.input_tokens,
                output_tokens=usage.output_tokens,
            )
        )

    @contextmanager
    def timed(self, step: str) -> Generator[None]:
        started = time.monotonic()
        try:
            yield
        finally:
            self.timings[step] = round((time.monotonic() - started) * 1000)

    def mark(self, step: str, since: float) -> None:
        self.timings[step] = round((time.monotonic() - since) * 1000)

    def searched(self, plan: SearchPlan, result: RetrievalResult) -> None:
        self._plan = PlanRecord(
            query=plan.query,
            identifiers=plan.identifiers,
            filters=result.applied_filters,
            intent=plan.intent,
        )
        self._candidates = [
            CandidateRecord(
                path=c.path,
                line_start=c.line_start,
                line_end=c.line_end,
                methods=c.methods,
                rank=c.rank,
                score=c.score,
                used=c.used,
            )
            for c in result.candidates
        ]
        for call in result.usage:
            self.spent(call.service, call.usage)
        self.timings.update(result.timings_ms)

    def cost(self) -> Decimal | None:
        return estimate_cost(self.usage, self._prices)

    def finish(self, message_id: UUID) -> TraceRecord:
        assert self._plan is not None  # noqa: S101 - an answer is saved only after a search
        self.mark("total", self._started)
        return TraceRecord(
            message_id=message_id,
            plan=self._plan,
            candidates=self._candidates,
            citation_check=self.citation_check,
            usage=self.usage,
            estimated_cost_usd=self.cost(),
            timings_ms=self.timings,
        )
