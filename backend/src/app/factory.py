"""Build the application and wire its parts together."""

import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.answering.service import QuestionService
from app.api import conversations, endpoints, explorer, packages, repositories, system
from app.api.dependencies import Container
from app.api.security import install_security
from app.api.static import install_web_app
from app.conversations.service import ConversationService
from app.core.errors import ErrorBody, install_error_handling
from app.core.logging import configure_logging, get_logger
from app.core.settings import Settings
from app.core.shutdown import on_shutdown_signal
from app.explorer.service import ExplorerService
from app.ingestion.runner import IngestionRunner
from app.jobs.worker import JobWorker
from app.providers.embeddings import Embedder, VoyageEmbedder
from app.providers.llm import AnswerModel, build_answer_model
from app.providers.rerank import Reranker, VoyageReranker
from app.repositories.service import RepositoryService
from app.retrieval.hybrid import Retriever
from app.retrieval.planner import Planner
from app.sources.github import GitHubClient, RepositoryHost
from app.storage.database import Database
from app.storage.migrate import migrate
from app.system.service import SystemService

API_PREFIX = "/api/v1"


def create_app(
    settings: Settings | None = None,
    *,
    github: RepositoryHost | None = None,
    embedder: Embedder | None = None,
    reranker: Reranker | None = None,
    answer_model: AnswerModel | None = None,
    run_jobs: bool = True,
) -> FastAPI:
    """Build the app. Tests pass stand-ins for outside services, or keep jobs from running."""

    settings = settings or Settings()
    configure_logging(settings.log_level, settings.secret_values())

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
        database = Database(settings.data_dir / "app.db")
        await asyncio.to_thread(migrate, database)
        host = github or GitHubClient(timeout_seconds=settings.github_timeout_seconds)
        search = embedder or VoyageEmbedder.from_settings(settings)
        runner = IngestionRunner(database, settings, host, search)
        worker = JobWorker(database, settings, runner)
        await worker.recover()
        system_service = SystemService(settings, database)
        model = answer_model or build_answer_model(settings)
        retriever = Retriever(
            database, search, reranker or VoyageReranker.from_settings(settings), settings
        )
        questions = QuestionService(
            database,
            settings,
            Planner(model),
            retriever,
            model,
            system_service.missing_settings,
        )
        service = RepositoryService(
            database, settings, host, worker, on_delete=questions.stop_repository
        )
        app.state.container = Container(
            settings=settings,
            database=database,
            system=system_service,
            repositories=service,
            explorer=ExplorerService(database, service),
            conversations=ConversationService(database, questions),
            questions=questions,
        )
        if run_jobs:
            worker.start()
        log = get_logger(__name__)
        log.info("app.started", llm_provider=settings.llm_provider)
        try:
            # Open streams must end before the server will run the steps below.
            with on_shutdown_signal(questions.begin_shutdown):
                yield
        finally:
            # Open answers end and the running job is marked interrupted before the
            # database closes.
            await questions.shutdown()
            await worker.shutdown()
            database.close()
            log.info("app.stopped")

    app = FastAPI(
        title="Codebase Intelligence Assistant",
        version="0.1.0",
        # The interactive pages load scripts from other sites, which the policy forbids.
        docs_url=None,
        redoc_url=None,
        lifespan=lifespan,
        responses={
            "default": {"model": ErrorBody, "description": "Error"},
            422: {"model": ErrorBody, "description": "Invalid request"},
        },
    )
    install_error_handling(app)
    install_security(app, settings)
    app.include_router(system.router, prefix=API_PREFIX)
    app.include_router(repositories.router, prefix=API_PREFIX)
    app.include_router(explorer.router, prefix=API_PREFIX)
    app.include_router(endpoints.router, prefix=API_PREFIX)
    app.include_router(packages.router, prefix=API_PREFIX)
    app.include_router(conversations.router, prefix=API_PREFIX)
    if settings.static_dir is not None:
        install_web_app(app, settings.static_dir)
    return app
