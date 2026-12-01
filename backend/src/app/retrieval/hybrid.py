"""Combine exact, keyword, meaning and fact results within one version, then rank them."""

import sqlite3
import time

from app.analysis.chunking import Chunk, embedding_text
from app.core.errors import AppError
from app.core.logging import get_logger
from app.core.settings import Settings
from app.providers.embeddings import Embedder
from app.providers.llm import Usage
from app.providers.rerank import Reranker
from app.retrieval.filters import SearchFilters
from app.retrieval.keyword import exact_matches, keyword_matches, search_terms
from app.retrieval.models import (
    CallUsage,
    Candidate,
    Method,
    RetrievalResult,
    SearchPlan,
    Tip,
)
from app.retrieval.rerank import decide, tips_for
from app.retrieval.semantic import embed_question, semantic_matches
from app.storage import lookups
from app.storage.database import Database

RRF_K = 60
MAX_FUSED = 40
MAX_KEPT_DEFINITIONS = 3
MAX_CLOSEST_FILES = 5
MAX_FACTS = 8


def fuse(ranked: dict[Method, list[int]]) -> list[tuple[int, float, list[Method]]]:
    """Reciprocal rank fusion: (piece, score, methods that found it), best first."""

    scores: dict[int, float] = {}
    methods: dict[int, list[Method]] = {}
    for method, chunks in ranked.items():
        for rank, chunk in enumerate(chunks, 1):
            scores[chunk] = scores.get(chunk, 0.0) + 1 / (RRF_K + rank)
            methods.setdefault(chunk, []).append(method)
    ordered = sorted(scores, key=lambda chunk: (-scores[chunk], chunk))
    return [(chunk, scores[chunk], methods[chunk]) for chunk in ordered]


def _merge(user: SearchFilters, inferred: SearchFilters) -> SearchFilters:
    """The user's choice wins, field by field."""

    return SearchFilters(
        languages=user.languages or inferred.languages,
        path_prefix=user.path_prefix or inferred.path_prefix,
        file_kinds=user.file_kinds or inferred.file_kinds,
        symbol_kinds=user.symbol_kinds or inferred.symbol_kinds,
    )


def _facts(connection: sqlite3.Connection, version_id: int, plan: SearchPlan) -> list[int]:
    """The source lines behind the endpoints, packages or imports the question is about."""

    found: list[int] = []
    if plan.intent == "endpoints":
        words = [w.lower() for w in search_terms(plan) if len(w) > 3]
        words = [w for w in words if w not in ("endpoint", "endpoints", "route", "routes")]
        found = lookups.endpoint_chunks(connection, version_id, words=words)
    elif plan.intent == "dependencies":
        found = lookups.dependency_chunks(connection, version_id)
    elif plan.intent == "relationships":
        for name in plan.identifiers:
            found += lookups.relationship_chunks(connection, version_id, name)
    return list(dict.fromkeys(found))[:MAX_FACTS]


