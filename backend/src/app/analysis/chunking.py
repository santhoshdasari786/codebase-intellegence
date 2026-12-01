"""Split a file into pieces along its structure, keeping exact line ranges."""

import re
from collections.abc import Iterator
from itertools import accumulate, pairwise

from pydantic import BaseModel, ConfigDict

from app.analysis.parsers import PARSED_LANGUAGES
from app.analysis.parsers.base import ParsedSymbol, SymbolKind
from app.repositories.models import FileKind, ParseStatus

CHARS_PER_TOKEN = 4
MAX_TOKENS = 1_500
# A class this small is kept in one piece.
CLASS_WHOLE_TOKENS = 400
WINDOW_LINES = 80
OVERLAP_LINES = 10
# Keeps one very long line within the embedding service's limit.
MAX_EMBED_CHARS = 24_000

_UNITS = frozenset({"class", "function", "method", "interface", "type", "enum"})
_MARKDOWN = frozenset({"md", "mdx"})
_HEADING = re.compile(r"#{1,6}\s")
_FENCE = ("```", "~~~")


class Chunk(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    line_start: int
    line_end: int
    content: str
    token_estimate: int
    language: str
    file_kind: FileKind
    # Position of the symbol in the file's list, when the piece belongs to one.
    symbol: int | None = None
    symbol_name: str | None = None
    symbol_kind: SymbolKind | None = None


class _File:
    def __init__(
        self, content: str, language: str, kind: FileKind, symbols: list[ParsedSymbol]
    ) -> None:
        self.lines = content.split("\n")
        if content.endswith("\n"):
            self.lines.pop()
        self.language = language
        self.kind: FileKind = kind
        self.symbols = symbols
        # Characters before each line, so the size of any range costs nothing.
        self.sizes = list(accumulate((len(line) + 1 for line in self.lines), initial=0))

    def tokens(self, first: int, last: int) -> int:
        return (self.sizes[last] - self.sizes[first - 1] - 1) // CHARS_PER_TOKEN

    def indent(self, line: int) -> int:
        text = self.lines[line - 1]
        return len(text) - len(text.lstrip())

    def blank(self, line: int) -> bool:
        return not self.lines[line - 1].strip()

    def piece(self, first: int, last: int, symbol: int | None) -> Iterator[Chunk]:
        """The lines without blank edges, as one piece."""

        while first <= last and self.blank(first):
            first += 1
        while last >= first and self.blank(last):
            last -= 1
        if first > last:
            return
        content = "\n".join(self.lines[first - 1 : last])
        found = None if symbol is None else self.symbols[symbol]
        yield Chunk(
            line_start=first,
            line_end=last,
            content=content,
            token_estimate=max(1, len(content) // CHARS_PER_TOKEN),
            language=self.language,
            file_kind=self.kind,
            symbol=symbol,
            symbol_name=None if found is None else found.name,
            symbol_kind=None if found is None else found.kind,
        )

    def unit(self, first: int, last: int, symbol: int | None) -> Iterator[Chunk]:
        """One piece, or several if it is over the size limit.

        It is divided before statements at the outermost level inside it; a part that
        is still too large is cut into overlapping line windows.
        """

        if self.tokens(first, last) <= MAX_TOKENS:
            yield from self.piece(first, last, symbol)
            return
        outer = self.indent(first)
        inner = [
            self.indent(n)
            for n in range(first + 1, last + 1)
            if not self.blank(n) and self.indent(n) > outer
        ]
        level = min(inner) if inner else outer
        starts = [
            n for n in range(first + 1, last + 1) if not self.blank(n) and self.indent(n) == level
        ]
        edges = [first, *starts, last + 1]
        packed = first
        for start, following in pairwise(edges):
            end = following - 1
            if self.tokens(packed, end) <= MAX_TOKENS:
                continue
            if start > packed:
                yield from self.piece(packed, start - 1, symbol)
            packed = start
            if self.tokens(start, end) > MAX_TOKENS:
                yield from self.windows(start, end, symbol)
                packed = following
        if packed <= last:
            yield from self.piece(packed, last, symbol)

    def windows(self, first: int, last: int, symbol: int | None = None) -> Iterator[Chunk]:
        start = first
        while start <= last:
            end = min(start + WINDOW_LINES - 1, last)
            while end > start and self.tokens(start, end) > MAX_TOKENS:
                end -= 1
            yield from self.piece(start, end, symbol)
            if end >= last:
                return
            start = max(end - OVERLAP_LINES + 1, start + 1)

    def headings(self) -> Iterator[Chunk]:
        starts = [1]
        fenced = False
        for number, line in enumerate(self.lines, 1):
            stripped = line.lstrip()
            if stripped.startswith(_FENCE):
                fenced = not fenced
            elif not fenced and number > 1 and _HEADING.match(line):
                starts.append(number)
        for start, following in zip(starts, [*starts[1:], len(self.lines) + 1], strict=True):
            yield from self.unit(start, following - 1, None)

    def structure(self) -> Iterator[Chunk]:
        units = sorted(
            (index for index, s in enumerate(self.symbols) if s.kind in _UNITS),
            key=lambda i: (self.symbols[i].line_start, -self.symbols[i].line_end),
        )
        # Which units lie directly inside which; None holds the outermost ones.
        inside: dict[int | None, list[int]] = {}
        open_units: list[int] = []
        for index in units:
            start = self.symbols[index].line_start
            while open_units and self.symbols[open_units[-1]].line_end < start:
                open_units.pop()
            inside.setdefault(open_units[-1] if open_units else None, []).append(index)
            open_units.append(index)

        module = next((i for i, s in enumerate(self.symbols) if s.kind == "module"), None)
        yield from self.region(1, len(self.lines), module, inside.get(None, []), inside)

    def region(
        self,
        first: int,
        last: int,
        owner: int | None,
        members: list[int],
        inside: dict[int | None, list[int]],
    ) -> Iterator[Chunk]:
        """The members of a file or large class, with the code between them."""

        position = first
        # A class holding classes holding classes is followed with a stack, not recursion.
        stack = [(position, last, owner, iter(members))]
        while stack:
            position, last, owner, remaining = stack.pop()
            for index in remaining:
                symbol = self.symbols[index]
                start, end = symbol.line_start, min(symbol.line_end, len(self.lines))
                if start < position:
                    continue
                if start > position:
                    yield from self.unit(position, start - 1, owner)
                position = end + 1
                large_class = (
                    symbol.kind == "class"
                    and inside.get(index)
                    and self.tokens(start, end) > CLASS_WHOLE_TOKENS
                )
                if large_class:
                    stack.append((position, last, owner, remaining))
                    stack.append((start, end, index, iter(inside[index])))
                    break
                yield from self.unit(start, end, index)
            else:
                if position <= last:
                    yield from self.unit(position, last, owner)


def chunk_file(
    *,
    language: str,
    kind: FileKind,
    content: str,
    symbols: list[ParsedSymbol],
    parse_status: ParseStatus,
) -> list[Chunk]:
    file = _File(content, language, kind, symbols)
    if not file.lines:
        return []
    if language in PARSED_LANGUAGES and parse_status != "not_parsed":
        return list(file.structure())
    if language in _MARKDOWN:
        return list(file.headings())
    return list(file.windows(1, len(file.lines)))


def embedding_text(path: str, chunk: Chunk) -> str:
    """The piece with a header naming it. The header is not part of the cited lines."""

    header = [f"File: {path}", f"Language: {chunk.language}"]
    if chunk.symbol_kind and chunk.symbol_name:
        header.append(f"{chunk.symbol_kind}: {chunk.symbol_name}")
    return ("\n".join(header) + "\n\n" + chunk.content)[:MAX_EMBED_CHARS]
