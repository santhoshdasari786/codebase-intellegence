"""Results of parsing, and shared tree-sitter helpers.

Syntax trees are only read; nothing from a repository is imported or run.
The tree is read with loops rather than recursion, because nesting in a file is unbounded.
"""

from functools import cache
from typing import Literal, Protocol

import tree_sitter_javascript
import tree_sitter_python
import tree_sitter_typescript
from pydantic import BaseModel, ConfigDict, Field
from tree_sitter import Language, Node, Parser

from app.repositories.models import ParseStatus

Grammar = Literal["python", "javascript", "typescript", "tsx"]
SymbolKind = Literal[
    "module", "class", "function", "method", "interface", "type", "enum", "constant"
]
MAX_SIGNATURE_CHARS = 300
_SIGNATURE_BYTES = 2_000


class _Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ParsedSymbol(_Record):
    name: str
    qualified_name: str
    kind: SymbolKind
    # Position of the enclosing symbol in the same list.
    parent: int | None = None
    signature: str
    line_start: int
    line_end: int


class ParsedImport(_Record):
    target: str
    # Names taken from the target, as in `from target import a, b`.
    names: list[str] = Field(default_factory=list[str])
    # False when the target is only known when the program runs.
    literal: bool = True
    line_start: int
    line_end: int


class ParsedFile(_Record):
    symbols: list[ParsedSymbol] = Field(default_factory=list[ParsedSymbol])
    imports: list[ParsedImport] = Field(default_factory=list[ParsedImport])
    parse_status: ParseStatus


class LanguageParser(Protocol):
    def parse(self, path: str, content: str) -> ParsedFile: ...


@cache
def language(grammar: Grammar) -> Language:
    match grammar:
        case "python":
            return Language(tree_sitter_python.language())
        case "javascript":
            return Language(tree_sitter_javascript.language())
        case "typescript":
            return Language(tree_sitter_typescript.language_typescript())
        case "tsx":
            return Language(tree_sitter_typescript.language_tsx())


def parse_tree(grammar: Grammar, source: bytes) -> Node:
    # A parser object is not shared between threads, so one is made for each file.
    return Parser(language(grammar)).parse(source).root_node


class Tree:
    """Every named node in source order, with its parent and the sibling before it.

    One pass collects them. Asking tree-sitter for a parent or a sibling costs more
    the deeper or wider the file is, and its queries are quadratic on broken input.
    """

    def __init__(self, root: Node) -> None:
        self.root = root
        self.nodes: list[Node] = []
        self._parents: dict[int, Node] = {}
        self._before: dict[int, Node] = {}
        stack = [root]
        while stack:
            node = stack.pop()
            self.nodes.append(node)
            children = node.named_children
            previous: Node | None = None
            for child in children:
                self._parents[child.id] = node
                if previous is not None:
                    self._before[child.id] = previous
                previous = child
            stack.extend(reversed(children))

    def parent(self, node: Node) -> Node | None:
        return self._parents.get(node.id)

    def previous(self, node: Node) -> Node | None:
        return self._before.get(node.id)


def text(node: Node | None) -> str:
    if node is None or node.text is None:
        return ""
    return node.text.decode("utf-8", errors="replace")


def lines(node: Node) -> tuple[int, int]:
    """1-based first and last line, both included."""

    start = node.start_point.row
    end = node.end_point.row
    # A node ending right after a newline does not occupy the next line.
    if node.end_point.column == 0 and end > start:
        end -= 1
    return start + 1, end + 1


def signature(source: bytes, start: int, end: int) -> str:
    """The declaration on one line, from `start` up to `end`."""

    end = min(end, start + _SIGNATURE_BYTES)
    words = source[start:end].decode("utf-8", errors="replace").split()
    return " ".join(words)[:MAX_SIGNATURE_CHARS]


def first_line(source: bytes, start: int, end: int) -> str:
    newline = source.find(b"\n", start, min(end, start + _SIGNATURE_BYTES))
    return signature(source, start, end if newline == -1 else newline)


class Comments:
    """Lines holding only a comment, so a symbol can start at its leading comment."""

    def __init__(self, source: bytes, nodes: list[Node]) -> None:
        source_lines = source.split(b"\n")
        self._columns: dict[int, int] = {}
        for node in nodes:
            row, column = node.start_point.row, node.start_point.column
            if source_lines[row][:column].strip():
                continue
            for covered in range(row, node.end_point.row + 1):
                self._columns[covered] = column

    def start_of(self, node: Node) -> int:
        """The first line (1-based) of the comment block directly above `node`."""

        row = node.start_point.row
        while self._columns.get(row - 1) == node.start_point.column:
            row -= 1
        return row + 1


def status(root: Node, found_something: bool) -> ParseStatus:
    if not root.has_error:
        return "parsed"
    return "partial" if found_something else "not_parsed"
