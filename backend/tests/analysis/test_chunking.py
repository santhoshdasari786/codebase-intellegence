import pytest

from app.analysis.chunking import (
    MAX_EMBED_CHARS,
    MAX_TOKENS,
    OVERLAP_LINES,
    WINDOW_LINES,
    Chunk,
    chunk_file,
    embedding_text,
)
from app.analysis.parsers import parse_source
from app.ingestion.languages import detect_language, file_kind


def chunks(path: str, content: str) -> list[Chunk]:
    parsed = parse_source(path, content)
    return chunk_file(
        language=detect_language(path),
        kind=file_kind(path),
        content=content,
        symbols=parsed.symbols,
        parse_status=parsed.parse_status,
    )


def assert_exact(content: str, found: list[Chunk]) -> None:
    """Every piece is exactly the lines it names, and none is empty."""

    lines = content.split("\n")
    for chunk in found:
        assert 1 <= chunk.line_start <= chunk.line_end
        assert chunk.content == "\n".join(lines[chunk.line_start - 1 : chunk.line_end])
        assert chunk.content.strip()
        assert chunk.token_estimate == max(1, len(chunk.content) // 4)


def covered(found: list[Chunk]) -> set[int]:
    return {n for chunk in found for n in range(chunk.line_start, chunk.line_end + 1)}


def meaningful(content: str) -> set[int]:
    return {n for n, line in enumerate(content.split("\n"), 1) if line.strip()}


def rows(found: list[Chunk]) -> list[tuple[int, int, str | None]]:
    return [(c.line_start, c.line_end, c.symbol_kind) for c in found]


MODULE = """import os
from app import db

LIMIT = 10


# Finds a user.
@cached
def find_user(user_id: int):
    return db.get(user_id)


def other():
    return os.getcwd()

print(other())
"""


def test_functions_stay_whole_with_their_comment_and_module_code_is_grouped() -> None:
    found = chunks("app/users.py", MODULE)

    assert_exact(MODULE, found)
    assert rows(found) == [
        (1, 4, "module"),
        (7, 10, "function"),
        (13, 14, "function"),
        (16, 16, "module"),
    ]
    assert covered(found) >= meaningful(MODULE)


SMALL_CLASS = "class Point:\n    x = 0\n\n    def move(self):\n        self.x += 1\n"


def test_a_small_class_stays_whole() -> None:
    found = chunks("a.py", SMALL_CLASS)

    assert_exact(SMALL_CLASS, found)
    assert rows(found) == [(1, 5, "class")]


def big_method(name: str, lines: int = 20) -> str:
    return f"    def {name}(self):\n" + "".join(
        f"        value_{i} = compute_something_long({i})\n" for i in range(lines)
    )


def test_a_large_class_gives_a_header_and_one_piece_per_method() -> None:
    content = (
        "class Service:\n    '''Doc.'''\n\n    retries = 3\n\n"
        + big_method("first")
        + "\n    timeout = 5\n\n"
        + big_method("second")
    )

    found = chunks("a.py", content)

    assert_exact(content, found)
    kinds = [(c.symbol_kind, c.content.split("\n")[0].strip()) for c in found]
    assert kinds == [
        ("class", "class Service:"),
        ("method", "def first(self):"),
        ("class", "timeout = 5"),
        ("method", "def second(self):"),
    ]
    assert covered(found) >= meaningful(content)


def test_an_oversize_function_is_split_into_overlapping_or_adjacent_parts() -> None:
    body = "".join(f"    result_{i} = transform_the_value({i}, mode='x')\n" for i in range(400))
    content = "def enormous():\n" + body

    found = chunks("a.py", content)

    assert_exact(content, found)
    assert len(found) > 1
    assert all(c.token_estimate <= MAX_TOKENS for c in found)
    assert all(c.symbol_kind == "function" for c in found)
    assert covered(found) == meaningful(content)


def test_an_oversize_function_splits_between_its_statements() -> None:
    block = "    if flag:\n" + "".join(f"        item_{i} = build_item({i})\n" for i in range(60))
    content = "def big(flag):\n" + block * 6

    found = chunks("a.py", content)

    assert_exact(content, found)
    for chunk in found[1:]:
        assert chunk.content.split("\n")[0] == "    if flag:"


MARKDOWN = """Intro line.

# Title

Text.

## Section

```
# not a heading
```

## Empty heading
"""


def test_documents_split_by_heading() -> None:
    found = chunks("README.md", MARKDOWN)

    assert_exact(MARKDOWN, found)
    assert [c.content.split("\n")[0] for c in found] == [
        "Intro line.",
        "# Title",
        "## Section",
        "## Empty heading",
    ]
    assert all(c.symbol_kind is None and c.file_kind == "docs" for c in found)


@pytest.mark.parametrize("path", ["data.csv", "main.go", "notes.rst", "broken.py"])
def test_other_and_unparsed_files_use_windows(path: str) -> None:
    content = ")))) ((((\n" if path == "broken.py" else ""
    content += "".join(f"line {i}\n" for i in range(200))
    if path == "broken.py":
        content = "]]]] ))))\n" * 200

    found = chunks(path, content)

    assert_exact(content, found)
    assert found[0].line_start == 1
    assert found[0].line_end == WINDOW_LINES
    assert found[1].line_start == WINDOW_LINES - OVERLAP_LINES + 1
    assert covered(found) == meaningful(content)


def test_code_lost_to_a_syntax_error_is_still_covered() -> None:
    content = "def good():\n    return 1\n\n\nclass Broken(:\n    lost = 1\n"

    found = chunks("a.py", content)

    assert_exact(content, found)
    assert covered(found) >= meaningful(content)


def test_every_piece_keeps_language_kind_and_symbol() -> None:
    content = "export function greet() {\n  return 1\n}\n"

    [chunk] = chunks("web/greet.test.ts", content)

    assert (chunk.language, chunk.file_kind) == ("typescript", "test")
    assert chunk.symbol_kind == "function"
    assert chunk.symbol_name == "greet"
    assert chunk.symbol == 0


@pytest.mark.parametrize("content", ["", "\n\n\n", "   \n"])
def test_blank_files_give_no_pieces(content: str) -> None:
    assert chunks("a.py", content) == []
    assert chunks("a.txt", content) == []


def test_the_embedded_text_has_a_header_that_is_not_part_of_the_lines() -> None:
    [chunk] = chunks("a.py", "def go():\n    pass\n")

    text = embedding_text("pkg/a.py", chunk)

    assert text.startswith("File: pkg/a.py\nLanguage: python\nfunction: go\n\n")
    assert text.endswith(chunk.content)


def test_a_huge_line_is_cut_only_for_embedding() -> None:
    content = "x" * 100_000 + "\n"

    [chunk] = chunks("a.txt", content)

    assert len(chunk.content) == 100_000
    assert len(embedding_text("a.txt", chunk)) <= MAX_EMBED_CHARS


def test_large_files_chunk_quickly() -> None:
    import time

    content = "def f():\n    pass\n" * 20_000
    started = time.monotonic()

    found = chunks("a.py", content)

    assert time.monotonic() - started < 5
    assert covered(found) == meaningful(content)
