"""Express routes in JavaScript and TypeScript."""

from pathlib import PurePosixPath

from tree_sitter import Node

from app.analysis.endpoints.models import Binding, Mount, Route, RouteFacts, RouterDef
from app.analysis.parsers.base import Grammar, Tree, lines, parse_tree, text
from app.analysis.parsers.typescript import string_value

_VERBS = frozenset({"get", "post", "put", "patch", "delete", "head", "options", "all"})
_USUAL_NAMES = frozenset({"app", "router"})
_FUNCTIONS = frozenset({"arrow_function", "function_expression", "generator_function", "function"})
# The longest `route().get().post()` chain followed back to its path.
MAX_CHAIN = 50
_PATHS = frozenset({"string", "template_string", "array", "regex"})
_GRAMMARS: dict[str, Grammar] = {".ts": "typescript", ".tsx": "tsx"}


def _arguments(call: Node) -> list[Node]:
    arguments = call.child_by_field_name("arguments")
    if arguments is None:
        return []
    return [child for child in arguments.named_children if child.type != "comment"]


def _required(node: Node | None) -> str | None:
    """The module of a `require("x")` call."""

    if node is None or node.type != "call_expression":
        return None
    if text(node.child_by_field_name("function")) != "require":
        return None
    return string_value(next(iter(_arguments(node)), None))


def _handler(node: Node) -> str:
    if node.type in ("identifier", "member_expression"):
        return text(node)
    if node.type in _FUNCTIONS:
        return text(node.child_by_field_name("name"))
    return ""


