"""Rows for chats, messages, citations and answer traces. Callers own the transaction."""

import json
import sqlite3
from datetime import datetime
from uuid import UUID, uuid4

from app.conversations.models import (
    CitationRecord,
    ConversationRecord,
    MessageRecord,
    MessageStatus,
    TraceRecord,
)
from app.storage.repositories import format_time


def _conversation(row: sqlite3.Row) -> ConversationRecord:
    return ConversationRecord.model_validate(dict(row))


def insert_conversation(connection: sqlite3.Connection, record: ConversationRecord) -> None:
    connection.execute(
        "insert into conversation (id, repository_id, title, created_at, updated_at) "
        "values (?, ?, ?, ?, ?)",
        (
            str(record.id),
            str(record.repository_id),
            record.title,
            format_time(record.created_at),
            format_time(record.updated_at),
        ),
    )


def get_conversation(
    connection: sqlite3.Connection, conversation_id: UUID
) -> ConversationRecord | None:
    """Conversations of a repository being deleted are already gone to callers."""

    row = connection.execute(
        "select c.* from conversation c join repository r on r.id = c.repository_id "
        "where c.id = ? and r.delete_requested_at is null",
        (str(conversation_id),),
    ).fetchone()
    return None if row is None else _conversation(row)


def list_conversations(
    connection: sqlite3.Connection,
    repository_id: UUID,
    after: tuple[str, str] | None,
    limit: int,
) -> list[ConversationRecord]:
    """Most recently used first."""

    moment, last = after or (None, None)
    rows = connection.execute(
        "select * from conversation where repository_id = ? "
        "and (? is null or (updated_at, id) < (?, ?)) "
        "order by updated_at desc, id desc limit ?",
        (str(repository_id), moment, moment, last, limit),
    )
    return [_conversation(row) for row in rows.fetchall()]


def rename(connection: sqlite3.Connection, conversation_id: UUID, title: str) -> None:
    connection.execute(
        "update conversation set title = ? where id = ?", (title, str(conversation_id))
    )


def touch(connection: sqlite3.Connection, conversation_id: UUID, moment: datetime) -> None:
    connection.execute(
        "update conversation set updated_at = ? where id = ?",
        (format_time(moment), str(conversation_id)),
    )


def delete_conversation(connection: sqlite3.Connection, conversation_id: UUID) -> None:
    connection.execute("delete from conversation where id = ?", (str(conversation_id),))


def next_sequence(connection: sqlite3.Connection, conversation_id: UUID) -> int:
    row = connection.execute(
        "select max(sequence) from message where conversation_id = ?", (str(conversation_id),)
    ).fetchone()
    return 0 if row[0] is None else (row[0] // 2 + 1) * 2


def insert_message(connection: sqlite3.Connection, message: MessageRecord) -> None:
    connection.execute(
        "insert into message (id, conversation_id, sequence, role, content, status, outcome, "
        "unsupported_spans, closest_files, tips, truncated, search_limited, history_trimmed, "
        "version_id, model, prompt_version, trace_id, created_at) "
        "values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            str(message.id),
            str(message.conversation_id),
            message.sequence,
            message.role,
            message.content,
            message.status,
            message.outcome,
            json.dumps(message.unsupported_spans),
            json.dumps(message.closest_files),
            json.dumps(message.tips),
            message.truncated,
            message.search_limited,
            message.history_trimmed,
            message.version_id,
            message.model,
            message.prompt_version,
            message.trace_id,
            format_time(message.created_at),
        ),
    )
    for citation in message.citations:
        connection.execute(
            "insert into citation (id, message_id, ordinal, answer_start, answer_end, "
            "file_path, line_start, line_end, excerpt, version_id) "
            "values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                str(uuid4()),
                str(message.id),
                citation.ordinal,
                citation.answer_start,
                citation.answer_end,
                citation.file_path,
                citation.line_start,
                citation.line_end,
                citation.excerpt,
                citation.version_id,
            ),
        )


