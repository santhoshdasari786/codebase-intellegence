"""List, open, start, rename and delete chats, and show how an answer was found."""

import sqlite3
from datetime import UTC, datetime
from typing import Protocol
from uuid import UUID, uuid4

from pydantic import TypeAdapter

from app.conversations.models import (
    ConversationPage,
    ConversationRecord,
    MessagePage,
    TraceRecord,
)
from app.core.cursor import decode_cursor, encode_cursor
from app.core.errors import AppError, ErrorCode
from app.storage import conversations as storage
from app.storage import repositories as repository_storage
from app.storage.database import Database
from app.storage.repositories import format_time

DEFAULT_TITLE = "New conversation"
MAX_DEFAULT_TITLE_CHARS = 80
_CURSOR = TypeAdapter(tuple[str, str])
_SEQUENCE = TypeAdapter(int)


class RunningAnswers(Protocol):
    def stop_conversation(self, conversation_id: UUID) -> None: ...


def title_from(question: str) -> str:
    """The first question on one line, shortened."""

    title = " ".join(question.split())
    if len(title) <= MAX_DEFAULT_TITLE_CHARS:
        return title or DEFAULT_TITLE
    return f"{title[: MAX_DEFAULT_TITLE_CHARS - 1].rstrip()}…"


def require_conversation(
    connection: sqlite3.Connection, conversation_id: UUID
) -> ConversationRecord:
    found = storage.get_conversation(connection, conversation_id)
    if found is None:
        raise AppError(ErrorCode.NOT_FOUND, "That conversation does not exist.")
    return found


def _require_repository(connection: sqlite3.Connection, repository_id: UUID) -> int | None:
    repository = repository_storage.get_repository(connection, repository_id)
    if repository is None or repository.delete_requested_at is not None:
        raise AppError(ErrorCode.NOT_FOUND, "That repository does not exist.")
    return repository.current_version_id


class ConversationService:
    def __init__(self, database: Database, answers: RunningAnswers) -> None:
        self._database = database
        self._answers = answers

    async def create(self, repository_id: UUID, title: str | None) -> ConversationRecord:
        now = datetime.now(UTC)
        record = ConversationRecord(
            id=uuid4(),
            repository_id=repository_id,
            title=title or DEFAULT_TITLE,
            created_at=now,
            updated_at=now,
        )

        def insert(connection: sqlite3.Connection) -> None:
            if _require_repository(connection, repository_id) is None:
                raise AppError(ErrorCode.REPOSITORY_NOT_READY)
            storage.insert_conversation(connection, record)

        await self._database.write(insert)
        return record

    async def list_page(
        self, repository_id: UUID, cursor: str | None, limit: int
    ) -> ConversationPage:
        after = None if cursor is None else decode_cursor(cursor, _CURSOR)

        def read(connection: sqlite3.Connection) -> list[ConversationRecord]:
            _require_repository(connection, repository_id)
            return storage.list_conversations(connection, repository_id, after, limit + 1)

        found = await self._database.run(read)
        shown = found[:limit]
        next_cursor = None
        if len(found) > limit:
            last = shown[-1]
            next_cursor = encode_cursor((format_time(last.updated_at), str(last.id)), _CURSOR)
        return ConversationPage(items=shown, next_cursor=next_cursor)

    async def get(self, conversation_id: UUID) -> ConversationRecord:
        return await self._database.run(
            lambda connection: require_conversation(connection, conversation_id)
        )

    async def messages(self, conversation_id: UUID, cursor: str | None, limit: int) -> MessagePage:
        before = None if cursor is None else decode_cursor(cursor, _SEQUENCE)

        def read(connection: sqlite3.Connection) -> MessagePage:
            require_conversation(connection, conversation_id)
            found = storage.list_messages(connection, conversation_id, before, limit + 1)
            shown = found[:limit]
            return MessagePage(
                items=shown,
                next_cursor=encode_cursor(shown[-1].sequence, _SEQUENCE)
                if len(found) > limit
                else None,
            )

        return await self._database.run(read)

    async def rename(self, conversation_id: UUID, title: str) -> ConversationRecord:
        def change(connection: sqlite3.Connection) -> ConversationRecord:
            require_conversation(connection, conversation_id)
            storage.rename(connection, conversation_id, title)
            return require_conversation(connection, conversation_id)

        return await self._database.write(change)

    async def delete(self, conversation_id: UUID) -> None:
        def remove(connection: sqlite3.Connection) -> None:
            require_conversation(connection, conversation_id)
            storage.delete_conversation(connection, conversation_id)

        await self._database.write(remove)
        self._answers.stop_conversation(conversation_id)

    async def trace(self, conversation_id: UUID, message_id: UUID) -> TraceRecord:
        def read(connection: sqlite3.Connection) -> TraceRecord:
            require_conversation(connection, conversation_id)
            found = storage.get_trace(connection, conversation_id, message_id)
            if found is None:
                raise AppError(ErrorCode.NOT_FOUND, "There is no answer with that id here.")
            return found

        return await self._database.run(read)
