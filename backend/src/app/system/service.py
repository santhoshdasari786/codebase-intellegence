"""Readiness and system facts. No paid service is ever called."""

import os
import shutil
from pathlib import Path

from app.api.schemas.system import CheckName, CheckState, Limits, Readiness, SystemInfo
from app.core.settings import Settings
from app.storage.database import Database

SUPPORTED_LANGUAGES = ("python", "javascript", "typescript")
SUPPORTED_FRAMEWORKS = ("fastapi", "flask", "express")


class SystemService:
    def __init__(self, settings: Settings, database: Database) -> None:
        self._settings = settings
        self._database = database

    def readiness(self) -> Readiness:
        missing = self._missing_settings()
        search: CheckState = "not_configured" if "VOYAGE_APIKEY" in missing else "ok"
        answer: CheckState = "not_configured" if set(missing) - {"VOYAGE_APIKEY"} else "ok"
        checks: dict[CheckName, CheckState] = {
            "database": "ok" if self._database.check_database() else "failed",
            "vector_search": "ok" if self._database.check_vector_search() else "failed",
            "search_service": search,
            "answer_service": answer,
        }
        return Readiness(ready=all(state == "ok" for state in checks.values()), checks=checks)

    def info(self) -> SystemInfo:
        settings = self._settings
        missing = self._missing_settings()
        return SystemInfo(
            llm_model=settings.llm_model,
            embedding_model=settings.embedding_model,
            sends_code_externally=True,
            questions_enabled=not missing,
            missing_settings=missing,
            limits=Limits(
                max_zip_bytes=settings.max_zip_bytes,
                max_extracted_bytes=settings.max_extracted_bytes,
                max_archive_files=settings.max_archive_files,
                max_indexable_files=settings.max_indexable_files,
                max_file_bytes=settings.max_file_bytes,
                max_expansion_ratio=settings.max_expansion_ratio,
                max_question_chars=settings.max_question_chars,
            ),
            supported_languages=list(SUPPORTED_LANGUAGES),
            supported_frameworks=list(SUPPORTED_FRAMEWORKS),
        )

    def _missing_settings(self) -> list[str]:
        # `claude` writes this file when someone signs in on this machine.
        signed_in = (Path.home() / ".claude.json").is_file()
        missing = self._settings.missing_settings(claude_signed_in=signed_in)
        if self._settings.llm_provider == "subscription" and not self._claude_found():
            missing.append("CLAUDE_BIN")
        return missing

    def _claude_found(self) -> bool:
        configured = self._settings.claude_bin
        if configured is None:
            return shutil.which("claude") is not None
        path = Path(configured).expanduser()
        return path.is_file() and os.access(path, os.X_OK)
