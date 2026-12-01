"""Check what the model cited, and mark what it claimed without a valid citation.

The check proves where a citation points, not that the lines support the sentence.
The rule for "states something about the repository" is a heuristic: a block names a
file, path or identifier seen in the evidence, or is code not found in it.
"""

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.answering.prompts import DECLINE
from app.providers.llm import CitationMark, Source

Outcome = Literal["answered", "partly_supported", "not_enough_evidence"]
NOT_ENOUGH_TEXT = "There is not enough evidence in this repository to answer that."
GENERAL_NOTE = "General note:"
MAX_EXCERPT_LINES = 40

_LIST_ITEM = re.compile(r"\s*(?:[-*+]|\d{1,3}[.)])\s+")
_HEADING = re.compile(r"\s{0,3}#{1,6}\s")
_FENCE = re.compile(r"\s{0,3}(```|~~~)")
_BACKTICKED = re.compile(r"`([^`\n]{2,200})`")
_WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_./-]*(?:\()?")
# A name that reads as code rather than as an English word.
_CODE_LIKE = re.compile(
    r"[A-Za-z0-9]_[A-Za-z0-9]|[a-z][A-Z]|[A-Za-z0-9_]\.[A-Za-z]{1,}|[A-Za-z0-9_]/[A-Za-z0-9_]"
)
_DEFINED = re.compile(
    r"\b(?:def|class|function|interface|type|enum|const|let|var)\s+([A-Za-z_]\w*)"
)


# A paragraph or item that is only a bold label, such as `**allowed(name)**`.
_LABEL = re.compile(r"\s*(?:[-*+]|\d{1,3}[.)])?\s*(\*\*|__)[^\n]{1,120}?\1:?\s*")


class _Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class CheckedCitation(_Record):
    ordinal: int
    # The block of the answer it supports.
    answer_start: int
    answer_end: int
    path: str
    line_start: int
    line_end: int
    excerpt: str


class CheckedAnswer(_Record):
    outcome: Outcome
    text: str
    citations: list[CheckedCitation]
    unsupported_spans: list[tuple[int, int]]
    # Citations that did not pass.
    removed: int
    unsupported_blocks: int
    truncated: bool


class _Block(_Record):
    start: int
    end: int
    kind: Literal["paragraph", "item", "code", "heading"]


def _blocks(text: str) -> list[_Block]:
    """Paragraphs, list items, headings and code blocks, with their places."""

    found: list[_Block] = []
    start = end = 0
    kind: Literal["paragraph", "item", "code", "heading"] | None = None
    fence = ""
    offset = 0

    def close() -> None:
        nonlocal kind
        if kind is not None:
            found.append(_Block(start=start, end=end, kind=kind))
            kind = None

    for line in text.split("\n"):
        line_start, offset = offset, offset + len(line) + 1
        line_end = line_start + len(line.rstrip())
        if kind == "code":
            end = max(end, line_end)
            if line.strip().startswith(fence):
                close()
            continue
        opening = _FENCE.match(line)
        if opening:
            close()
            kind, fence, start, end = "code", opening.group(1), line_start, line_end
        elif not line.strip():
            close()
        elif _HEADING.match(line):
            close()
            found.append(_Block(start=line_start, end=line_end, kind="heading"))
        elif _LIST_ITEM.match(line):
            close()
            kind, start, end = "item", line_start, line_end
        elif kind is None:
            kind, start, end = "paragraph", line_start, line_end
        else:
            end = line_end
    close()
    return found


class _Evidence:
    def __init__(self, sources: list[Source]) -> None:
        self.text = "\n".join(source.text for source in sources)
        self.lines = {line.strip() for line in self.text.split("\n")}
        paths = {source.path for source in sources}
        self.names = paths | {path.rsplit("/", 1)[-1] for path in paths}
        self.words = {w.rstrip("(").strip(".-/") for w in _WORD.findall(self.text)}
        self.defined = set(_DEFINED.findall(self.text))

    def named_in(self, block: str) -> bool:
        for quoted in _BACKTICKED.findall(block):
            name = quoted.strip().removesuffix("()")
            if name in self.names or name in self.words or name in self.text:
                return True
        for match in _WORD.finditer(block):
            raw = match.group()
            word = raw.rstrip("(").strip(".-/")
            if word in self.names:
                return True
            if word in self.words and _CODE_LIKE.search(word):
                return True
            if raw.endswith("(") and word in self.defined:
                return True
        return False

    def quotes(self, block: str) -> bool:
        """Whether every line of a code block appears in the evidence."""

        inner = block.split("\n")[1:]
        if inner and _FENCE.match(inner[-1]):
            inner = inner[:-1]
        written = [line.strip() for line in inner if line.strip()]
        return all(line in self.lines for line in written)


def _states_something(block: _Block, text: str, evidence: _Evidence) -> bool:
    content = text[block.start : block.end]
    if block.kind == "heading":
        return False
    if block.kind == "code":
        return not evidence.quotes(content)
    if _LABEL.fullmatch(content):
        return False
    return evidence.named_in(content)


def _valid(mark: CitationMark, sources: dict[str, Source], files: dict[str, int]) -> bool:
    source = sources.get(mark.source)
    return (
        source is not None
        and source.line_start <= mark.line_start <= mark.line_end <= source.line_end
        and mark.line_end <= files.get(source.path, 0)
    )


def _block_for(blocks: list[_Block], position: int) -> int | None:
    """The block holding the place a mark was written, or the one just before it."""

    best = None
    for index, block in enumerate(blocks):
        if block.start < position or index == 0:
            best = index
        else:
            break
    return best


def _declined(text: str) -> bool:
    stripped = text.strip()
    return stripped.startswith(DECLINE) and len(stripped) <= len(DECLINE) + 2


def _not_enough(removed: int, truncated: bool) -> CheckedAnswer:
    return CheckedAnswer(
        outcome="not_enough_evidence",
        text=NOT_ENOUGH_TEXT,
        citations=[],
        unsupported_spans=[],
        removed=removed,
        unsupported_blocks=0,
        truncated=truncated,
    )


def check_answer(
    text: str,
    marks: list[CitationMark],
    sources: list[Source],
    files: dict[str, int],
    *,
    truncated: bool,
) -> CheckedAnswer:
    """`files` maps each path of the current version to its number of lines."""

    if _declined(text):
        return _not_enough(0, truncated)
    by_label = {source.label: source for source in sources}
    valid = [mark for mark in marks if _valid(mark, by_label, files)]
    removed = len(marks) - len(valid)
    blocks = _blocks(text)
    if not valid or not blocks:
        return _not_enough(removed, truncated)

    citations: list[CheckedCitation] = []
    supported: set[int] = set()
    seen: set[tuple[int, str, int, int]] = set()
    for mark in sorted(valid, key=lambda m: m.position):
        index = _block_for(blocks, mark.position)
        assert index is not None  # noqa: S101 - there is at least one block
        supported.add(index)
        key = (index, mark.source, mark.line_start, mark.line_end)
        if key in seen:
            continue
        seen.add(key)
        source = by_label[mark.source]
        lines = source.text.split("\n")
        first = mark.line_start - source.line_start
        last = min(mark.line_end - source.line_start + 1, first + MAX_EXCERPT_LINES)
        citations.append(
            CheckedCitation(
                ordinal=len(citations) + 1,
                answer_start=blocks[index].start,
                answer_end=blocks[index].end,
                path=source.path,
                line_start=mark.line_start,
                line_end=mark.line_end,
                excerpt="\n".join(lines[first:last]),
            )
        )
    evidence = _Evidence(sources)
    unsupported = [
        (block.start, block.end)
        for index, block in enumerate(blocks)
        if index not in supported and _states_something(block, text, evidence)
    ]
    return CheckedAnswer(
        outcome="partly_supported" if unsupported else "answered",
        text=text,
        citations=citations,
        unsupported_spans=unsupported,
        removed=removed,
        unsupported_blocks=len(unsupported),
        truncated=truncated,
    )