class _Extractor:
    def __init__(self, tree: Tree) -> None:
        self.tree = tree
        self.uses_express = False
        self.objects: dict[str, RouterDef] = {}
        self.routes: list[Route] = []
        self.mounts: list[Mount] = []
        self.bindings: dict[str, Binding] = {}
        self.exports: dict[str, str] = {}
        # Local names holding a value worked out when the program runs.
        self.values: set[str] = set()

    def _bind(self, local: str, module: str, name: str) -> None:
        self.bindings[local] = Binding(module=module, name=name)
        if module == "express":
            self.uses_express = True

    def import_statement(self, node: Node) -> None:
        module = string_value(node.child_by_field_name("source"))
        if module is None:
            return
        if module == "express":
            self.uses_express = True
        for clause in (c for c in node.named_children if c.type == "import_clause"):
            for part in clause.named_children:
                if part.type == "identifier":
                    self._bind(text(part), module, "default")
                elif part.type == "namespace_import":
                    self._bind(text(next(iter(part.named_children), None)), module, "*")
                elif part.type == "named_imports":
                    for item in part.named_children:
                        name = text(item.child_by_field_name("name"))
                        alias = item.child_by_field_name("alias")
                        self._bind(text(alias) if alias else name, module, name)

    def variable(self, node: Node) -> None:
        target = node.child_by_field_name("name")
        value = node.child_by_field_name("value")
        if target is None or value is None:
            return
        module = _required(value)
        if module is not None:
            if target.type == "identifier":
                self._bind(text(target), module, "default")
            elif target.type == "object_pattern":
                for item in target.named_children:
                    key = item.child_by_field_name("key") or item
                    local = item.child_by_field_name("value") or item
                    self._bind(text(local), module, text(key))
            return
        if target.type != "identifier":
            return
        name = text(target)
        if value.type == "call_expression" and self._constructs(value, name):
            declaration = self.tree.parent(node)
            holder = None if declaration is None else self.tree.parent(declaration)
            if holder is not None and holder.type == "export_statement":
                self.exports[name] = name
        elif value.type not in _FUNCTIONS | {"call_expression"}:
            self.values.add(name)

    def _constructs(self, call: Node, name: str) -> bool:
        called = text(call.child_by_field_name("function"))
        head, _, tail = called.partition(".")
        binding = self.bindings.get(head)
        if binding is None or binding.module != "express":
            return False
        if not tail and binding.name == "default":
            self.objects[name] = RouterDef(framework="express", is_app=True)
            return True
        if tail == "Router" or (not tail and binding.name == "Router"):
            self.objects[name] = RouterDef(framework="express", is_app=False)
            return True
        return False

    def export_statement(self, node: Node) -> None:
        value = node.child_by_field_name("value")
        if value is not None and value.type == "identifier":
            self.exports["default"] = text(value)
        for clause in (c for c in node.named_children if c.type == "export_clause"):
            for item in clause.named_children:
                name = text(item.child_by_field_name("name"))
                alias = item.child_by_field_name("alias")
                self.exports[text(alias) if alias else name] = name

    def assignment(self, node: Node) -> None:
        left = text(node.child_by_field_name("left"))
        right = node.child_by_field_name("right")
        if right is None or right.type != "identifier":
            return
        if left == "module.exports":
            self.exports["default"] = text(right)
        elif left.startswith(("exports.", "module.exports.")):
            self.exports[left.rsplit(".", 1)[-1]] = text(right)

    def call(self, node: Node) -> None:
        function = node.child_by_field_name("function")
        if function is None or function.type != "member_expression":
            return
        verb = text(function.child_by_field_name("property"))
        owner = function.child_by_field_name("object")
        if owner is None:
            return
        if verb == "use" and owner.type == "identifier":
            self._use(text(owner), _arguments(node))
        elif verb in _VERBS:
            if owner.type == "identifier":
                arguments = _arguments(node)
                # `app.get("name")` with one argument reads a setting.
                if len(arguments) >= 2 and arguments[0].type in _PATHS:
                    self._add(text(owner), arguments[0], verb, arguments[-1], node)
            else:
                self._chained(owner, verb, node)

    def _chained(self, owner: Node, verb: str, node: Node) -> None:
        """`router.route("/x").get(a).post(b)`."""

        current: Node | None = owner
        for _ in range(MAX_CHAIN):
            if current is None or current.type != "call_expression":
                return
            function = current.child_by_field_name("function")
            if function is None or function.type != "member_expression":
                return
            base = function.child_by_field_name("object")
            if text(function.child_by_field_name("property")) == "route":
                path = next(iter(_arguments(current)), None)
                arguments = _arguments(node)
                if base is not None and base.type == "identifier" and path and arguments:
                    self._add(text(base), path, verb, arguments[-1], node)
                return
            current = base

    def _add(self, owner: str, path_node: Node, verb: str, handler: Node, span: Node) -> None:
        paths = path_node.named_children if path_node.type == "array" else [path_node]
        start, end = lines(span)
        for item in paths:
            path = string_value(item)
            likely = owner in self.objects or (
                self.uses_express
                and owner in _USUAL_NAMES
                and path is not None
                and path.startswith("/")
            )
            if not likely and owner not in self.bindings:
                continue
            self.routes.append(
                Route(
                    object=owner,
                    methods=[verb.upper()],
                    path=text(item) if path is None else path,
                    literal_path=path is not None,
                    literal_methods=True,
                    handler=_handler(handler),
                    line_start=start,
                    line_end=end,
                    likely=likely,
                )
            )

    def _use(self, parent: str, arguments: list[Node]) -> None:
        if not arguments:
            return
        first = arguments[0]
        prefix: str | None = None
        dynamic = False
        children = arguments
        if len(arguments) > 1:
            if first.type in _PATHS:
                prefix = string_value(first)
                dynamic = prefix is None
                children = arguments[1:]
            elif first.type == "identifier" and text(first) in self.values:
                dynamic = True
                children = arguments[1:]
        for child in children:
            module = _required(child)
            reference = f"require:{module}" if module is not None else ""
            if child.type in ("identifier", "member_expression"):
                reference = text(child)
            if reference:
                self.mounts.append(
                    Mount(parent=parent, child=reference, prefix=prefix, dynamic=dynamic)
                )


def express_routes(path: str, content: str) -> RouteFacts:
    grammar = _GRAMMARS.get(PurePosixPath(path).suffix.lower(), "javascript")
    tree = Tree(parse_tree(grammar, content.encode()))
    extractor = _Extractor(tree)
    calls: list[Node] = []
    for node in tree.nodes:
        match node.type:
            case "import_statement":
                extractor.import_statement(node)
            case "variable_declarator":
                extractor.variable(node)
            case "export_statement":
                extractor.export_statement(node)
            case "assignment_expression":
                extractor.assignment(node)
            case "call_expression":
                calls.append(node)
            case _:
                pass
    for node in calls:
        extractor.call(node)
    return RouteFacts(
        frameworks=["express"] if extractor.uses_express else [],
        objects=extractor.objects,
        routes=extractor.routes,
        mounts=extractor.mounts,
        bindings=extractor.bindings,
        exports=extractor.exports,
    )
