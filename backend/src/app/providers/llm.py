"""The answering model: what is asked, what comes back, and which service is used."""

from collections.abc import AsyncGenerator
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

from app.core.settings import Settings

StopReason = Literal["end", "max_tokens", "refusal"]
Role = Literal["user", "assistant"]


class _Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Source(_Record):
    """One piece of evidence, with the file lines its text covers."""

    label: str
    path: str
    line_start: int
    line_end: int
    text: str


class Turn(_Record):
    role: Role
    content: str


class AnswerRequest(_Record):
    system: str
    sources: list[Source]
    history: list[Turn] = Field(default_factory=list[Turn])
    question: str


class Usage(_Record):
    model: str
    input_tokens: int = 0
    output_tokens: int = 0


class TextDelta(_Record):
    text: str


class CitationMark(_Record):
    """A source and lines the model pointed to, not yet checked."""

    source: str
    line_start: int
    line_end: int
    # Characters of answer text sent before it.
    position: int


class Completed(_Record):
    stop_reason: StopReason
    usage: Usage
    fallback_used: bool = False


AnswerEvent = TextDelta | CitationMark | Completed


class RewrittenQuestion(_Record):
    """A follow-up question made to stand on its own, as the model returns it."""

    query: str = Field(description="The question as a standalone search query")
    identifiers: list[str] = Field(
        default_factory=list[str], description="Code names, file names and paths it refers to"
    )
    languages: list[str] = Field(default_factory=list[str])
    path_prefix: str | None = None
    file_kinds: list[str] = Field(default_factory=list[str])
    symbol_kinds: list[str] = Field(default_factory=list[str])
    intent: Literal["code", "endpoints", "dependencies", "relationships"] = "code"


class Rewrite(_Record):
    question: RewrittenQuestion
    usage: Usage


class AnswerModel(Protocol):
    """Both answering services behave like this, so one citation check serves both."""

    @property
    def provider(self) -> str: ...

    async def rewrite(self, system: str, history: list[Turn], question: str) -> Rewrite: ...

    def stream(self, request: AnswerRequest) -> AsyncGenerator[AnswerEvent]:
        """Text and citation marks as they are written, then one `Completed`.

        Closing the generator ends the call.
        """
        ...


def build_answer_model(settings: Settings) -> AnswerModel:
    """The service the configuration chooses. Both are checked the same way."""

    # Imported here because the adapters import the types above.
    from app.providers.claude_api import ApiAnswerModel
    from app.providers.claude_subscription import SubscriptionAnswerModel

    if settings.llm_provider == "api":
        return ApiAnswerModel.from_settings(settings)
    return SubscriptionAnswerModel(settings)
