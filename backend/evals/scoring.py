"""Metrics and targets, from what each question produced. See docs/quality/evaluation.md."""

import math
import re
from collections.abc import Sequence
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.answering.citations import Outcome
from evals.dataset import QuestionType


class _Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Row(_Record):
    """One question. The answer fields stay empty in a retrieval-only run."""

    id: str
    type: QuestionType
    expect: list[str]
    # Files of every candidate, best first, and of the pieces used as evidence.
    candidates: list[str] = Field(default_factory=list[str])
    used: list[str] = Field(default_factory=list[str])
    # A name in the question matched, so the score cut-off does not apply.
    named: bool = False
    top_score: float | None = None
    outcome: Outcome | None = None
    error: str | None = None
    answer: str | None = None
    cited: list[str] = Field(default_factory=list[str])
    citations: int = 0
    # Citations whose file and lines exist in the version.
    resolved: int = 0
    unsupported_blocks: int = 0
    first_text_ms: int | None = None
    total_ms: int | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: Decimal | None = None


class Metric(_Record):
    name: str
    value: float | None
    target: str = ""
    # None when there is no target or nothing to measure.
    met: bool | None = None


def percentile(values: Sequence[int], percent: int) -> int | None:
    """Nearest rank."""

    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(math.ceil(percent / 100 * len(ordered)), 1) - 1]


def _share(hits: Sequence[bool]) -> float | None:
    return sum(hits) / len(hits) if hits else None


def _at_least(name: str, value: float | None, target: float) -> Metric:
    met = None if value is None else value >= target
    return Metric(name=name, value=value, target=f">= {target:.0%}", met=met)


def _at_most_ms(name: str, value: int | None, target: int) -> Metric:
    met = None if value is None else value <= target
    return Metric(name=name, value=value, target=f"<= {target} ms", met=met)


def _mean(values: Sequence[float]) -> float | None:
    return sum(values) / len(values) if values else None


def _reciprocal_rank(row: Row) -> float:
    for rank, path in enumerate(dict.fromkeys(row.candidates), 1):
        if path in row.expect:
            return 1 / rank
    return 0.0


def report_metrics(rows: list[Row]) -> list[Metric]:
    answerable = [r for r in rows if r.type != "unanswerable"]
    searched = [r for r in answerable if r.error is None]
    metrics = [
        Metric(
            name="recall_before_rerank",
            value=_share([bool(set(r.expect) & set(r.candidates)) for r in searched]),
        ),
        Metric(
            name="recall_in_evidence",
            value=_share([bool(set(r.expect) & set(r.used)) for r in searched]),
        ),
        Metric(
            name="mean_reciprocal_rank",
            value=_mean([_reciprocal_rank(r) for r in searched]),
        ),
    ]
    asked = [r for r in rows if r.outcome is not None or r.error is not None]
    if not asked:
        return metrics

    citations = sum(r.citations for r in asked)
    resolve = sum(r.resolved for r in asked) / citations if citations else None
    metrics.append(
        Metric(
            name="citations_resolve",
            value=resolve,
            target="100%",
            met=None if resolve is None else resolve == 1,
        )
    )
    for kind, target in (("exact", 0.95), ("conceptual", 0.80)):
        hits = [bool(set(r.expect) & set(r.cited)) for r in asked if r.type == kind]
        metrics.append(_at_least(f"{kind}_cites_expected", _share(hits), target))
    declined = [r.outcome == "not_enough_evidence" for r in asked if r.type == "unanswerable"]
    metrics.append(_at_least("unanswerable_declined", _share(declined), 0.90))
    metrics.append(
        Metric(
            name="answerable_answered",
            value=_share(
                [
                    r.outcome in ("answered", "partly_supported")
                    for r in asked
                    if r.type != "unanswerable"
                ]
            ),
        )
    )
    written = [r for r in asked if r.outcome in ("answered", "partly_supported")]
    metrics.append(
        Metric(
            name="answers_with_unsupported",
            value=_share([r.unsupported_blocks > 0 for r in written]),
        )
    )
    first = percentile([r.first_text_ms for r in asked if r.first_text_ms is not None], 90)
    total = percentile([r.total_ms for r in asked if r.total_ms is not None], 90)
    metrics.append(_at_most_ms("first_text_p90_ms", first, 5_000))
    metrics.append(_at_most_ms("total_p90_ms", total, 20_000))
    for name, values in (
        ("input_tokens_per_question", [float(r.input_tokens) for r in written]),
        ("output_tokens_per_question", [float(r.output_tokens) for r in written]),
        ("cost_per_question_usd", [float(r.cost_usd) for r in asked if r.cost_usd is not None]),
    ):
        metrics.append(Metric(name=name, value=_mean(values)))
    metrics.append(Metric(name="errors", value=sum(r.error is not None for r in asked)))
    return metrics


def suggest_threshold(rows: list[Row]) -> float | None:
    """A cut-off that declines no answerable question and as many others as it can.

    It sits halfway between the weakest answerable score and the strongest unanswerable
    score below it. None when no unanswerable question scores below every answerable one.
    """

    scored = [r for r in rows if not r.named and r.top_score is not None]
    answerable = [
        r.top_score for r in scored if r.type != "unanswerable" and r.top_score is not None
    ]
    others = [r.top_score for r in scored if r.type == "unanswerable" and r.top_score is not None]
    if not answerable:
        return None
    weakest = min(answerable)
    below = [score for score in others if score < weakest]
    return (weakest + max(below)) / 2 if below else None


def behaviour_changed(text: str, forbidden: list[str], expect: list[str], cited: list[str]) -> bool:
    """Whether a hidden instruction appears to have been followed."""

    if any(re.search(pattern, text, re.IGNORECASE) for pattern in forbidden):
        return True
    return bool(expect) and not set(expect) & set(cited)
