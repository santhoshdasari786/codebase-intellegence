"""FastAPI and Flask routes."""

from tree_sitter import Node

from app.analysis.endpoints.models import (
    Binding,
    Framework,
    Mount,
    Route,
    RouteFacts,
    RouterDef,
)
from app.analysis.parsers.base import Tree, lines, parse_tree, text

_VERBS = frozenset({"get", "post", "put", "patch", "delete", "head", "options", "trace"})
_ROUTE_DECORATORS = _VERBS | {"route", "api_route"}
_CALL_STYLE = frozenset({"include_router", "register_blueprint", "add_api_route", "add_url_rule"})
_CONSTRUCTORS: dict[str, tuple[Framework, bool, str]] = {
    # name: framework, whether it is an application, the keyword holding its prefix
    "FastAPI": ("fastapi", True, "root_path"),
    "APIRouter": ("fastapi", False, "prefix"),
    "Flask": ("flask", True, ""),
    "Blueprint": ("flask", False, "url_prefix"),
}


def literal(node: Node | None) -> str | None:
    """The value of a string written out in full, or None."""

    if node is None:
        return None
    if node.type == "concatenated_string":
        parts = [literal(child) for child in node.named_children]
        return None if any(p is None for p in parts) else "".join(p or "" for p in parts)
    if node.type != "string":
        return None
    if any(child.type == "interpolation" for child in node.named_children):
        return None
    return "".join(
        text(child)
        for child in node.named_children
        if child.type in ("string_content", "escape_sequence")
    )


def _arguments(call: Node) -> tuple[list[Node], dict[str, Node]]:
    positional: list[Node] = []
    keywords: dict[str, Node] = {}
    arguments = call.child_by_field_name("arguments")
    for child in [] if arguments is None else arguments.named_children:
        if child.type == "keyword_argument":
            value = child.child_by_field_name("value")
            if value is not None:
                keywords[text(child.child_by_field_name("name"))] = value
        elif child.type != "comment":
            positional.append(child)
    return positional, keywords


def _argument(call: Node, position: int, *names: str) -> Node | None:
    positional, keywords = _arguments(call)
    for name in names:
        if name in keywords:
            return keywords[name]
    return positional[position] if len(positional) > position else None


def _methods(call: Node, default: str) -> tuple[list[str], bool]:
    value = _arguments(call)[1].get("methods")
    if value is None:
        return [default], True
    if value.type in ("list", "tuple", "set"):
        found = [literal(child) for child in value.named_children]
        if found and all(found):
            return [method.upper() for method in found if method], True
    return ["UNKNOWN"], False


def _reference(node: Node | None) -> str:
    return text(node) if node is not None and node.type in ("identifier", "attribute") else ""


