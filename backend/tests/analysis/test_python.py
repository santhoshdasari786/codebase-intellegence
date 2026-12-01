from app.analysis.parsers import parse_source
from app.analysis.parsers.base import ParsedFile, ParsedSymbol

SOURCE = '''"""Module."""

import os

LIMIT = 10
other_value = 1
TYPES: list[str] = []


# Says hello.
# Politely.
@decorator
@second(1)
def greet(name: str, *, loud: bool = False) -> str:
    LOCAL = 1

    def inner():
        return name

    return inner()


class Service(Base):
    """Doc."""

    RETRIES = 3

    # Builds it.
    def __init__(self):
        pass

    @property
    async def value(self):
        return 1

    class Nested:
        def deep(self): ...

x = 1  # trailing, not a heading
def last(): pass
'''


def parse(source: str = SOURCE, path: str = "app/tools/greet.py") -> ParsedFile:
    return parse_source(path, source)


def by_name(parsed: ParsedFile) -> dict[str, ParsedSymbol]:
    return {symbol.qualified_name: symbol for symbol in parsed.symbols}


def ranges(parsed: ParsedFile) -> dict[str, tuple[str, int, int]]:
    return {
        name: (symbol.kind, symbol.line_start, symbol.line_end)
        for name, symbol in by_name(parsed).items()
    }


def test_symbols_with_kinds_and_lines() -> None:
    lines = SOURCE.count("\n")

    assert ranges(parse()) == {
        "app.tools.greet": ("module", 1, lines),
        "LIMIT": ("constant", 5, 5),
        "TYPES": ("constant", 7, 7),
        "greet": ("function", 10, 20),
        "greet.inner": ("function", 17, 18),
        "Service": ("class", 23, 37),
        "Service.RETRIES": ("constant", 26, 26),
        "Service.__init__": ("method", 28, 30),
        "Service.value": ("method", 32, 34),
        "Service.Nested": ("class", 36, 37),
        "Service.Nested.deep": ("method", 37, 37),
        "last": ("function", 40, 40),
    }


def test_names_parents_and_signatures() -> None:
    parsed = parse()
    symbols = by_name(parsed)
    names = [symbol.qualified_name for symbol in parsed.symbols]

    deep = symbols["Service.Nested.deep"]
    assert deep.name == "deep"
    assert deep.parent is not None
    assert names[deep.parent] == "Service.Nested"
    assert symbols["greet"].parent is None
    assert symbols["greet"].signature == "def greet(name: str, *, loud: bool = False) -> str:"
    assert symbols["Service"].signature == "class Service(Base):"
    assert symbols["Service.value"].signature == "async def value(self):"
    assert symbols["LIMIT"].signature == "LIMIT = 10"
    assert parsed.parse_status == "parsed"


def test_a_package_module_is_named_after_its_folder() -> None:
    parsed = parse("x = 1\n", "app/tools/__init__.py")

    assert parsed.symbols[0].name == "tools"
    assert parsed.symbols[0].qualified_name == "app.tools"


def test_an_empty_file_has_no_symbols() -> None:
    parsed = parse("", "a.py")

    assert parsed.symbols == []
    assert parsed.parse_status == "parsed"


def test_imports_with_lines() -> None:
    source = (
        "import os, a.b.c as d\n"
        "from . import x, y as z\n"
        "from ..pkg.mod import (\n    one,\n    two,\n)\n"
        "from app import *\n"
        "def f():\n    import late\n"
    )

    found = [(i.target, i.names, i.line_start, i.line_end) for i in parse(source).imports]

    assert found == [
        ("os", [], 1, 1),
        ("a.b.c", [], 1, 1),
        (".", ["x", "y"], 2, 2),
        ("..pkg.mod", ["one", "two"], 3, 6),
        ("app", [], 7, 7),
        ("late", [], 9, 9),
    ]


def test_definitions_before_an_error_are_kept() -> None:
    source = "def good():\n    return 1\n\n\nclass Broken(:\n    def x(\n"

    parsed = parse(source)

    assert parsed.parse_status == "partial"
    assert "good" in by_name(parsed)


def test_a_file_that_yields_nothing_is_not_parsed() -> None:
    parsed = parse(")))))(((( ]]]] !!!!\n")

    assert parsed.parse_status == "not_parsed"
    assert parsed.symbols == []


def test_deep_nesting_does_not_overflow() -> None:
    source = "x = " + "[" * 5000 + "]" * 5000 + "\n"

    assert parse(source).parse_status in ("parsed", "partial", "not_parsed")


def test_other_languages_have_no_parser() -> None:
    parsed = parse_source("a.go", "package main\n")

    assert parsed.parse_status == "not_parsed"
    assert parsed.symbols == []
