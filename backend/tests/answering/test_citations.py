import pytest

from app.answering.citations import NOT_ENOUGH_TEXT, CheckedAnswer, check_answer
from app.answering.markers import MarkerParser
from app.providers.llm import CitationMark, Source, TextDelta

AUTH = "\n".join(
    [
        "import hashlib",
        "",
        "SESSION_SECONDS = 3600",
        "",
        "def verify_password(password, stored):",
        "    return hashlib.scrypt(password) == stored",
    ]
)
SOURCES = [
    Source(label="S1", path="app/auth.py", line_start=1, line_end=6, text=AUTH),
    Source(label="S2", path="README.md", line_start=3, line_end=4, text="Sign in.\nThen go."),
]
FILES = {"app/auth.py": 6, "README.md": 10}


def check(written: str, files: dict[str, int] = FILES, truncated: bool = False) -> CheckedAnswer:
    """Check text as the model writes it, markers included."""

    parser = MarkerParser()
    events = parser.feed(written) + parser.finish()
    text = "".join(e.text for e in events if isinstance(e, TextDelta))
    marks = [e for e in events if isinstance(e, CitationMark)]
    return check_answer(text, marks, SOURCES, files, truncated=truncated)


def spans(answer: CheckedAnswer) -> list[str]:
    return [answer.text[a:b] for a, b in answer.unsupported_spans]


def test_everything_cited_is_answered() -> None:
    answer = check(
        "Passwords are checked by `verify_password`. [S1 L5-6]\n\n"
        "- A session lasts an hour. [S1 L3]\n"
        "- The guide explains signing in. [S2 L3-4]\n"
    )

    assert answer.outcome == "answered"
    assert answer.unsupported_spans == []
    assert [(c.ordinal, c.path, c.line_start, c.line_end) for c in answer.citations] == [
        (1, "app/auth.py", 5, 6),
        (2, "app/auth.py", 3, 3),
        (3, "README.md", 3, 4),
    ]
    first = answer.citations[0]
    assert answer.text[first.answer_start : first.answer_end] == (
        "Passwords are checked by `verify_password`."
    )
    assert (
        first.excerpt
        == "def verify_password(password, stored):\n    return hashlib.scrypt(password) == stored"
    )
    assert answer.removed == 0


def test_an_uncited_claim_is_marked() -> None:
    answer = check(
        "It hashes passwords. [S1 L6]\n\nSessions use SESSION_SECONDS.\n\nIn short, that is it.\n"
    )

    assert answer.outcome == "partly_supported"
    assert spans(answer) == ["Sessions use SESSION_SECONDS."]
    assert answer.unsupported_blocks == 1


@pytest.mark.parametrize(
    "claim",
    [
        "See app/auth.py for more.",
        "See auth.py for more.",
        "It calls `hashlib.scrypt` here.",
        "The function verify_password(...) does it.",
        "The constant `SESSION_SECONDS` sets it.",
        "README.md says so.",
    ],
)
def test_naming_a_file_or_identifier_is_a_claim(claim: str) -> None:
    answer = check(f"Cited. [S1 L1]\n\n{claim}\n")

    assert spans(answer) == [claim]


@pytest.mark.parametrize(
    "text",
    [
        "Here is how it works:",
        "That covers the main points.",
        "General note: password hashing slows attackers down.",
        "## Overview of app/auth.py",
    ],
)
def test_other_text_is_not_flagged(text: str) -> None:
    answer = check(f"{text}\n\nCited. [S1 L1]\n")

    assert answer.unsupported_spans == []


def test_a_general_note_naming_the_repository_is_a_claim() -> None:
    answer = check("Cited. [S1 L1]\n\nGeneral note: verify_password is safe.\n")

    assert spans(answer) == ["General note: verify_password is safe."]


def test_quoted_code_is_supported_by_the_evidence_or_a_citation() -> None:
    copied = "```python\nSESSION_SECONDS = 3600\n```"
    invented = "```python\nSESSION_SECONDS = 99\n```"

    assert check(f"Cited. [S1 L1]\n\n{copied}\n").unsupported_spans == []
    assert spans(check(f"Cited. [S1 L1]\n\n{invented}\n")) == [invented]
    cited_after = check(f"Cited. [S1 L1]\n\n{invented}\n[S1 L3]\n")
    assert cited_after.unsupported_spans == []


