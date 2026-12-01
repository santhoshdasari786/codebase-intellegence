"""An indexed repository to search."""

from dataclasses import dataclass
from uuid import UUID

from app.core.settings import Settings
from app.retrieval.hybrid import Retriever
from app.storage.database import Database
from archives import zip_bytes
from fakes import FakeReranker
from helpers import FakeUpload
from jobs.support import System, build_system

FILES = {
    "pyproject.toml": '[project]\nname = "shop"\ndependencies = ["fastapi", "httpx"]\n',
    "app/main.py": (
        "from fastapi import FastAPI\n\nfrom app.auth import verify_password\n\n"
        "app = FastAPI()\n\n\n@app.post('/login')\ndef login(name: str, password: str):\n"
        "    return verify_password(name, password)\n\n\n@app.get('/health')\ndef health():\n"
        "    return 'ok'\n"
    ),
    "app/auth.py": (
        "import hashlib\n\n\ndef verify_password(name: str, password: str) -> bool:\n"
        '    """Compare the scrypt hash of a password with the stored one."""\n'
        "    return hashlib.scrypt(password.encode(), salt=name.encode(), n=2, r=8, p=1) != b''\n"
    ),
    "app/billing.py": (
        "import httpx\n\n\nclass InvoiceSender:\n    def send_invoice(self, invoice):\n"
        "        return httpx.post('https://pay.invalid', json=invoice)\n"
    ),
    "web/cart.ts": "export function addToCart(item: string) {\n  return [item]\n}\n",
    "docs/guide.md": "# Guide\n\nHow signing in works for customers.\n",
}


@dataclass
class Search:
    system: System
    retriever: Retriever
    reranker: FakeReranker
    repository: UUID
    version: int


async def indexed(
    settings: Settings, database: Database, files: dict[str, str] | None = None
) -> Search:
    system = build_system(settings, database)
    data = zip_bytes([(path, text.encode()) for path, text in (files or FILES).items()])
    created = await system.service.create_zip(FakeUpload(data), None)
    await system.run_next()
    found = await system.state(created.repository.id)
    assert found.current_version is not None, found.latest_job
    reranker = FakeReranker()
    retriever = Retriever(database, system.embedder, reranker, settings)
    return Search(system, retriever, reranker, created.repository.id, found.current_version.id)
