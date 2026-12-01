"""Python symbols and imports."""

import re
from pathlib import PurePosixPath

from tree_sitter import Node

from app.analysis.parsers.base import (
    Comments,
    ParsedFile,
    ParsedImport,
    ParsedSymbol,
    SymbolKind,
    Tree,
    first_line,
    lines,
    parse_tree,
    signature,
    status,
    text,
)

_CONSTANT_NAME = re.compile(r"_*[A-Z][A-Z0-9_]*")
_DEFINITIONS = ("function_definition", "class_definition")
_IMPORTS = ("import_statement", "import_from_statement", "future_import_statement")


def _module(path: str, line_count: int) -> ParsedSymbol:
    pure = PurePosixPath(path)
    parts = [*pure.parts[:-1], pure.stem]
    if parts[-1] == "__init__" and len(parts) > 1:
        parts.pop()
    return ParsedSymbol(
        name=parts[-1],
        qualified_name=".".join(parts),
        kind="module",
        signature=f"module {'.'.join(parts)}",
        line_start=1,
        line_end=line_count,
    )


def _enclosing(tree: Tree, node: Node) -> Node | None:
    parent = tree.parent(node)
    while parent is not None and parent.type not in _DEFINITIONS:
        parent = tree.parent(parent)
    return parent


def _name_of(node: Node) -> str:
    """The dotted name of an import, without any alias."""

    if node.type == "aliased_import":
        return text(node.child_by_field_name("name"))
    return text(node)


def _imports(node: Node) -> list[ParsedImport]:
    start, end = lines(node)
    names = [_name_of(child) for child in node.children_by_field_name("name")]
    if node.type == "import_statement":
        return [ParsedImport(target=name, line_start=start, line_end=end) for name in names]
    if node.type == "future_import_statement":
        return [ParsedImport(target="__future__", line_start=start, line_end=end)]
    target = text(node.child_by_field_name("module_name"))
    return [ParsedImport(target=target, names=names, line_start=start, line_end=end)]


class PythonParser:
    def parse(self, path: str, content: str) -> ParsedFile:
        source = content.encode()
        tree = Tree(parse_tree("python", source))
        comments = Comments(source, [node for node in tree.nodes if node.type == "comment"])

        symbols: list[ParsedSymbol] = []
        positions: dict[int, int] = {}
        imports: list[ParsedImport] = []
        # Definitions that are functions or lie inside one, whose names are local.
        in_function: set[int] = set()

        def add(node: Node, name: str, kind: SymbolKind, outer: Node, sign: str) -> None:
            enclosing = _enclosing(tree, node)
            parent = None if enclosing is None else positions.get(enclosing.id)
            qualified = name if parent is None else f"{symbols[parent].qualified_name}.{name}"
            positions[node.id] = len(symbols)
            symbols.append(
                ParsedSymbol(
                    name=name,
                    qualified_name=qualified,
                    kind=kind,
                    parent=parent,
                    signature=sign,
                    line_start=comments.start_of(outer),
                    line_end=lines(node)[1],
                )
            )

        for node in tree.nodes:
            if node.type in _IMPORTS:
                imports.extend(_imports(node))
            elif node.type in _DEFINITIONS:
                enclosing = _enclosing(tree, node)
                if node.type == "function_definition" or (
                    enclosing is not None and enclosing.id in in_function
                ):
                    in_function.add(node.id)
                name = text(node.child_by_field_name("name"))
                body = node.child_by_field_name("body")
                if not name or body is None:
                    continue
                outer = node
                above = tree.parent(node)
                if above is not None and above.type == "decorated_definition":
                    outer = above
                kind: SymbolKind = "class"
                if node.type == "function_definition":
                    in_class = enclosing is not None and enclosing.type == "class_definition"
                    kind = "method" if in_class else "function"
                add(node, name, kind, outer, signature(source, node.start_byte, body.start_byte))
            elif node.type == "assignment" and node.child_by_field_name("right") is not None:
                left = node.child_by_field_name("left")
                if left is None or left.type != "identifier":
                    continue
                name = text(left)
                if not _CONSTANT_NAME.fullmatch(name):
                    continue
                enclosing = _enclosing(tree, node)
                if enclosing is None or enclosing.id not in in_function:
                    add(
                        node,
                        name,
                        "constant",
                        node,
                        first_line(source, node.start_byte, node.end_byte),
                    )

        parse_status = status(tree.root, bool(symbols or imports))
        line_count = content.count("\n") + (1 if content and not content.endswith("\n") else 0)
        if line_count and parse_status != "not_parsed":
            # The module comes first, so positions of the other symbols move along.
            symbols = [
                _module(path, line_count),
                *(
                    s if s.parent is None else s.model_copy(update={"parent": s.parent + 1})
                    for s in symbols
                ),
            ]
        return ParsedFile(symbols=symbols, imports=imports, parse_status=parse_status)
