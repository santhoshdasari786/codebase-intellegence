"""Turn a question into a search plan: by rules, and by the model for follow-ups."""

import re
from typing import cast, get_args
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.analysis.parsers.base import SymbolKind
from app.core.errors import AppError
from app.core.logging import get_logger
from app.providers.llm import AnswerModel, RewrittenQuestion, Turn, Usage
from app.repositories.models import FileKind
from app.retrieval.filters import SearchFilters
from app.retrieval.models import Intent, SearchPlan

MAX_IDENTIFIERS = 10
MAX_IDENTIFIER_CHARS = 200
MAX_QUERY_CHARS = 2_000

REWRITE_PROMPT = (
    "Rewrite the user's follow-up question as a standalone search query about a code "
    "repository, using the earlier conversation to replace words like 'it' and 'that'. "
    "List the code names, file names and paths it refers to. Set filters only when the "
    "question asks for a language, folder or kind of file. Do not answer the question."
)

_BACKTICKED = re.compile(r"`([^`\n]{1,200})`")
_TOKEN = re.compile(r"[A-Za-z0-9_./{}:-]+")
_CODE_LIKE = re.compile(
    r"[A-Za-z0-9]_[A-Za-z0-9]"  # snake_case and CONSTANT_CASE
    r"|[a-z][A-Z]"  # camelCase and PascalCase
    r"|\.(?:py|ts|tsx|js|jsx|mjs|cjs|json|toml|yaml|yml|md|txt|sql|css|html)$"
    r"|^/[A-Za-z0-9_{]"  # a path such as /login
    r"|[A-Za-z0-9_]{2,}/[A-Za-z0-9_]"
    r"|[A-Za-z_]{2,}\.[A-Za-z_]{2,}"  # dotted names
)
_INTENTS: tuple[tuple[Intent, re.Pattern[str]], ...] = (
    (
        "endpoints",
        re.compile(r"\b(?:[Ee]ndpoints?|[Rr]outes?|API routes?|GET|POST|PUT|PATCH|DELETE)\b"),
    ),
    (
        "relationships",
        re.compile(
            r"\b(?:imports?|imported|depends? on|depending on|used by|calls?|called|callers?)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "dependencies",
        re.compile(
            r"\b(?:dependency|dependencies|librar(?:y|ies)|packages?|third.party)\b",
            re.IGNORECASE,
        ),
    ),
)


class PlanResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    plan: SearchPlan
    # Set when the model was asked.
    usage: Usage | None = None


def find_identifiers(question: str) -> list[str]:
    """Backticked text and words that look like code, in the order written."""

    found: list[tuple[int, str]] = []
    for match in _BACKTICKED.finditer(question):
        found.append((match.start(), match.group(1).strip().removesuffix("()")))
    plain = _BACKTICKED.sub(lambda m: " " * len(m.group()), question)
    for match in _TOKEN.finditer(plain):
        token = match.group().strip(".:-").removesuffix("()")
        if _CODE_LIKE.search(token):
            found.append((match.start(), token))
    names = dict.fromkeys(
        name
        for _, name in sorted(found)
        if 2 <= len(name) <= MAX_IDENTIFIER_CHARS and name.lower() not in ("e.g", "i.e")
    )
    return list(names)[:MAX_IDENTIFIERS]


def find_intent(question: str) -> Intent:
    if re.search(r"(?<![\w.])/[A-Za-z0-9_{]", question):
        return "endpoints"
    for intent, words in _INTENTS:
        if words.search(question):
            return intent
    return "code"


def _inferred(rewritten: RewrittenQuestion) -> SearchFilters:
    """The model's filters, keeping only values that exist."""

    file_kinds = [k for k in rewritten.file_kinds if k in get_args(FileKind)]
    symbol_kinds = [k for k in rewritten.symbol_kinds if k in get_args(SymbolKind)]
    prefix = (rewritten.path_prefix or "").strip()
    return SearchFilters(
        languages=[lang.lower() for lang in rewritten.languages[:10] if 0 < len(lang) <= 40],
        path_prefix=prefix if 0 < len(prefix) <= MAX_IDENTIFIER_CHARS else None,
        file_kinds=cast("list[FileKind]", file_kinds),
        symbol_kinds=cast("list[SymbolKind]", symbol_kinds),
    )


class Planner:
    def __init__(self, model: AnswerModel) -> None:
        self._model = model

    async def plan(
        self,
        question: str,
        history: list[Turn],
        filters: SearchFilters,
        endpoint_id: UUID | None,
    ) -> PlanResult:
        """A first question uses rules only; a follow-up asks the model once."""

        rules = SearchPlan(
            query=question,
            identifiers=find_identifiers(question),
            filters=filters,
            intent=find_intent(question),
            endpoint_id=endpoint_id,
        )
        if not history:
            return PlanResult(plan=rules)
        try:
            rewrite = await self._model.rewrite(REWRITE_PROMPT, history, question)
        except AppError as error:
            get_logger(__name__).warning("question.rewrite_failed", error=error.code.value)
            # The names in the last question usually are what this one refers to.
            last = next((t.content for t in reversed(history) if t.role == "user"), "")
            names = rules.identifiers or find_identifiers(last)
            return PlanResult(plan=rules.model_copy(update={"identifiers": names}))
        rewritten = rewrite.question
        plan = SearchPlan(
            query=rewritten.query.strip()[:MAX_QUERY_CHARS] or question,
            identifiers=[
                name
                for name in dict.fromkeys(rewritten.identifiers)
                if 2 <= len(name) <= MAX_IDENTIFIER_CHARS
            ][:MAX_IDENTIFIERS],
            filters=filters,
            inferred=_inferred(rewritten),
            intent=rewritten.intent,
            endpoint_id=endpoint_id,
        )
        return PlanResult(plan=plan, usage=rewrite.usage)
