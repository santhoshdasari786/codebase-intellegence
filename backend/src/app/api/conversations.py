"""Conversations, their messages, asking questions and the answer trace."""

from collections.abc import AsyncGenerator
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from starlette.types import Receive, Scope, Send

from app.answering.service import (
    AnswerStream,
    AnswerStreamEvent,
    Delta,
    Failed,
    Question,
    QuestionService,
    Result,
    StageChanged,
    Started,
)
from app.api.dependencies import get_conversation_service, get_question_service
from app.api.schemas.conversations import (
    AnswerTrace,
    Conversation,
    ConversationCreate,
    ConversationUpdate,
    DeltaData,
    Message,
    QuestionCreate,
    StageData,
    StartedData,
    conversation_page,
    message_page,
)
from app.api.schemas.repositories import Page
from app.conversations.service import ConversationService
from app.core.errors import ensure_trace_id
from app.retrieval.filters import SearchFilters

router = APIRouter(tags=["conversations"])
Conversations = Annotated[ConversationService, Depends(get_conversation_service)]
Questions = Annotated[QuestionService, Depends(get_question_service)]
Cursor = Annotated[str | None, Query(max_length=500)]
Limit = Annotated[int, Query(ge=1, le=100)]

# `Any` because OpenAPI fragments are free-form JSON.
_STREAM: dict[int | str, dict[str, Any]] = {
    200: {
        "description": "Server-sent events: started, stage, delta, then result or error",
        "content": {"text/event-stream": {"schema": {"type": "string"}}},
    }
}


def _encode(event: AnswerStreamEvent) -> str:
    data: BaseModel
    match event:
        case Started():
            name = "started"
            data = StartedData(question_id=event.question_id, trace_id=event.trace_id)
        case StageChanged():
            name, data = "stage", StageData(stage=event.stage)
        case Delta():
            name, data = "delta", DeltaData(text=event.text)
        case Result():
            name, data = "result", Message.from_record(event.message)
        case Failed():
            name, data = "error", event.error
    # JSON has no raw line breaks, so one data line is enough.
    return f"event: {name}\ndata: {data.model_dump_json()}\n\n"


class _AnswerResponse(StreamingResponse):
    """Ends the answer when the connection ends, however that happens."""

    def __init__(self, answer: AnswerStream) -> None:
        async def body() -> AsyncGenerator[str]:
            async for event in answer.events():
                yield _encode(event)

        super().__init__(
            body(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
        )
        self._answer = answer

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            self._answer.stop()


@router.get("/repositories/{repository_id}/conversations")
async def list_conversations(
    repository_id: UUID, service: Conversations, cursor: Cursor = None, limit: Limit = 30
) -> Page[Conversation]:
    return conversation_page(await service.list_page(repository_id, cursor, limit))


@router.post("/repositories/{repository_id}/conversations", status_code=201)
async def create_conversation(
    repository_id: UUID, body: ConversationCreate, service: Conversations
) -> Conversation:
    return Conversation.from_record(await service.create(repository_id, body.title))


@router.get("/conversations/{conversation_id}")
async def get_conversation(conversation_id: UUID, service: Conversations) -> Conversation:
    return Conversation.from_record(await service.get(conversation_id))


@router.get("/conversations/{conversation_id}/messages")
async def list_messages(
    conversation_id: UUID, service: Conversations, cursor: Cursor = None, limit: Limit = 30
) -> Page[Message]:
    """Newest first."""

    return message_page(await service.messages(conversation_id, cursor, limit))


@router.patch("/conversations/{conversation_id}")
async def rename_conversation(
    conversation_id: UUID, body: ConversationUpdate, service: Conversations
) -> Conversation:
    return Conversation.from_record(await service.rename(conversation_id, body.title))


@router.delete("/conversations/{conversation_id}", status_code=204)
async def delete_conversation(conversation_id: UUID, service: Conversations) -> None:
    await service.delete(conversation_id)


@router.get("/conversations/{conversation_id}/messages/{message_id}/trace")
async def get_answer_trace(
    conversation_id: UUID, message_id: UUID, service: Conversations
) -> AnswerTrace:
    return AnswerTrace.from_record(await service.trace(conversation_id, message_id))


@router.post(
    "/conversations/{conversation_id}/messages",
    response_class=StreamingResponse,
    responses=_STREAM,
)
async def ask_question(
    conversation_id: UUID, body: QuestionCreate, request: Request, service: Questions
) -> StreamingResponse:
    """Closing the connection stops the answer."""

    question = Question(
        content=body.content,
        filters=body.filters or SearchFilters(),
        endpoint_id=body.endpoint_id,
        retry_of=body.retry_of,
    )
    answer = await service.ask(conversation_id, question, ensure_trace_id(request.scope))
    return _AnswerResponse(answer)
