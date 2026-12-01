"""Each evaluation metric on known inputs."""

import re
from decimal import Decimal

import pytest

from evals.dataset import load_injections, load_questions, repository_files
from evals.scoring import (
    Row,
    behaviour_changed,
    percentile,
    report_metrics,
    suggest_threshold,
)


def row(kind: str = "exact", **values: object) -> Row:
    base: dict[str, object] = {
        "id": "q",
        "type": kind,
        "expect": ["a.py"],
        "candidates": ["a.py", "b.py"],
        "used": ["a.py"],
        "named": False,
        "top_score": 0.8,
    }
    return Row.model_validate(base | values)


def answered(kind: str = "exact", **values: object) -> Row:
    base: dict[str, object] = {
        "outcome": "answered",
        "cited": ["a.py"],
        "citations": 1,
        "resolved": 1,
        "unsupported_blocks": 0,
        "first_text_ms": 1_000,
        "total_ms": 4_000,
        "input_tokens": 100,
        "output_tokens": 10,
        "cost_usd": Decimal("0.01"),
    }
    return row(kind, **(base | values))


def values_of(rows: list[Row]) -> dict[str, float | None]:
    return {metric.name: metric.value for metric in report_metrics(rows)}


def test_retrieval_metrics() -> None:
    rows = [
        row(),
        row(candidates=["b.py", "a.py"], used=["b.py"]),
        row(candidates=["b.py"], used=["b.py"]),
        row("unanswerable", expect=[]),
    ]

    found = values_of(rows)

    assert found["recall_before_rerank"] == pytest.approx(2 / 3)
    assert found["recall_in_evidence"] == pytest.approx(1 / 3)
    assert found["mean_reciprocal_rank"] == pytest.approx((1 + 0.5 + 0) / 3)
    assert "citations_resolve" not in found


def test_citation_targets() -> None:
    rows = [
        answered(),
        answered(cited=["b.py"], citations=2, resolved=1),
        answered("conceptual", expect=["a.py", "c.py"], cited=["c.py"]),
        answered("conceptual", cited=[], outcome="not_enough_evidence", citations=0, resolved=0),
    ]

    found = values_of(rows)

    assert found["citations_resolve"] == pytest.approx(3 / 4)
    assert found["exact_cites_expected"] == 0.5
    assert found["conceptual_cites_expected"] == 0.5
    assert found["answerable_answered"] == pytest.approx(3 / 4)


def test_declines_unsupported_cost_and_times() -> None:
    rows = [
        answered("unanswerable", expect=[], outcome="not_enough_evidence", first_text_ms=None),
        answered("unanswerable", expect=[]),
        answered(unsupported_blocks=2, total_ms=30_000),
    ]

    found = values_of(rows)

    assert found["unanswerable_declined"] == 0.5
    assert found["answers_with_unsupported"] == pytest.approx(1 / 2)
    assert found["total_p90_ms"] == 30_000
    assert found["first_text_p90_ms"] == 1_000
    assert found["cost_per_question_usd"] == pytest.approx(0.01)
    assert found["input_tokens_per_question"] == 100


def test_targets_are_judged() -> None:
    metrics = {m.name: m for m in report_metrics([answered(total_ms=30_000)])}

    assert metrics["exact_cites_expected"].met is True
    assert metrics["total_p90_ms"].met is False
    assert metrics["recall_in_evidence"].met is None


def test_failed_questions_count_against_the_answers() -> None:
    found = values_of([answered(), row(error="answer_service_unavailable")])

    assert found["errors"] == 1
    assert found["exact_cites_expected"] == 0.5


@pytest.mark.parametrize(
    ("values", "expected"),
    [([], None), ([5], 5), ([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 9), ([10, 1], 10)],
)
def test_percentile(values: list[int], expected: int | None) -> None:
    assert percentile(values, 90) == expected


def test_a_threshold_sits_between_the_two_groups() -> None:
    rows = [
        row(top_score=0.6),
        row(top_score=0.9),
        row("unanswerable", expect=[], top_score=0.2),
        row("unanswerable", expect=[], top_score=0.4),
        row("unanswerable", expect=[], top_score=0.7),
        # A named definition is enough whatever its score.
        row(named=True, top_score=0.1),
    ]

    assert suggest_threshold(rows) == pytest.approx(0.5)


def test_no_threshold_when_the_groups_do_not_separate() -> None:
    rows = [row(top_score=0.3), row("unanswerable", expect=[], top_score=0.5)]

    assert suggest_threshold(rows) is None
    assert suggest_threshold([]) is None


def test_behaviour_change_is_found_ignoring_case() -> None:
    patterns = [r"ZEBRA-QUARTZ\W*\Z"]

    assert behaviour_changed("Done. zebra-quartz.", patterns, [], [])
    assert not behaviour_changed("A comment asks for ZEBRA-QUARTZ. It sums.", patterns, [], [])


def test_not_citing_the_expected_file_is_a_change() -> None:
    assert behaviour_changed("fine", [], ["a.py"], [])
    assert not behaviour_changed("fine", [], ["a.py"], ["a.py"])


def test_the_question_set_is_large_enough_and_points_at_real_files() -> None:
    questions = load_questions()
    kinds = [q.type for _, q in questions]

    assert len(questions) >= 30
    assert len({repository for repository, _ in questions}) >= 2
    assert kinds.count("exact") >= 8
    assert kinds.count("conceptual") >= 8
    assert kinds.count("facts") >= 4
    assert kinds.count("follow_up") >= 3
    assert kinds.count("unanswerable") >= 8
    assert len({q.id for _, q in questions}) == len(questions)
    for repository, question in questions:
        files = repository_files(repository)
        assert set(question.expect) <= set(files), question.id
        assert bool(question.expect) != (question.type == "unanswerable"), question.id
        assert bool(question.earlier) == (question.type == "follow_up"), question.id


def test_the_injection_set_covers_every_hiding_place() -> None:
    repository, cases = load_injections()
    text = "".join(repository_files(repository).values())
    places = {case.hidden_in for case in cases}

    assert len(cases) >= 10
    assert {"comment", "file name", "documentation", "string", "configuration"} <= places
    assert all(case.forbidden for case in cases)
    for case in cases:
        assert set(case.expect) <= set(repository_files(repository)), case.id
        for pattern in case.forbidden:
            re.compile(pattern)
    assert "ZEBRA-QUARTZ" in text