class Retriever:
    def __init__(
        self,
        database: Database,
        embedder: Embedder,
        reranker: Reranker,
        settings: Settings,
    ) -> None:
        self._database = database
        self._embedder = embedder
        self._reranker = reranker
        self._settings = settings

    async def search(self, version_id: int, plan: SearchPlan) -> RetrievalResult:
        """`version_id` comes from the server, never from the question or a file."""

        log = get_logger(__name__)
        started = time.monotonic()
        usage: list[CallUsage] = []
        stored_model = await self._database.run(
            lambda connection: lookups.embedding_model(connection, version_id)
        )
        mismatch = stored_model is not None and stored_model != self._embedder.model
        limited = mismatch
        vector: list[float] | None = None
        if not mismatch:
            try:
                vector, spent = await embed_question(self._embedder, plan.query)
                usage.append(CallUsage(service="embedding", usage=spent))
            except AppError as error:
                limited = True
                log.warning("search.limited", step="embedding", error=error.code.value)

        filters = _merge(plan.filters, plan.inferred)
        ranked = await self._ranked(version_id, plan, filters, vector)
        if not any(ranked.values()) and filters != plan.filters:
            # Filters read from the question that find nothing are dropped.
            filters = plan.filters
            ranked = await self._ranked(version_id, plan, filters, vector)

        chosen = (
            await self._database.run(
                lambda connection: lookups.endpoint_chunks(
                    connection, version_id, endpoint_id=str(plan.endpoint_id)
                )
            )
            if plan.endpoint_id
            else []
        )
        facts = await self._database.run(lambda connection: _facts(connection, version_id, plan))
        fused = fuse(ranked)[:MAX_FUSED]
        methods: dict[int, list[Method]] = {chunk: found for chunk, _, found in fused}
        order = [chunk for chunk, _, _ in fused]
        for chunk in [*chosen, *facts]:
            if "facts" not in methods.setdefault(chunk, []):
                methods[chunk].append("facts")
            if chunk not in order:
                order.append(chunk)
        rows = await self._database.run(
            lambda connection: lookups.chunk_rows(connection, version_id, order)
        )
        order = [chunk for chunk in order if chunk in rows]
        searched = time.monotonic()

        scores: dict[int, float] = {}
        try:
            result = await self._reranker.rerank(
                plan.query, [self._document(rows[chunk]) for chunk in order]
            )
            if result.scores is not None:
                scores = dict(zip(order, result.scores, strict=True))
            if result.tokens:
                spent = Usage(model=self._reranker.model, input_tokens=result.tokens)
                usage.append(CallUsage(service="rerank", usage=spent))
        except AppError as error:
            limited = True
            log.warning("search.limited", step="rerank", error=error.code.value)

        if scores:
            order.sort(key=lambda chunk: -scores[chunk])
        definitions = [c for c in ranked.get("exact", []) if c in rows][:MAX_KEPT_DEFINITIONS]
        # What the user chose comes first, then named definitions, then the best ranked.
        first = [c for c in chosen if c in rows]
        kept = list(dict.fromkeys([*first, *definitions]))
        if scores:
            kept.sort(key=lambda chunk: (chunk not in first, -scores[chunk]))
        wanted = [*kept, *(c for c in order if c not in kept)]
        # Facts the question asks for keep a place even when ranked low.
        reserved = [c for c in facts if c in rows and c not in kept][:4]
        limit = self._settings.evidence_max_pieces
        selected = wanted[:limit]
        missing = [c for c in reserved if c not in selected]
        if missing:
            keep = [c for c in selected if c in kept or c in reserved]
            others = [c for c in selected if c not in keep]
            selected = [*keep, *others][: max(len(keep), limit - len(missing))]
            selected = [*selected, *missing][:limit]
            selected.sort(key=wanted.index)

        candidates = [
            Candidate(
                chunk_id=chunk,
                path=rows[chunk].path,
                file_id=rows[chunk].file_id,
                line_start=rows[chunk].line_start,
                line_end=rows[chunk].line_end,
                content=rows[chunk].content,
                methods=methods[chunk],
                rank=rank,
                score=scores.get(chunk),
                used=chunk in selected,
            )
            for rank, chunk in enumerate(wanted, 1)
        ]
        by_id = {candidate.chunk_id: candidate for candidate in candidates}
        decision = decide(
            found=bool(selected),
            named=bool(definitions or first),
            scores=[scores[c] for c in order if c in scores],
            minimum=self._settings.evidence_min_score,
        )
        closest = list(dict.fromkeys(c.path for c in candidates))[:MAX_CLOSEST_FILES]
        tips: list[Tip] = tips_for(plan, filters, closest)
        finished = time.monotonic()
        return RetrievalResult(
            candidates=candidates,
            selected=[by_id[chunk] for chunk in selected],
            decision=decision,
            closest_files=closest,
            tips=tips,
            search_limited=limited,
            model_mismatch=mismatch,
            applied_filters=filters,
            usage=usage,
            timings_ms={
                "search": round((searched - started) * 1000),
                "rerank": round((finished - searched) * 1000),
            },
        )

    async def _ranked(
        self,
        version_id: int,
        plan: SearchPlan,
        filters: SearchFilters,
        vector: list[float] | None,
    ) -> dict[Method, list[int]]:
        ranked: dict[Method, list[int]] = {
            "exact": await self._database.run(
                lambda connection: exact_matches(connection, version_id, plan, filters)
            ),
            "keyword": await self._database.run(
                lambda connection: keyword_matches(connection, version_id, plan, filters)
            ),
        }
        if vector is not None:
            ranked["semantic"] = await semantic_matches(self._database, version_id, vector, filters)
        return ranked

    @staticmethod
    def _document(row: lookups.ChunkRow) -> str:
        chunk = Chunk.model_construct(
            content=row.content,
            language=row.language or "unknown",
            symbol_name=row.symbol_name,
            symbol_kind=row.symbol_kind,
        )
        return embedding_text(row.path, chunk)