def _citations(connection: sqlite3.Connection, message_id: str) -> list[CitationRecord]:
    rows = connection.execute(
        "select c.ordinal, c.answer_start, c.answer_end, c.file_path, c.line_start, "
        "c.line_end, c.excerpt, c.version_id, f.id as file_id, "
        "c.version_id is not r.current_version_id as stale "
        "from citation c "
        "join message m on m.id = c.message_id "
        "join conversation v on v.id = m.conversation_id "
        "join repository r on r.id = v.repository_id "
        "left join file f on f.version_id = c.version_id and f.path = c.file_path "
        "and c.version_id = r.current_version_id "
        "where c.message_id = ? order by c.ordinal",
        (message_id,),
    )
    return [CitationRecord.model_validate(dict(row)) for row in rows.fetchall()]


def _message(connection: sqlite3.Connection, row: sqlite3.Row) -> MessageRecord:
    values = dict(row)
    for name in ("unsupported_spans", "closest_files", "tips"):
        values[name] = json.loads(values[name])
    values["citations"] = _citations(connection, values["id"])
    return MessageRecord.model_validate(values)


def get_message(
    connection: sqlite3.Connection, conversation_id: UUID, message_id: UUID
) -> MessageRecord | None:
    row = connection.execute(
        "select * from message where id = ? and conversation_id = ?",
        (str(message_id), str(conversation_id)),
    ).fetchone()
    return None if row is None else _message(connection, row)


def list_messages(
    connection: sqlite3.Connection, conversation_id: UUID, before: int | None, limit: int
) -> list[MessageRecord]:
    """Newest first."""

    rows = connection.execute(
        "select * from message where conversation_id = ? and (? is null or sequence < ?) "
        "order by sequence desc limit ?",
        (str(conversation_id), before, before, limit),
    )
    return [_message(connection, row) for row in rows.fetchall()]


def exchanges_before(
    connection: sqlite3.Connection, conversation_id: UUID, sequence: int, limit: int
) -> list[tuple[str, str]]:
    """The latest answered questions before `sequence`, oldest first."""

    rows = connection.execute(
        "select q.content, a.content from message q join message a "
        "on a.conversation_id = q.conversation_id and a.sequence = q.sequence + 1 "
        "where q.conversation_id = ? and q.sequence < ? and q.role = 'user' "
        "order by q.sequence desc limit ?",
        (str(conversation_id), sequence, limit),
    ).fetchall()
    return [(row[0], row[1]) for row in reversed(rows)]


def reopen_question(connection: sqlite3.Connection, message_id: UUID, trace_id: str) -> None:
    connection.execute(
        "update message set status = 'pending', trace_id = ? where id = ?",
        (trace_id, str(message_id)),
    )


def close_question(connection: sqlite3.Connection, message_id: UUID, status: MessageStatus) -> None:
    """Only a question still waiting changes, so a saved answer is never undone."""

    connection.execute(
        "update message set status = ? where id = ? and status = 'pending'",
        (status, str(message_id)),
    )


def stop_pending_questions(connection: sqlite3.Connection) -> int:
    return connection.execute(
        "update message set status = 'stopped' where status = 'pending'"
    ).rowcount


def insert_trace(connection: sqlite3.Connection, trace: TraceRecord) -> None:
    values = trace.model_dump(mode="json")
    check = values["citation_check"]
    connection.execute(
        "insert into answer_trace (message_id, search_plan, candidates, citation_check, usage, "
        "estimated_cost_usd, timings) values (?, ?, ?, ?, ?, ?, ?)",
        (
            str(trace.message_id),
            json.dumps(values["plan"]),
            json.dumps(values["candidates"]),
            None if check is None else json.dumps(check),
            json.dumps(values["usage"]),
            values["estimated_cost_usd"],
            json.dumps(values["timings_ms"]),
        ),
    )


def get_trace(
    connection: sqlite3.Connection, conversation_id: UUID, message_id: UUID
) -> TraceRecord | None:
    row = connection.execute(
        "select t.* from answer_trace t join message m on m.id = t.message_id "
        "where t.message_id = ? and m.conversation_id = ?",
        (str(message_id), str(conversation_id)),
    ).fetchone()
    if row is None:
        return None
    check = row["citation_check"]
    return TraceRecord.model_validate(
        {
            "message_id": row["message_id"],
            "plan": json.loads(row["search_plan"]),
            "candidates": json.loads(row["candidates"]),
            "citation_check": None if check is None else json.loads(check),
            "usage": json.loads(row["usage"]),
            "estimated_cost_usd": row["estimated_cost_usd"],
            "timings_ms": json.loads(row["timings"]),
        }
    )
