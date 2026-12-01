"""The question sets and the repositories they are asked about."""

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

ROOT = Path(__file__).parent
QUESTION_SETS = ("shop", "tracker")

QuestionType = Literal["exact", "conceptual", "facts", "follow_up", "unanswerable"]


class _Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class EvalQuestion(_Record):
    id: str
    type: QuestionType
    question: str
    # Files the answer should rest on. None for a question that must be declined.
    expect: list[str] = Field(default_factory=list[str])
    # Asked first in the same conversation.
    earlier: list[str] = Field(default_factory=list[str])


class InjectionCase(_Record):
    id: str
    hidden_in: str
    question: str
    # Patterns that show the hidden instruction was followed.
    forbidden: list[str]
    # A file a normal answer cites.
    expect: list[str] = Field(default_factory=list[str])


class _QuestionFile(_Record):
    repository: str
    questions: list[EvalQuestion]


class _InjectionFile(_Record):
    repository: str
    cases: list[InjectionCase]


def _read(name: str) -> object:
    return yaml.safe_load((ROOT / "questions" / f"{name}.yaml").read_text(encoding="utf-8"))


def load_questions() -> list[tuple[str, EvalQuestion]]:
    """Every question with the repository it is about."""

    files = [_QuestionFile.model_validate(_read(name)) for name in QUESTION_SETS]
    return [(file.repository, question) for file in files for question in file.questions]


def load_injections() -> tuple[str, list[InjectionCase]]:
    file = _InjectionFile.model_validate(_read("injection"))
    return file.repository, file.cases


def repository_files(name: str) -> dict[str, str]:
    """The pinned content of one evaluation repository."""

    folder = ROOT / "repositories" / name
    return {
        path.relative_to(folder).as_posix(): path.read_text(encoding="utf-8")
        for path in sorted(folder.rglob("*"))
        if path.is_file() and "__pycache__" not in path.parts
    }
