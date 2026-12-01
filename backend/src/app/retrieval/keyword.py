"""Search by exact name and by words."""

import re
import sqlite3

from packaging.utils import canonicalize_name

from app.retrieval.filters import SearchFilters
from app.retrieval.models import SearchPlan
from app.storage import lookups
from app.storage.keywords import SqliteKeywordIndex

MAX_RESULTS = 40
_WORD = re.compile(r"[A-Za-z0-9_]{3,}")
# Package names may hold dots, dashes, a scope and a slash.
_PACKAGE_WORD = re.compile(r"@?[A-Za-z0-9][A-Za-z0-9._/-]{1,100}[A-Za-z0-9]")
_COMMON = frozenset(
    {
        "the", "and", "for", "with", "that", "this", "what", "where", "how", "does", "did", "are",
        "was", "were", "is", "it", "its", "from", "into", "which", "who", "why", "when", "can",
        "could", "would", "should", "will", "about", "there", "their", "them", "then", "than",
    "has",
        "have", "had", "not", "but", "you", "your", "our", "all", "any", "each", "use", "used",
        "uses", "work", "works", "file", "files", "code", "function", "class", "method",
    }
)  # fmt: skip
_INDEX = SqliteKeywordIndex()


def exact_matches(
    connection: sqlite3.Connection, version_id: int, plan: SearchPlan, filters: SearchFilters
) -> list[int]:
    """Pieces holding what is named: a definition, file, endpoint or package."""

    found: dict[int, None] = {}
    for name in plan.identifiers:
        for chunk in (
            *lookups.definition_chunks(connection, version_id, name),
            *lookups.file_chunks(connection, version_id, name),
            *lookups.endpoint_chunks(connection, version_id, path=name),
            *lookups.dependency_chunks(connection, version_id, canonicalize_name(name)),
        ):
            found[chunk] = None
    # A declared package is a name even when it looks like an ordinary word.
    for word in dict.fromkeys(_PACKAGE_WORD.findall(plan.query)[:60]):
        if word.lower() not in _COMMON:
            for chunk in lookups.dependency_chunks(connection, version_id, canonicalize_name(word)):
                found[chunk] = None
    allowed = lookups.matching_filters(connection, version_id, list(found), filters)
    return [chunk for chunk in found if chunk in allowed][:MAX_RESULTS]


def search_terms(plan: SearchPlan) -> list[str]:
    words = [w for w in _WORD.findall(plan.query) if w.lower() not in _COMMON]
    return list(dict.fromkeys([*plan.identifiers, *words]))[:30]


def keyword_matches(
    connection: sqlite3.Connection, version_id: int, plan: SearchPlan, filters: SearchFilters
) -> list[int]:
    found = _INDEX.search(connection, version_id, search_terms(plan), filters, MAX_RESULTS)
    return [match.chunk_id for match in found]