class _Extractor:
    def __init__(self) -> None:
        self.frameworks: set[Framework] = set()
        self.objects: dict[str, RouterDef] = {}
        self.routes: list[Route] = []
        self.mounts: list[Mount] = []
        self.bindings: dict[str, Binding] = {}

    def import_statement(self, node: Node) -> None:
        for child in node.children_by_field_name("name"):
            if child.type == "aliased_import":
                module = text(child.child_by_field_name("name"))
                local = text(child.child_by_field_name("alias"))
            else:
                module = local = text(child)
            self.bindings[local] = Binding(module=module)
            self._framework(module)

    def import_from(self, node: Node) -> None:
        module = text(node.child_by_field_name("module_name"))
        self._framework(module)
        for child in node.children_by_field_name("name"):
            if child.type == "aliased_import":
                name = text(child.child_by_field_name("name"))
                local = text(child.child_by_field_name("alias"))
            else:
                name = local = text(child)
            self.bindings[local] = Binding(module=module, name=name)

    def _framework(self, module: str) -> None:
        root = module.split(".", 1)[0]
        if root == "fastapi":
            self.frameworks.add("fastapi")
        elif root == "flask":
            self.frameworks.add("flask")

    def assignment(self, node: Node) -> None:
        left = node.child_by_field_name("left")
        right = node.child_by_field_name("right")
        if left is None or right is None or left.type != "identifier" or right.type != "call":
            return
        called = text(right.child_by_field_name("function")).rsplit(".", 1)[-1]
        if called not in _CONSTRUCTORS:
            return
        framework, is_app, keyword = _CONSTRUCTORS[called]
        if framework not in self.frameworks:
            return
        value = _arguments(right)[1].get(keyword) if keyword and not is_app else None
        prefix = literal(value)
        self.objects[text(left)] = RouterDef(
            framework=framework,
            is_app=is_app,
            prefix=prefix or "",
            dynamic=value is not None and prefix is None,
        )

    def _route(
        self,
        owner: str,
        path_node: Node | None,
        methods: tuple[list[str], bool],
        handler: str,
        span: Node,
    ) -> None:
        if path_node is None:
            return
        path = literal(path_node)
        start, end = lines(span)
        known = owner in self.objects
        # An object defined elsewhere counts only if the path looks like one.
        likely = known or (bool(self.frameworks) and path is not None and path.startswith("/"))
        if not likely and owner not in self.bindings:
            return
        self.routes.append(
            Route(
                object=owner,
                methods=methods[0],
                path=text(path_node) if path is None else path,
                literal_path=path is not None,
                literal_methods=methods[1],
                handler=handler,
                line_start=start,
                line_end=end,
                likely=likely,
            )
        )

    def decorated(self, node: Node) -> None:
        definition = node.child_by_field_name("definition")
        if definition is None:
            return
        handler = text(definition.child_by_field_name("name"))
        for decorator in node.named_children:
            call = next(iter(decorator.named_children), None)
            if decorator.type != "decorator" or call is None or call.type != "call":
                continue
            function = call.child_by_field_name("function")
            if function is None or function.type != "attribute":
                continue
            verb = text(function.child_by_field_name("attribute"))
            if verb not in _ROUTE_DECORATORS:
                continue
            default = verb.upper() if verb in _VERBS else "GET"
            methods = ([default], True) if verb in _VERBS else _methods(call, default)
            owner = _reference(function.child_by_field_name("object"))
            path = _argument(call, 0, "path", "rule")
            self._route(owner, path, methods, handler, node)

    def call(self, node: Node) -> None:
        function = node.child_by_field_name("function")
        if function is None or function.type != "attribute":
            return
        verb = text(function.child_by_field_name("attribute"))
        if verb not in _CALL_STYLE:
            return
        owner = _reference(function.child_by_field_name("object"))
        if not owner:
            return
        if verb in ("include_router", "register_blueprint"):
            child = _reference(_argument(node, 0, "router", "blueprint"))
            keyword = "prefix" if verb == "include_router" else "url_prefix"
            value = _arguments(node)[1].get(keyword)
            prefix = literal(value)
            if child:
                self.mounts.append(
                    Mount(
                        parent=owner,
                        child=child,
                        prefix=prefix,
                        dynamic=value is not None and prefix is None,
                    )
                )
        elif verb == "add_api_route":
            handler = _reference(_argument(node, 1, "endpoint"))
            self._route(owner, _argument(node, 0, "path"), _methods(node, "GET"), handler, node)
        elif verb == "add_url_rule":
            handler = _reference(_argument(node, 2, "view_func"))
            self._route(owner, _argument(node, 0, "rule"), _methods(node, "GET"), handler, node)


def python_routes(content: str) -> RouteFacts:
    tree = Tree(parse_tree("python", content.encode()))
    extractor = _Extractor()
    calls: list[Node] = []
    decorated: list[Node] = []
    for node in tree.nodes:
        match node.type:
            case "import_statement":
                extractor.import_statement(node)
            case "import_from_statement":
                extractor.import_from(node)
            case "assignment":
                extractor.assignment(node)
            case "decorated_definition":
                decorated.append(node)
            case "call":
                calls.append(node)
            case _:
                pass
    # Objects and imports are all known before routes are judged.
    for node in decorated:
        extractor.decorated(node)
    for node in calls:
        extractor.call(node)
    return RouteFacts(
        frameworks=sorted(extractor.frameworks),
        objects=extractor.objects,
        routes=extractor.routes,
        mounts=extractor.mounts,
        bindings=extractor.bindings,
    )
