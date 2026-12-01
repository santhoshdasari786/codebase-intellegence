"""Search by meaning."""

from app.providers.embeddings import Embedder
from app.providers.llm import Usage
from app.retrieval.filters import SearchFilters
from app.storage.database import Database
from app.storage.vectors import SqliteVectorIndex

MAX_RESULTS = 40
_INDEX = SqliteVectorIndex()


async def embed_question(embedder: Embedder, query: str) -> tuple[list[float], Usage]:
    result = await embedder.embed_query(query)
    return result.vectors[0], Usage(model=embedder.model, input_tokens=result.tokens)


async def semantic_matches(
    database: Database, version_id: int, vector: list[float], filters: SearchFilters
) -> list[int]:
    found = await database.run(
        lambda connection: _INDEX.search(connection, version_id, vector, filters, MAX_RESULTS)
    )
    return [match.chunk_id for match in found]
