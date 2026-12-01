"""An indexed repository with the whole question pipeline, using fake outside services."""

from dataclasses import dataclass
from uuid import UUID

from app.answering.service import (
    AnswerStream,
    AnswerStreamEvent,
    Failed,
    Question,
    QuestionService,
    Result,
)
from app.conversations.models import MessageRecord
from app.conversations.service import ConversationService
from app.core.errors import ErrorBody
from app.core.settings import Settings
from app.retrieval.planner import Planner
from app.storage.database import Database
from fakes import FakeAnswerModel
from retrieval.support import Search, indexed

QUESTION = "Where is `verify_password` defined?"
ANSWER = "The check is in `verify_password`."


@dataclass
class Chat:
    search: Search
    model: FakeAnswerModel
    questions: QuestionService
    conversations: ConversationService
    conversation: UUID
    missing: list[str]

    async def ask(
        self,
        content: str = QUESTION,
        *,
        conversation: UUID | None = None,
        retry_of: UUID | None = None,
        endpoint_id: UUID | None = None,
    ) -> AnswerStream:
        question = Question(content=content, retry_of=retry_of, endpoint_id=endpoint_id)
        return await self.questions.ask(conversation or self.conversation, question, "trace-1")

    async def run(
        self, content: str = QUESTION, *, retry_of: UUID | None = None
    ) -> list[AnswerStreamEvent]:
        stream = await self.ask(content, retry_of=retry_of)
        return [event async for event in stream.events()]

    async def messages(self) -> list[MessageRecord]:
        """Oldest first."""

        page = await self.conversations.messages(self.conversation, None, 100)
        return page.items[::-1]

    def say_cited(self, text: str = ANSWER) -> None:
        """An answer that cites the first line of whichever source is sent first."""

        self.model.cite_first(text)


def answer_of(events: list[AnswerStreamEvent]) -> MessageRecord:
    last = events[-1]
    assert isinstance(last, Result), last
    return last.message


def error_of(events: list[AnswerStreamEvent]) -> ErrorBody:
    last = events[-1]
    assert isinstance(last, Failed), last
    return last.error


async def chat(settings: Settings, database: Database, files: dict[str, str] | None = None) -> Chat:
    search = await indexed(settings, database, files)
    # The fake's word-overlap scores say nothing about the configured cut-off.
    search.reranker.fixed = 0.9
    model = FakeAnswerModel()
    missing: list[str] = []
    questions = QuestionService(
        database,
        settings,
        Planner(model),
        search.retriever,
        model,
        lambda: missing,
    )
    conversations = ConversationService(database, questions)
    search.system.service._on_delete = questions.stop_repository  # pyright: ignore[reportPrivateUsage]
    conversation = await conversations.create(search.repository, None)
    built = Chat(search, model, questions, conversations, conversation.id, missing)
    built.say_cited()
    return built
