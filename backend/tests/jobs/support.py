"""Build the parts a job needs around a real database and a fake GitHub."""

from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from app.core.settings import Settings
from app.ingestion.runner import IngestionRunner
from app.jobs.worker import JobWorker
from app.repositories.models import RepositoryDetail
from app.repositories.service import RepositoryService
from app.storage.database import Database
from archives import zip_bytes
from fakes import FakeEmbedder, FakeGitHub

GOOD_ZIP = zip_bytes([("repo/app/main.py", b"x = 1\n"), ("repo/README.md", b"# Demo\n")])
URL = "https://github.com/owner/repo"


@dataclass
class System:
    settings: Settings
    database: Database
    github: FakeGitHub
    embedder: FakeEmbedder
    runner: IngestionRunner
    worker: JobWorker
    service: RepositoryService

    def files(self) -> list[str]:
        """Every temporary file or folder left in the data directory."""

        return sorted(
            path.relative_to(self.settings.data_dir).as_posix()
            for folder in ("uploads", "work")
            for path in (self.settings.data_dir / folder).rglob("*")
        )

    def count(self, table: str) -> int:
        with self.database.connect() as connection:
            query = f'select count(*) from "{table}"'  # noqa: S608
            return connection.execute(query).fetchone()[0]

    async def run_next(self) -> bool:
        return await self.worker.run_next()

    async def state(self, repository_id: UUID) -> RepositoryDetail:
        return await self.service.get(repository_id)


Build = Callable[..., System]


def build_system(settings: Settings, database: Database) -> System:
    github = FakeGitHub(archive=GOOD_ZIP)
    embedder = FakeEmbedder(settings.embedding_model)
    runner = IngestionRunner(database, settings, github, embedder)
    worker = JobWorker(database, settings, runner)
    service = RepositoryService(database, settings, github, worker)
    return System(settings, database, github, embedder, runner, worker, service)
