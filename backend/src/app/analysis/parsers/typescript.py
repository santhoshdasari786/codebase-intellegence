"""TypeScript, TSX and JavaScript symbols and imports."""

from pathlib import PurePosixPath

from tree_sitter import Node

from app.analysis.parsers.base import (
    Comments,
    Grammar,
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

_GRAMMARS: dict[str, Grammar] = {".ts": "typescript", ".tsx": "tsx"}
_FUNCTIONS = frozenset({"arrow_function", "function_expression", "generator_function", "function"})
_CLASSES = frozenset({"class", "class_expression"})
# Calls that wrap a component and keep it a component.
_WRAPPERS = frozenset({"memo", "forwardRef", "React.memo", "React.forwardRef", "observer"})
# Node types of declarations that carry their own name.
_NAMED: dict[str, SymbolKind] = {
    "function_declaration": "function",
    "generator_function_declaration": "function",
    "class_declaration": "class",
    "abstract_class_declaration": "class",
    "interface_declaration": "interface",
    "type_alias_declaration": "type",
    "enum_declaration": "enum",
}
_MEMBERS = frozenset({"method_definition", "field_definition", "public_field_definition"})


def string_value(node: Node | None) -> str | None:
    """The text of a string or plain template, or None if it is only known at run time."""

    if node is None:
        return None
    if node.type == "string":
        return text(node)[1:-1]
    if node.type == "template_string" and not any(
        child.type == "template_substitution" for child in node.named_children
    ):
        return text(node)[1:-1]
    return None


def _is_const(declaration: Node) -> bool:
    # Only the first token is read; copying the whole statement for each name is slow.
    return declaration.child_count > 0 and declaration.child(0).type == "const"


def _wrapped_function(call: Node) -> Node | None:
    if text(call.child_by_field_name("function")) not in _WRAPPERS:
        return None
    arguments = call.child_by_field_name("arguments")
    if arguments is None:
        return None
    return next((c for c in arguments.named_children if c.type in _FUNCTIONS), None)


def _signature_start(node: Node) -> int:
    """Where the declaration begins once decorators are passed over."""

    for child in node.children:
        if child.type != "decorator":
            return child.start_byte
    return node.start_byte


def _import(node: Node) -> ParsedImport | None:
    start, end = lines(node)
    if node.type in ("import_statement", "export_statement"):
        source = node.child_by_field_name("source")
        if source is None:
            # TypeScript's `import name = require("x")`.
            clause = next(
                (c for c in node.named_children if c.type == "import_require_clause"), None
            )
            source = None if clause is None else clause.child_by_field_name("source")
        target = string_value(source)
        if target is None:
            return None
        return ParsedImport(target=target, line_start=start, line_end=end)
    called = node.child_by_field_name("function")
    if called is None or not (
        called.type == "import" or (called.type == "identifier" and text(called) == "require")
    ):
        return None
    arguments = node.child_by_field_name("arguments")
    argument = None if arguments is None else next(iter(arguments.named_children), None)
    if argument is None:
        return None
    target = string_value(argument)
    return ParsedImport(
        target=text(argument) if target is None else target,
        literal=target is not None,
        line_start=start,
        line_end=end,
    )


class _Collector:
    def __init__(self, tree: Tree, source: bytes, comments: Comments) -> None:
        self.tree = tree
        self.source = source
        self.comments = comments
        self.symbols: list[ParsedSymbol] = []
        # Syntax nodes that stand for a symbol, to find the parents of nested ones.
        self.positions: dict[int, int] = {}
        # Per declaration: its first declarator, and whether there is only one.
        self._declarators: dict[int, tuple[int, bool]] = {}

    def exported(self, node: Node) -> Node:
        parent = self.tree.parent(node)
        return parent if parent is not None and parent.type == "export_statement" else node

    def add(
        self,
        nodes: list[Node],
        name: str,
        kind: SymbolKind,
        *,
        start: Node,
        end: Node,
        sign: str,
    ) -> None:
        parent = None
        above = self.tree.parent(nodes[0])
        while above is not None and parent is None:
            parent = self.positions.get(above.id)
            above = self.tree.parent(above)
        qualified = name if parent is None else f"{self.symbols[parent].qualified_name}.{name}"
        for node in nodes:
            self.positions[node.id] = len(self.symbols)
        self.symbols.append(
            ParsedSymbol(
                name=name,
                qualified_name=qualified,
                kind=kind,
                parent=parent,
                signature=sign,
                line_start=self.comments.start_of(start),
                line_end=lines(end)[1],
            )
        )

    def up_to_body(self, begin: int, node: Node, body: Node | None) -> str:
        if body is None:
            return first_line(self.source, begin, node.end_byte)
        return signature(self.source, begin, body.start_byte)

    def declaration(self, node: Node) -> None:
        name = text(node.child_by_field_name("name"))
        if not name:
            return
        outer = self.exported(node)
        kind = _NAMED[node.type]
        body = None if kind in ("type", "enum") else node.child_by_field_name("body")
        sign = self.up_to_body(_signature_start(outer), node, body)
        self.add([node], name, kind, start=outer, end=outer, sign=sign)

    def member(self, node: Node) -> None:
        above = self.tree.parent(node)
        if above is None or above.type != "class_body":
            return
        field = node.type != "method_definition"
        value = node.child_by_field_name("value")
        if field and (value is None or value.type not in _FUNCTIONS):
            return
        named = node.child_by_field_name("name") or node.child_by_field_name("property")
        name = text(named)
        if not name:
            return
        # Decorators stand before the method, as its siblings.
        start = node
        while (before := self.tree.previous(start)) is not None and before.type == "decorator":
            start = before
        holder = value if field and value is not None else node
        body = holder.child_by_field_name("body")
        sign = self.up_to_body(_signature_start(node), node, body)
        nodes = [node] if holder is node else [node, holder]
        self.add(nodes, name, "method", start=start, end=node, sign=sign)

    def variable(self, node: Node) -> None:
        identifier = node.child_by_field_name("name")
        declaration = self.tree.parent(node)
        if identifier is None or identifier.type != "identifier" or declaration is None:
            return
        value = node.child_by_field_name("value")
        outer = self.exported(declaration)
        kind: SymbolKind
        holder = value
        if value is not None and value.type in _FUNCTIONS:
            kind = "function"
        elif value is not None and value.type in _CLASSES:
            kind = "class"
        elif value is not None and value.type == "call_expression" and _wrapped_function(value):
            kind, holder = "function", _wrapped_function(value)
        elif outer is not declaration and _is_const(declaration):
            kind, holder = "constant", None
        else:
            return
        first, alone = self.declarator_position(declaration, node)
        start = outer if first else node
        end = outer if alone else node
        body = None if holder is None else holder.child_by_field_name("body")
        sign = self.up_to_body(start.start_byte, node, body)
        nodes = [node] if value is None else [node, value]
        if holder is not None and holder is not value:
            nodes.append(holder)
        self.add(nodes, text(identifier), kind, start=start, end=end, sign=sign)

    def declarator_position(self, declaration: Node, node: Node) -> tuple[bool, bool]:
        """Whether `node` is the first declarator of its statement, and the only one."""

        if declaration.id not in self._declarators:
            found = [c for c in declaration.named_children if c.type == "variable_declarator"]
            self._declarators[declaration.id] = (found[0].id, len(found) == 1)
        first, alone = self._declarators[declaration.id]
        return first == node.id, alone

    def export_assignment(self, node: Node) -> None:
        """CommonJS: `exports.name = function () {}`."""

        left = node.child_by_field_name("left")
        right = node.child_by_field_name("right")
        if left is None or right is None or left.type != "member_expression":
            return
        if not text(left).startswith(("exports.", "module.exports.")):
            return
        if right.type not in _FUNCTIONS | _CLASSES:
            return
        name = text(left.child_by_field_name("property"))
        outer = self.tree.parent(node) or node
        kind: SymbolKind = "class" if right.type in _CLASSES else "function"
        sign = self.up_to_body(node.start_byte, node, right.child_by_field_name("body"))
        self.add([node, right], name, kind, start=outer, end=outer, sign=sign)


class ScriptParser:
    def parse(self, path: str, content: str) -> ParsedFile:
        grammar = _GRAMMARS.get(PurePosixPath(path).suffix.lower(), "javascript")
        source = content.encode()
        tree = Tree(parse_tree(grammar, source))
        comments = Comments(source, [node for node in tree.nodes if node.type == "comment"])
        collector = _Collector(tree, source, comments)
        imports: list[ParsedImport] = []

        for node in tree.nodes:
            if node.type in _NAMED:
                collector.declaration(node)
            elif node.type in _MEMBERS:
                collector.member(node)
            elif node.type == "variable_declarator":
                collector.variable(node)
            elif node.type == "assignment_expression":
                collector.export_assignment(node)
            elif node.type in ("import_statement", "export_statement", "call_expression"):
                parsed = _import(node)
                if parsed is not None:
                    imports.append(parsed)

        return ParsedFile(
            symbols=collector.symbols,
            imports=imports,
            parse_status=status(tree.root, bool(collector.symbols or imports)),
        )
