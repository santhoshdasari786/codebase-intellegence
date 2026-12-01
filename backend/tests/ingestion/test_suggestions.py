import pytest

from analysis.support import analyse
from app.ingestion.suggestions import suggest_questions
from fixtures.code import express_app, fastapi_app


def questions(files: dict[str, str]) -> list[str]:
    return suggest_questions(analyse(files))


def test_one_question_for_each_kind_of_fact() -> None:
    found = questions(fastapi_app.FILES)

    assert found == [
        "What does the GET /health endpoint do?",
        "What is app/settings.py used for, and which files depend on it?",
        "How does the class OrderService work?",
        "Where are the runtime dependencies fastapi, pydantic and PyYAML used?",
    ]


def test_there_are_never_more_than_four() -> None:
    assert len(questions(fastapi_app.FILES | express_app.FILES)) == 4


def test_an_unresolved_endpoint_is_not_suggested() -> None:
    files = {
        "a.py": "from flask import Flask\napp = Flask(__name__)\n@app.get(PATH)\ndef x(): pass\n"
    }

    assert not any("endpoint" in question for question in questions(files))


def test_a_function_stands_in_when_there_is_no_class() -> None:
    assert questions({"a.py": "def handle_payment():\n    pass\n"}) == [
        "How does the function handle_payment work?"
    ]


def test_tests_and_private_names_are_passed_over() -> None:
    files = {"tests/test_a.py": "class TestThing:\n    pass\n", "a.py": "def _hidden(): pass\n"}

    assert questions(files) == []


def test_the_largest_class_is_chosen() -> None:
    files = {"a.py": "class Small:\n    pass\n\n\nclass Large:\n    a = 1\n    b = 2\n"}

    assert questions(files) == ["How does the class Large work?"]


@pytest.mark.parametrize(
    ("dependencies", "expected"),
    [
        ('["flask"]', "Where is the runtime dependency flask used?"),
        ('["flask", "httpx"]', "Where are the runtime dependencies flask and httpx used?"),
        (
            '["a-pkg", "b-pkg", "c-pkg", "d-pkg"]',
            "Where are the runtime dependencies a-pkg, b-pkg and c-pkg used?",
        ),
    ],
)
def test_dependency_wording(dependencies: str, expected: str) -> None:
    files = {"pyproject.toml": f"[project]\ndependencies = {dependencies}\n"}

    assert questions(files) == [expected]


def test_the_most_imported_dependencies_come_first() -> None:
    files = {
        "pyproject.toml": '[project]\ndependencies = ["aaa", "zzz"]\n',
        "a.py": "import zzz\n",
        "b.py": "import zzz\n",
    }

    assert questions(files)[-1] == "Where are the runtime dependencies zzz and aaa used?"


def test_development_dependencies_are_not_suggested() -> None:
    assert questions({"requirements-dev.txt": "pytest\n"}) == []


def test_nothing_to_go_on_gives_nothing() -> None:
    assert questions({"README.md": "# x\n"}) == []
    assert questions({}) == []


def test_very_long_names_are_left_out() -> None:
    name = "f" * 300

    assert questions({"a.py": f"def {name}(): pass\n"}) == []
