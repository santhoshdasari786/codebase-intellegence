from types import ModuleType

import pytest

from analysis.support import analyse
from app.analysis.dependencies.manifests import read_manifest
from fixtures.code import express_app, fastapi_app, flask_app

FIXTURES: list[ModuleType] = [fastapi_app, flask_app, express_app]


@pytest.mark.parametrize("fixture", FIXTURES, ids=["fastapi", "flask", "express"])
def test_the_fixture_dependencies(fixture: ModuleType) -> None:
    result = analyse(fixture.FILES)

    found = {(d.name, d.constraint, d.scope) for d in result.dependencies}

    assert found == fixture.DEPENDENCIES


def lines(path: str, content: str) -> dict[str, tuple[int | None, int | None]]:
    return {d.name: (d.line_start, d.line_end) for d in read_manifest(path, content).dependencies}


def test_pyproject_lines() -> None:
    assert lines("pyproject.toml", fastapi_app.FILES["pyproject.toml"]) == {
        "fastapi": (4, 4),
        "pydantic": (5, 5),
        "PyYAML": (6, 6),
        "aiosmtplib": (10, 10),
        "pytest": (13, 13),
        "ruff": (14, 14),
    }


def test_requirement_lines_include_continuations() -> None:
    found = lines("requirements.txt", flask_app.FILES["requirements.txt"])

    assert found["flask"] == (2, 2)
    assert found["requests"] == (3, 3)
    assert found["long-name"] == (7, 8)


def test_package_json_lines() -> None:
    assert lines("package.json", express_app.FILES["package.json"]) == {
        "express": (4, 4),
        "@scope/logger": (5, 5),
        "typescript": (8, 8),
        "react": (10, 10),
        "fsevents": (12, 12),
    }


POETRY = """[tool.poetry.dependencies]
python = "^3.12"
httpx = "^0.27"
rich = { version = "13.0", optional = true }
local = { path = "../local" }

[tool.poetry.group.test.dependencies]
pytest = "*"

[tool.poetry.dev-dependencies]
black = "24.0"
"""


def test_poetry_sections() -> None:
    result = read_manifest("pyproject.toml", POETRY)

    assert [(d.name, d.constraint, d.scope, d.line_start) for d in result.dependencies] == [
        ("httpx", "^0.27", "runtime", 3),
        ("rich", "13.0", "optional", 4),
        ("local", None, "runtime", 5),
        ("pytest", "*", "development", 8),
        ("black", "24.0", "development", 11),
    ]
    assert result.problem is None


def test_names_are_normalised_for_matching() -> None:
    result = read_manifest("requirements.txt", "Django_Rest.Framework>=3\n")

    assert result.dependencies[0].name == "Django_Rest.Framework"
    assert result.dependencies[0].normalized_name == "django-rest-framework"
    assert result.dependencies[0].ecosystem == "pypi"


@pytest.mark.parametrize(
    ("path", "content"),
    [
        ("pyproject.toml", "[project\nname ="),
        ("pyproject.toml", '[project]\ndependencies = "not a list"\n'),
        ("package.json", "{ not json"),
        ("package.json", "[1, 2]"),
        ("package.json", '{"dependencies": ["a"]}'),
        ("package.json", "[" * 100_000),
    ],
)
def test_an_invalid_manifest_is_reported_not_raised(path: str, content: str) -> None:
    result = read_manifest(path, content)

    assert result.problem
    assert result.dependencies == []


def test_a_bad_requirement_line_is_skipped_and_reported() -> None:
    result = read_manifest("requirements.txt", "ok==1\n!!!not a requirement\nfine\n")

    assert [d.name for d in result.dependencies] == ["ok", "fine"]
    assert result.problem


def test_comments_and_options_are_not_problems() -> None:
    content = "\n# note\n-e .\n--hash=sha256:abc\nflask  # web\n./local/path\n"

    result = read_manifest("requirements.txt", content)

    assert [d.name for d in result.dependencies] == ["flask"]
    assert result.problem is None


def test_every_manifest_keeps_its_own_entry() -> None:
    files = {"requirements.txt": "flask\n", "api/requirements.txt": "flask==2\n"}

    found = [(d.name, d.manifest) for d in analyse(files).dependencies]

    assert sorted(found) == [("flask", "api/requirements.txt"), ("flask", "requirements.txt")]


def test_an_invalid_manifest_never_fails_the_analysis() -> None:
    result = analyse({"package.json": "{", "requirements.txt": "flask\n"})

    assert [d.name for d in result.dependencies] == ["flask"]
    assert result.statuses["package.json"] == "not_parsed"
    assert result.statuses["requirements.txt"] == "parsed"


def test_the_known_dependency_share_meets_the_target() -> None:
    known = found = 0
    for fixture in FIXTURES:
        result = analyse(fixture.FILES)
        known += len(fixture.DEPENDENCIES)
        rows = {(d.name, d.constraint, d.scope) for d in result.dependencies}
        found += len(fixture.DEPENDENCIES & rows)

    assert found / known >= 0.95
