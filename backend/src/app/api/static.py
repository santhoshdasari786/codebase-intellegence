"""Serve the built web app from the same origin as the API."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse

from app.core.errors import AppError, ErrorCode


def _file_within(root: Path, relative: str) -> Path | None:
    try:
        candidate = (root / relative).resolve()
        return candidate if candidate.is_relative_to(root) and candidate.is_file() else None
    except (OSError, ValueError):
        return None


def install_web_app(app: FastAPI, directory: Path) -> None:
    root = directory.resolve()

    @app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    def web_app(path: str) -> FileResponse:
        if path == "api" or path.startswith("api/"):
            raise AppError(ErrorCode.NOT_FOUND)
        found = _file_within(root, path)
        if found is None:
            # Unknown asset files are missing; every other path is a screen of the web app.
            if path.startswith("assets/"):
                raise AppError(ErrorCode.NOT_FOUND)
            found = _file_within(root, "index.html")
        if found is None:
            raise AppError(ErrorCode.NOT_FOUND)
        return FileResponse(found)
