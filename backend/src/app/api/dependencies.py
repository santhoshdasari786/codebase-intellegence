"""Objects built once at startup and handed to routes."""

from dataclasses import dataclass
from typing import Annotated, cast

from fastapi import Depends, Request

from app.answering.service import QuestionService
from app.conversations.service import ConversationService
from app.core.settings import Settings
from app.explorer.service import ExplorerService
from app.repositories.service import RepositoryService
from app.storage.database import Database
from app.system.service import SystemService


@dataclass(frozen=True)
class Container:
    settings: Settings
    database: Database
    system: SystemService
    repositories: RepositoryService
    explorer: ExplorerService
    conversations: ConversationService
    questions: QuestionService


def get_container(request: Request) -> Container:
    return cast("Container", request.app.state.container)


def get_system_service(container: Annotated[Container, Depends(get_container)]) -> SystemService:
    return container.system


def get_repository_service(
    container: Annotated[Container, Depends(get_container)],
) -> RepositoryService:
    return container.repositories


def get_explorer_service(
    container: Annotated[Container, Depends(get_container)],
) -> ExplorerService:
    return container.explorer


def get_conversation_service(
    container: Annotated[Container, Depends(get_container)],
) -> ConversationService:
    return container.conversations


def get_question_service(
    container: Annotated[Container, Depends(get_container)],
) -> QuestionService:
    return container.questions
