from typing import Literal

from pydantic import BaseModel, ConfigDict

CheckName = Literal["database", "vector_search", "search_service", "answer_service"]
CheckState = Literal["ok", "failed", "not_configured"]


class _Response(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Health(_Response):
    status: Literal["ok"]


class Readiness(_Response):
    ready: bool
    checks: dict[CheckName, CheckState]


class Limits(_Response):
    max_zip_bytes: int
    max_extracted_bytes: int
    max_archive_files: int
    max_indexable_files: int
    max_file_bytes: int
    max_expansion_ratio: int
    max_question_chars: int


class SystemInfo(_Response):
    llm_model: str
    embedding_model: str
    sends_code_externally: bool
    questions_enabled: bool
    missing_settings: list[str]
    limits: Limits
    supported_languages: list[str]
    supported_frameworks: list[str]
