"""Settings from environment variables. See docs/reference/configuration.md."""

import re
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

MIB = 1024 * 1024

LlmProvider = Literal["subscription", "api"]
Effort = Literal["low", "medium", "high", "xhigh", "max"]
# Only models that produce 1,024 dimensions, the size of the vector table.
EmbeddingModel = Literal["voyage-code-4", "voyage-4", "voyage-4-lite", "voyage-4-large"]
LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR"]

_HOST_NAME = re.compile(r"[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?(:\d{1,5})?")


class ModelPrice(BaseModel):
    """US dollars per million tokens."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    input: Decimal = Field(ge=0)
    output: Decimal | None = Field(default=None, ge=0)


def _default_prices() -> dict[str, ModelPrice]:
    return {
        "claude-opus-5-5": ModelPrice(input=Decimal("4"), output=Decimal("20")),
        "claude-sonnet-5-5": ModelPrice(input=Decimal("2"), output=Decimal("10")),
        # The price for prompts up to 100,000 tokens; questions here are far smaller.
        "claude-haiku-5-5": ModelPrice(input=Decimal("0.10"), output=Decimal("0.50")),
        "voyage-code-4": ModelPrice(input=Decimal("0.12")),
        "rerank-3": ModelPrice(input=Decimal("0.05")),
    }


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        # The file at the repository root, whether started there or in backend/.
        env_file=("../.env", ".env"),
        env_ignore_empty=True,
        extra="ignore",
        frozen=True,
        hide_input_in_errors=True,
    )

    llm_provider: LlmProvider = "subscription"
    claude_code_oauth_token: SecretStr | None = None
    claude_bin: str | None = None
    anthropic_api_key: SecretStr | None = None
    voyage_apikey: SecretStr | None = None
    voyage_endpoint: str = "ai.mongodb.com"

    llm_model: str = "claude-opus-5-5"
    query_model: str = ""
    llm_effort: Effort = "low"
    llm_max_output_tokens: int = Field(default=16_000, gt=0)
    llm_fallbacks_enabled: bool = True

    embedding_model: EmbeddingModel = "voyage-code-4"
    rerank_enabled: bool = True
    rerank_model: str = "rerank-3"

    # Chosen from the trial runs in evals/reports; it suits rerank-3. 0 means no cut-off.
    evidence_min_score: float | None = 0.45
    evidence_max_pieces: int = Field(default=12, gt=0)
    evidence_max_tokens: int = Field(default=20_000, gt=0)
    history_max_tokens: int = Field(default=4_000, gt=0)

    data_dir: Path = Path("./data")
    static_dir: Path | None = None

    max_zip_bytes: int = Field(default=100 * MIB, gt=0)
    max_extracted_bytes: int = Field(default=500 * MIB, gt=0)
    max_archive_files: int = Field(default=10_000, gt=0)
    max_indexable_files: int = Field(default=2_000, gt=0)
    max_file_bytes: int = Field(default=MIB, gt=0)
    max_expansion_ratio: int = Field(default=100, gt=0)
    max_question_chars: int = Field(default=2_000, gt=0, le=2_000)

    allowed_hosts: Annotated[list[str], NoDecode] = ["localhost", "127.0.0.1"]

    github_timeout_seconds: float = Field(default=30, gt=0)
    search_timeout_seconds: float = Field(default=30, gt=0)
    answer_first_text_timeout_seconds: float = Field(default=60, gt=0)
    answer_total_timeout_seconds: float = Field(default=120, gt=0)

    log_level: LogLevel = "INFO"
    price_table: dict[str, ModelPrice] = Field(default_factory=_default_prices)

    @field_validator("allowed_hosts", mode="before")
    @classmethod
    def _split_hosts(cls, value: object) -> object:
        if isinstance(value, str):
            return [part.strip() for part in value.split(",") if part.strip()]
        return value

    @field_validator("log_level", mode="before")
    @classmethod
    def _upper_log_level(cls, value: object) -> object:
        return value.upper() if isinstance(value, str) else value

    @field_validator("voyage_endpoint")
    @classmethod
    def _host_name_only(cls, value: str) -> str:
        if not _HOST_NAME.fullmatch(value):
            raise ValueError("must be a host name without scheme or path")
        return value

    @model_validator(mode="before")
    @classmethod
    def _default_query_model(cls, data: dict[str, object]) -> dict[str, object]:
        if not data.get("query_model"):
            data["query_model"] = data.get("llm_model") or cls.model_fields["llm_model"].default
        return data

    @model_validator(mode="after")
    def _data_dir_is_not_the_web_root(self) -> Self:
        if self.static_dir is not None and self.data_dir.resolve().is_relative_to(
            self.static_dir.resolve()
        ):
            raise ValueError("data_dir must not be inside static_dir")
        return self

    @property
    def voyage_base_url(self) -> str:
        return f"https://{self.voyage_endpoint}/v1"

    def secret_values(self) -> list[str]:
        """Configured secrets, for the log redactor only."""

        secrets = (self.claude_code_oauth_token, self.anthropic_api_key, self.voyage_apikey)
        return [secret.get_secret_value() for secret in secrets if secret is not None]

    def missing_settings(self, *, claude_signed_in: bool) -> list[str]:
        """Names of the settings that questions need and that are not set."""

        missing: list[str] = []
        if self.voyage_apikey is None:
            missing.append("VOYAGE_APIKEY")
        if self.llm_provider == "api":
            if self.anthropic_api_key is None:
                missing.append("ANTHROPIC_API_KEY")
        elif self.claude_code_oauth_token is None and not claude_signed_in:
            missing.append("CLAUDE_CODE_OAUTH_TOKEN")
        return missing