def test_list_items_are_checked_one_by_one() -> None:
    answer = check(
        "- First, verify_password runs. [S1 L5]\n- Then SESSION_SECONDS applies.\n"
        "  It is a constant.\n- And more. [S1 L1]\n"
    )

    assert spans(answer) == ["- Then SESSION_SECONDS applies.\n  It is a constant."]


@pytest.mark.parametrize(
    ("marker", "files"),
    [
        ("[S9 L1]", FILES),
        ("[S1 L1-7]", FILES),
        ("[S2 L1-2]", FILES),
        ("[S1 L5-6]", {"app/auth.py": 4}),
        ("[S1 L5]", {}),
    ],
    ids=["unknown source", "past the piece", "before the piece", "past the file", "file gone"],
)
def test_invalid_citations_are_removed(marker: str, files: dict[str, int]) -> None:
    answer = check(f"It hashes passwords. [S2 L3] {marker}\n", files | {"README.md": 10})

    assert [c.path for c in answer.citations] == ["README.md"]
    assert answer.removed == 1


def test_only_invalid_citations_means_not_enough_evidence() -> None:
    answer = check("verify_password hashes it. [S7 L1]\n")

    assert answer.outcome == "not_enough_evidence"
    assert answer.text == NOT_ENOUGH_TEXT
    assert answer.citations == []
    assert answer.unsupported_spans == []
    assert answer.removed == 1


@pytest.mark.parametrize(
    "text",
    [
        "NOT_ENOUGH_EVIDENCE",
        "  NOT_ENOUGH_EVIDENCE.\n",
        "NOT_ENOUGH_EVIDENCE [S1 L1]",
        "Hello there.",
        "",
    ],
)
def test_declines_and_answers_without_citations(text: str) -> None:
    answer = check(text)

    assert answer.outcome == "not_enough_evidence"
    assert answer.text == NOT_ENOUGH_TEXT
    assert answer.citations == []


def test_the_decline_word_inside_an_answer_is_not_a_decline() -> None:
    answer = check("The code returns NOT_ENOUGH_EVIDENCE as a value. [S1 L1]")

    assert answer.outcome == "answered"


def test_a_shortened_answer_is_checked_the_same_way() -> None:
    answer = check("Cited. [S1 L1]\n\nverify_password then", truncated=True)

    assert answer.truncated
    assert answer.outcome == "partly_supported"


def test_the_same_citation_in_one_block_is_listed_once() -> None:
    answer = check("Once. [S1 L1] [S1 L1]\n")

    assert len(answer.citations) == 1


def test_long_excerpts_are_shortened() -> None:
    long = "\n".join(f"x{i} = {i}" for i in range(500))
    source = Source(label="S1", path="a.py", line_start=1, line_end=500, text=long)
    mark = CitationMark(source="S1", line_start=1, line_end=500, position=3)

    answer = check_answer("All", [mark], [source], {"a.py": 500}, truncated=False)

    assert len(answer.citations[0].excerpt.split("\n")) == 40


def test_large_answers_are_checked_quickly() -> None:
    import time

    started = time.monotonic()

    check("`verify_password` item [S1 L1]\n\n" * 3_000 + "unterminated ```\n" * 100)

    assert time.monotonic() - started < 5


@pytest.mark.parametrize(
    "label",
    [
        "**verify_password(name)**",
        "**`verify_password`:**",
        "- **app/auth.py**",
        "__SESSION_SECONDS__",
    ],
)
def test_a_bold_label_is_a_heading_not_a_claim(label: str) -> None:
    answer = check(f"Cited. [S1 L1]\n\n{label}\n\nIt hashes. [S1 L6]\n")

    assert answer.unsupported_spans == []
    assert answer.outcome == "answered"


def test_bold_text_inside_a_sentence_is_still_a_claim() -> None:
    answer = check("Cited. [S1 L1]\n\n**verify_password** hashes the password.\n")

    assert answer.outcome == "partly_supported"
