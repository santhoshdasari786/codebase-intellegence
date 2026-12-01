"""Join routes with the prefixes under which their routers are mounted, across files."""

from collections.abc import Callable

from pydantic import BaseModel, ConfigDict

from app.analysis.endpoints.models import (
    UNKNOWN_PART,
    Framework,
    Mount,
    RouteFacts,
    RouterDef,
)

MAX_DEPTH = 10
# A bound on the routes one router can be listed under.
MAX_PREFIXES = 50

# (file that imports, module as written) -> file of that module, if it is in the repository.
ModuleFinder = Callable[[str, str], str | None]
Key = tuple[str, str]


class FoundEndpoint(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    framework: Framework
    method: str
    path: str
    resolved: bool
    handler: str
    file: str
    line_start: int
    line_end: int


def _join(prefix: str, path: str) -> str:
    if not prefix:
        return path
    if not path:
        return prefix
    return f"{prefix.rstrip('/')}/{path.lstrip('/')}"


class _Linker:
    def __init__(self, files: dict[str, RouteFacts], find: ModuleFinder) -> None:
        self.files = files
        self.find = find
        self.mounts: dict[Key, list[tuple[Key, Mount]]] = {}
        for file, facts in files.items():
            for mount in facts.mounts:
                child = self.resolve(file, mount.child)
                parent = self.resolve(file, mount.parent) or (file, mount.parent)
                if child is not None:
                    self.mounts.setdefault(child, []).append((parent, mount))

    def definition(self, key: Key) -> RouterDef | None:
        facts = self.files.get(key[0])
        return None if facts is None else facts.objects.get(key[1])

    def resolve(self, file: str, reference: str, depth: int = 0) -> Key | None:
        """The router object a name in `file` refers to."""

        facts = self.files.get(file)
        if facts is None or depth > MAX_DEPTH:
            return None
        if reference in facts.objects:
            return file, reference
        if reference.startswith("require:"):
            target = self.find(file, reference.removeprefix("require:"))
            return None if target is None else self._exported(target, "default", depth)
        parts = reference.split(".")
        # The longest imported name that begins the reference.
        for end in range(len(parts), 0, -1):
            binding = facts.bindings.get(".".join(parts[:end]))
            if binding is None:
                continue
            rest = parts[end:]
            if binding.name is None:
                target = self.find(file, binding.module)
                return self._member(target, rest, depth)
            if facts.frameworks == ["express"] or binding.module.startswith(("./", "../")):
                target = self.find(file, binding.module)
                if target is None:
                    return None
                if binding.name == "*":
                    return self._exported(target, ".".join(rest), depth)
                return self._exported(target, binding.name, depth)
            # Python: the name may be a sub-module, or an object inside the module.
            joiner = "" if binding.module.endswith(".") else "."
            submodule = self.find(file, f"{binding.module}{joiner}{binding.name}")
            if submodule is not None and rest:
                return self._member(submodule, rest, depth)
            target = self.find(file, binding.module)
            return self._member(target, [binding.name, *rest], depth)
        return None

    def _member(self, file: str | None, names: list[str], depth: int) -> Key | None:
        if file is None or not names:
            return None
        return self.resolve(file, ".".join(names), depth + 1)

    def _exported(self, file: str, name: str, depth: int) -> Key | None:
        facts = self.files.get(file)
        if facts is None:
            return None
        local = facts.exports.get(name)
        return None if local is None else self.resolve(file, local, depth + 1)

    def prefixes(self, key: Key, seen: frozenset[Key] = frozenset()) -> list[tuple[str, bool]]:
        """Every prefix under which the router's routes are served, and whether known."""

        own = self.definition(key)
        own_prefix = "" if own is None else own.prefix
        dynamic = own is not None and own.dynamic
        alone = [(UNKNOWN_PART if dynamic else own_prefix, not dynamic)]
        if len(seen) >= MAX_DEPTH:
            return alone
        results: list[tuple[str, bool]] = []
        for parent, mount in self.mounts.get(key, []):
            if parent in seen or parent == key:
                continue
            for above, known in self.prefixes(parent, seen | {key}):
                if own is not None and own.framework == "flask":
                    # Flask: a prefix given when registering replaces the blueprint's.
                    given = mount.prefix is not None or mount.dynamic
                    unknown = mount.dynamic if given else dynamic
                    local = (mount.prefix or "") if given else own_prefix
                    if unknown:
                        local = UNKNOWN_PART
                else:
                    unknown = mount.dynamic or dynamic
                    head = UNKNOWN_PART if mount.dynamic else mount.prefix or ""
                    local = _join(head, UNKNOWN_PART if dynamic else own_prefix)
                results.append((_join(above, local), known and not unknown))
                if len(results) >= MAX_PREFIXES:
                    return results
        return results or alone


def link_endpoints(files: dict[str, RouteFacts], find: ModuleFinder) -> list[FoundEndpoint]:
    linker = _Linker(files, find)
    found: dict[FoundEndpoint, None] = {}
    # Worked out once per router, however many routes it has.
    known_prefixes: dict[Key, list[tuple[str, bool]]] = {}
    for file, facts in files.items():
        for route in facts.routes:
            key = linker.resolve(file, route.object)
            definition = None if key is None else linker.definition(key)
            if definition is None and not (route.likely and facts.frameworks):
                continue
            framework = definition.framework if definition else facts.frameworks[0]
            router = key or (file, route.object)
            if router not in known_prefixes:
                known_prefixes[router] = linker.prefixes(router)
            prefixes = known_prefixes[router]
            for prefix, known in prefixes:
                path = route.path
                # A path that is itself unknown is shown as written, without prefixes.
                if route.literal_path:
                    if framework == "express" and path == "/" and prefix:
                        path = prefix
                    else:
                        path = _join(prefix, path)
                    if framework == "express":
                        path = path.rstrip("/")
                    path = path or "/"
                for method in route.methods:
                    found[
                        FoundEndpoint(
                            framework=framework,
                            method=method,
                            path=path,
                            resolved=route.literal_path and route.literal_methods and known,
                            handler=route.handler,
                            file=file,
                            line_start=route.line_start,
                            line_end=route.line_end,
                        )
                    ] = None
    return list(found)
