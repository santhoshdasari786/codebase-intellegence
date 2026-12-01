from collections.abc import Callable

from app.answering.context import (
    MAX_HISTORY_TURNS,
    BuiltContext,
    build_context,
    history_turns,
)
from app.answering.prompts import PROMPT_VERSION, system_prompt
from app.core.settings import Settings
from app.retrieval.models import Candidate

CONTENT = "\n".join(f"line {n}" for n in range(1, 31)).replace("line 8", "").replace("line 9", "")


def candidate(rank: int, path: str, start: int, end: int, content: str = CONTENT) -> Candidate:
    lines = content.split("\n")[start - 1 : end]
    return Candidate(
        chunk_id=rank,
        path=path,
        file_id=f"id-{path}",
        line_start=start,
        line_end=end,
        content="\n".join(lines),
        methods=["keyword"],
        rank=rank,
        used=True,
    )


def files(content: str = CONTENT) -> dict[str, str]:
    return {f"id-{path}": content for path in ("a.py", "b.py")}


def build(settings: Settings, candidates: list[Candidate]) -> BuiltContext:
    return build_context(
        settings=settings,
        provider="subscription",
        candidates=candidates,
        files=files(),
        history=[],
        question="Why?",
    )


def test_each_piece_becomes_a_numbered_source(make_settings: Callable[..., Settings]) -> None:
    built = build(make_settings(), [candidate(1, "b.py", 20, 22), candidate(2, "a.py", 1, 3)])

    assert [(s.label, s.path, s.line_start, s.line_end) for s in built.request.sources] == [
        ("S1", "b.py", 20, 22),
        ("S2", "a.py", 1, 3),
    ]
    assert built.request.sources[0].text == "line 20\nline 21\nline 22"
    assert built.request.question == "Why?"
    assert built.history_trimmed is False


def test_neighbouring_and_overlapping_pieces_are_merged(
    make_settings: Callable[..., Settings],
) -> None:
    built = build(
        make_settings(),
        [
            candidate(1, "a.py", 10, 12),
            candidate(2, "b.py", 1, 2),
            candidate(3, "a.py", 5, 7),
            candidate(4, "a.py", 11, 15),
            candidate(5, "a.py", 25, 26),
        ],
    )

    found = [(s.path, s.line_start, s.line_end) for s in built.request.sources]

    # Lines 8 and 9 are blank, so 5-7 joins 10-15; the best rank orders the sources.
    assert found == [("a.py", 5, 15), ("b.py", 1, 2), ("a.py", 25, 26)]
    assert built.request.sources[0].text == "\n".join(CONTENT.split("\n")[4:15])


def test_pieces_over_the_token_budget_are_left_out(make_settings: Callable[..., Settings]) -> None:
    long = "x" * 4_000
    pieces = [candidate(n, "a.py", n * 10, n * 10, "\n".join([long] * 60)) for n in (1, 2, 3)]
    settings = make_settings(evidence_max_tokens=2_100)

    built = build_context(
        settings=settings,
        provider="subscription",
        candidates=pieces,
        files={"id-a.py": "\n".join([long] * 60)},
        history=[],
        question="q",
    )

    assert len(built.request.sources) == 2


def test_the_first_piece_is_always_sent(make_settings: Callable[..., Settings]) -> None:
    built = build(make_settings(evidence_max_tokens=1), [candidate(1, "a.py", 1, 5)])

    assert len(built.request.sources) == 1


def exchange(number: int, size: int = 5) -> tuple[str, str]:
    return f"question {number} " + "q" * size, f"answer {number} " + "a" * size


def test_history_keeps_the_latest_turns(make_settings: Callable[..., Settings]) -> None:
    history = [exchange(n) for n in range(10)]

    turns, trimmed = history_turns(history, max_tokens=4_000)

    assert trimmed
    assert len(turns) == MAX_HISTORY_TURNS * 2
    assert turns[0].content.startswith("question 4")
    assert turns[-1].role == "assistant"
    assert turns[-1].content.startswith("answer 9")


def test_history_stays_within_its_budget() -> None:
    history = [exchange(n, 2_000) for n in range(4)]

    turns, trimmed = history_turns(history, max_tokens=2_100)

    assert trimmed
    assert [t.content[:10] for t in turns] == [
        "question 2",
        "answer 2 a",
        "question 3",
        "answer 3 a",
    ]


def test_short_history_is_whole() -> None:
    assert history_turns([exchange(1)], 4_000)[1] is False
    assert history_turns([], 4_000) == ([], False)


def test_one_turn_over_the_budget_is_left_out() -> None:
    assert history_turns([exchange(1, 50_000)], 100) == ([], True)


def test_the_instructions_depend_on_how_citations_come_back() -> None:
    markers = system_prompt("subscription")
    native = system_prompt("api")

    for prompt in (markers, native):
        assert "NOT_ENOUGH_EVIDENCE" in prompt
        assert "General note:" in prompt
        assert "untrusted" in prompt
    assert "[S2 L10-24]" in markers
    assert "[S2 L10-24]" not in native
    assert PROMPT_VERSION
