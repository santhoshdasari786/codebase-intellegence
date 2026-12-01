"""Analysis reads untrusted files, so unusual shapes must not stall it."""

import time

import pytest

from analysis.support import analyse

DEEP = 2_000


@pytest.mark.parametrize(
    ("path", "content"),
    [
        ("a.js", "".join(f"const a{i} = () => {{\n" for i in range(DEEP)) + "}\n" * DEEP),
        ("a.py", "".join(" " * i + f"def f{i}():\n" for i in range(400)) + " " * 400 + "pass\n"),
        ("a.py", "x = " + "(" * 400_000 + "\n"),
        ("a.ts", "const x = " + "[" * 400_000 + "\n"),
        (
            "a.js",
            "const express = require('express')\nconst r = express.Router()\n"
            "r.route('/x')" + ".get(h)" * 20_000 + "\n",
        ),
        ("a.js", "const " + ",".join(f"a{i} = 1" for i in range(30_000)) + "\n"),
        ("a.js", "class A {\n" + "  m() {}\n" * 20_000 + "}\n"),
        ("a.js", "export const " + ",".join(f"a{i} = 1" for i in range(30_000)) + "\n"),
        ("a.ts", "export const a = " + "a(" * 50_000 + "\n"),
        ("a.js", "const express = require('express')\nconst r = express.Router()\n"
         + "r.use('/a', r)\n" * 2_000 + "r.get('/x', h)\n"),
        ("a.py", "from fastapi import APIRouter\n"
         + "".join(f"r{i} = APIRouter(prefix='/p')\n" for i in range(30))
         + "".join(f"r{i}.include_router(r{j})\n" for i in range(30) for j in range(30) if i != j)
         + "@r0.get('/x')\ndef x(): pass\n"),
        ("package.json", '{"dependencies": {' + ",".join(f'"p{i}": "1"' for i in range(20_000))
         + "}}"),
    ],
    ids=["nested-arrows", "nested-defs", "open-brackets", "open-squares", "long-chain",
         "many-declarators", "large-class", "many-exports", "nested-calls", "self-mounts",
         "mesh-of-routers", "huge-manifest"],
)  # fmt: skip
def test_unusual_files_finish_quickly(path: str, content: str) -> None:
    started = time.monotonic()

    analyse({path: content})

    assert time.monotonic() - started < 5


def test_many_declarations_and_imports_finish_quickly() -> None:
    names = [f"p{i}" for i in range(15_000)]
    files = {
        "pyproject.toml": "[project]\ndependencies = [\n"
        + "".join(f'  "{name}",\n' for name in names)
        + "]\n",
        **{f"pkg{i}/pyproject.toml": "[project]\ndependencies = []\n" for i in range(300)},
        "main.py": "".join(f"import {name}\n" for name in names),
    }
    started = time.monotonic()

    result = analyse(files)

    assert time.monotonic() - started < 5
    assert len(result.imports) == len(names)
    assert result.dependencies[-1].line_start == len(names) + 2
