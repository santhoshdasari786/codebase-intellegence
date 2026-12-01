from analysis.support import analyse
from fixtures.code import express_app, fastapi_app

Row = tuple[str, str, str | None]


def edges(files: dict[str, str], source: str) -> set[Row]:
    result = analyse(files)
    return {
        (
            edge.raw_target,
            edge.resolution,
            edge.target_file
            if edge.dependency is None
            else result.dependencies[edge.dependency].name,
        )
        for edge in result.imports
        if edge.file == source
    }


def test_python_files_packages_and_standard_library() -> None:
    assert edges(fastapi_app.FILES, "app/main.py") == {
        ("logging", "stdlib", None),
        ("yaml", "package", "PyYAML"),
        ("fastapi", "package", "fastapi"),
        ("app.routes", "file", "app/routes/orders.py"),
        ("app.routes.users", "file", "app/routes/users.py"),
        (".", "file", "app/settings.py"),
    }


def test_python_relative_and_unresolved_imports() -> None:
    assert edges(fastapi_app.FILES, "app/routes/orders.py") == {
        ("fastapi", "package", "fastapi"),
        ("..services.orders", "file", "app/services/orders.py"),
        ("..", "file", "app/settings.py"),
        ("missing_package", "unresolved", None),
    }


def test_python_source_roots() -> None:
    files = {
        "backend/pyproject.toml": "[project]\ndependencies = []\n",
        "backend/src/pkg/__init__.py": "",
        "backend/src/pkg/core.py": "",
        "backend/tests/test_core.py": "from pkg import core\nimport pkg.missing\n",
        "scripts/run.py": "import helper\n",
        "scripts/helper.py": "",
    }

    assert edges(files, "backend/tests/test_core.py") == {
        ("pkg", "file", "backend/src/pkg/core.py"),
        ("pkg.missing", "unresolved", None),
    }
    assert edges(files, "scripts/run.py") == {("helper", "file", "scripts/helper.py")}


def test_a_name_that_is_not_a_module_points_at_the_package() -> None:
    files = {"pkg/__init__.py": "X = 1\n", "main.py": "from pkg import X\n"}

    assert edges(files, "main.py") == {("pkg", "file", "pkg/__init__.py")}


def test_a_relative_import_above_the_repository_is_unresolved() -> None:
    files = {"a.py": "from ... import x\n"}

    assert edges(files, "a.py") == {("...", "unresolved", None)}


def test_javascript_files_packages_and_builtins() -> None:
    assert edges(express_app.FILES, "src/server.ts") == {
        ("express", "package", "express"),
        ("node:path", "stdlib", None),
        ("fs", "stdlib", None),
        ("@scope/logger/format", "package", "@scope/logger"),
        ("./routes/users", "file", "src/routes/users.ts"),
        ("./routes/orders.js", "file", "src/routes/orders.ts"),
        ("./nowhere", "unresolved", None),
        ("@/config", "unresolved", None),
        ("./legacy", "file", "src/legacy.js"),
    }


def test_folders_resolve_to_their_index_and_escapes_are_unresolved() -> None:
    files = {
        "web/src/a.ts": "import x from './lib'\nimport y from '../../../etc/passwd'\n"
        "import z from 'undeclared'\nconst w = require(name)\n",
        "web/src/lib/index.tsx": "",
    }

    assert edges(files, "web/src/a.ts") == {
        ("./lib", "file", "web/src/lib/index.tsx"),
        ("../../../etc/passwd", "unresolved", None),
        ("undeclared", "unresolved", None),
        ("name", "unresolved", None),
    }


def test_the_nearest_manifest_supplies_the_package() -> None:
    files = {
        "package.json": '{"dependencies": {"zod": "1"}}',
        "web/package.json": '{"dependencies": {"zod": "2"}}',
        "web/a.ts": "import { z } from 'zod'\n",
    }
    result = analyse(files)
    [edge] = result.imports
    assert edge.dependency is not None

    assert result.dependencies[edge.dependency].manifest == "web/package.json"


def test_edges_keep_their_lines() -> None:
    result = analyse({"a.py": "\n\nfrom os import (\n    path,\n)\n"})

    assert [(e.line_start, e.line_end) for e in result.imports] == [(3, 5)]
