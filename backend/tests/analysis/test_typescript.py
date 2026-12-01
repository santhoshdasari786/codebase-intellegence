import pytest

from app.analysis.parsers import parse_source
from app.analysis.parsers.base import ParsedFile

SOURCE = """import React from 'react'

/**
 * A user.
 */
export interface User {
  name(): string
}

export type Id = string | number

export enum Color {
  Red,
}

// The limit.
export const LIMIT = 10
const hidden = 5
export const a = 1,
  b = () => 2

@Component({})
export class Store<T> extends Base {
  static count = 0

  constructor(private id: Id) {
    super()
  }

  @log
  get size() {
    return 1
  }

  save = async () => {
    const local = () => 1
  }
}

export default function load(id: Id): Promise<User> {
  return fetch(id)
}

function* walk() {}

export const useUser = (id: Id) => id
const Card = React.memo(({ user }: Props) => <div>{user}</div>)
const Other = class {
  run() {}
}
module.exports.handler = async function () {}
exports.second = () => 1
export default () => null
const config = { method() {} }
"""


def parse(source: str = SOURCE, path: str = "src/store.tsx") -> ParsedFile:
    return parse_source(path, source)


def table(parsed: ParsedFile) -> dict[str, tuple[str, int, int]]:
    return {s.qualified_name: (s.kind, s.line_start, s.line_end) for s in parsed.symbols}


def test_symbols_with_kinds_and_lines() -> None:
    assert table(parse()) == {
        "User": ("interface", 3, 8),
        "Id": ("type", 10, 10),
        "Color": ("enum", 12, 14),
        "LIMIT": ("constant", 16, 17),
        "a": ("constant", 19, 19),
        "b": ("function", 20, 20),
        "Store": ("class", 22, 38),
        "Store.constructor": ("method", 26, 28),
        "Store.size": ("method", 30, 33),
        "Store.save": ("method", 35, 37),
        "Store.save.local": ("function", 36, 36),
        "load": ("function", 40, 42),
        "walk": ("function", 44, 44),
        "useUser": ("function", 46, 46),
        "Card": ("function", 47, 47),
        "Other": ("class", 48, 50),
        "Other.run": ("method", 49, 49),
        "handler": ("function", 51, 51),
        "second": ("function", 52, 52),
    }


def test_signatures_and_status() -> None:
    parsed = parse()
    signatures = {s.qualified_name: s.signature for s in parsed.symbols}

    assert signatures["load"] == "export default function load(id: Id): Promise<User>"
    assert signatures["Store"] == "export class Store<T> extends Base"
    assert parsed.parse_status == "parsed"


@pytest.mark.parametrize("path", ["a.js", "a.jsx", "a.mjs", "a.cjs"])
def test_javascript_files(path: str) -> None:
    source = "export function a() {}\nconst B = () => <p/>\nclass C { d() {} }\n"

    assert [s.qualified_name for s in parse(source, path).symbols] == ["a", "B", "C", "C.d"]


def test_imports_of_every_form() -> None:
    source = (
        "import a from 'a'\n"
        "import { b, c as d } from './b'\n"
        "import * as e from '../e'\n"
        "import 'side-effect'\n"
        "import type { F } from './types'\n"
        "export * from './all'\n"
        "export { g } from './g'\n"
        "const h = require('h')\n"
        "const i = await import('./i')\n"
        "const j = require(name)\n"
        "const k = import(`./k/${name}`)\n"
        "import {\n  l,\n} from 'l'\n"
    )

    found = [(i.target, i.literal, i.line_start, i.line_end) for i in parse(source).imports]

    assert found == [
        ("a", True, 1, 1),
        ("./b", True, 2, 2),
        ("../e", True, 3, 3),
        ("side-effect", True, 4, 4),
        ("./types", True, 5, 5),
        ("./all", True, 6, 6),
        ("./g", True, 7, 7),
        ("h", True, 8, 8),
        ("./i", True, 9, 9),
        ("name", False, 10, 10),
        ("`./k/${name}`", False, 11, 11),
        ("l", True, 12, 14),
    ]


def test_definitions_survive_a_syntax_error() -> None:
    parsed = parse("export function good() {}\n\nfunction bad( {\n  const x = \n")

    assert parsed.parse_status == "partial"
    assert "good" in table(parsed)


def test_a_file_that_yields_nothing_is_not_parsed() -> None:
    assert parse("}}}} )))) ]]]] @@@@\n", "a.ts").parse_status == "not_parsed"


def test_a_ts_file_may_use_angle_bracket_casts() -> None:
    parsed = parse("export const value = <number>input\n", "a.ts")

    assert parsed.parse_status == "parsed"


def test_deep_nesting_does_not_overflow() -> None:
    source = "const x = " + "[" * 5000 + "]" * 5000 + "\n"

    assert parse(source, "a.js").parse_status in ("parsed", "partial", "not_parsed")
