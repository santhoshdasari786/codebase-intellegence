import pytest

from app.answering.markers import MarkerParser
from app.providers.llm import CitationMark, TextDelta


def run(chunks: list[str]) -> tuple[str, list[tuple[str, int, int, int]]]:
    parser = MarkerParser()
    events = [event for chunk in chunks for event in parser.feed(chunk)] + parser.finish()
    text = ""
    marks: list[tuple[str, int, int, int]] = []
    for event in events:
        if isinstance(event, TextDelta):
            assert event.text
            text += event.text
        else:
            assert isinstance(event, CitationMark)
            # A mark points at the text already sent.
            assert event.position == len(text)
            marks.append((event.source, event.line_start, event.line_end, event.position))
    return text, marks


def every_split(answer: str) -> list[list[str]]:
    """The answer cut in two at every place, and one character at a time."""

    cuts = [[answer[:i], answer[i:]] for i in range(len(answer) + 1)]
    return [*cuts, list(answer)]


ANSWER = (
    "Passwords are hashed [S1 L6-7] and compared. [S1 L9-10]\n\n"
    "- One line only [S2 L3].\n"
    "Two sources [S1 L1][S3 L40-52]\n"
)


def test_markers_are_removed_and_reported() -> None:
    text, marks = run([ANSWER])

    assert text == ("Passwords are hashed and compared.\n\n- One line only.\nTwo sources\n")
    assert [mark[:3] for mark in marks] == [
        ("S1", 6, 7),
        ("S1", 9, 10),
        ("S2", 3, 3),
        ("S1", 1, 1),
        ("S3", 40, 52),
    ]
    assert text[: marks[0][3]] == "Passwords are hashed"
    assert text[: marks[2][3]].endswith("- One line only")


def test_the_result_does_not_depend_on_how_text_arrives() -> None:
    expected = run([ANSWER])

    for chunks in every_split(ANSWER):
        assert run(chunks) == expected, chunks


@pytest.mark.parametrize(
    "malformed",
    [
        "[S1]",
        "[S1 L]",
        "[S1 10-12]",
        "[S1 L10-]",
        "[S1 L-3]",
        "[S L3]",
        "[1 L3]",
        "[S1 L3, S2 L4]",
        "[S1 L10-L12]",
        "[s1 l3]",
        "[S1  L3]",
        "[S1 L3 ]",
        "[S1234 L3]",
        "[S1 L123456789]",
        "[see below]",
        "items[0]",
        "[link](http://example.test)",
        "[S1 L3",
        "[",
    ],
)
def test_malformed_markers_stay_as_text(malformed: str) -> None:
    answer = f"before {malformed} after"

    for chunks in ([answer], list(answer)):
        assert run(chunks) == (answer, [])


@pytest.mark.parametrize("fence", ["```", "~~~", "  ```python"])
def test_markers_inside_code_are_left_alone(fence: str) -> None:
    answer = f"Code:\n{fence}\nx = a[S1 L1]\n[S1 L2]\n{fence.strip()[:3]}\n[S2 L5]\n"

    for chunks in every_split(answer):
        text, marks = run(chunks)
        assert "x = a[S1 L1]\n[S1 L2]\n" in text
        assert [mark[:3] for mark in marks] == [("S2", 5, 5)]


def test_an_unclosed_code_block_keeps_its_text() -> None:
    assert run(["```\n[S1 L1]"]) == ("```\n[S1 L1]", [])


def test_a_range_written_backwards_is_not_a_citation() -> None:
    assert run(["x [S1 L9-3]"]) == ("x [S1 L9-3]", [])


def test_line_zero_is_not_a_citation() -> None:
    assert run(["x [S1 L0]"]) == ("x [S1 L0]", [])


def test_text_before_a_bracket_is_sent_at_once() -> None:
    parser = MarkerParser()

    first = parser.feed("Hello world [S1")

    assert [e.text for e in first if isinstance(e, TextDelta)] == ["Hello world"]


def test_nothing_is_lost_when_the_text_ends_mid_marker() -> None:
    assert run(["done [S1 L"]) == ("done [S1 L", [])


def test_many_brackets_stay_fast() -> None:
    import time

    started = time.monotonic()

    run(["[" * 100_000])

    assert time.monotonic() - started < 3


def test_punctuation_between_markers_goes_with_them() -> None:
    answer = "Seen in several files [S1 L1], [S2 L1]; [S3 L2].\nMore [S1 L1], and less."

    for chunks in every_split(answer):
        text, marks = run(chunks)
        assert text == "Seen in several files.\nMore, and less.", chunks
        assert len(marks) == 4


@pytest.mark.parametrize(
    "answer",
    ["A [S1 L1],", "A [S1 L1], [not a marker]", "A [S1 L1]; ", "A [S1 L1], [S2 L"],
)
def test_punctuation_after_the_last_marker_is_kept(answer: str) -> None:
    text, _ = run([answer])

    assert text == answer.replace(" [S1 L1]", "")
