import json
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.settings import Settings

MakeSettings = Callable[..., Settings]
MB = 1024 * 1024


def test_defaults_match_the_configuration_page(make_settings: MakeSettings) -> None:
    settings = make_settings()

    assert settings.llm_provider == "subscription"
    assert settings.llm_model == "claude-opus-5-5"
    assert settings.query_model == "claude-opus-5-5"
    assert settings.llm_effort == "low"
    assert settings.llm_max_output_tokens == 16000
    assert settings.llm_fallbacks_enabled is True
    assert settings.voyage_endpoint == "ai.mongodb.com"
    assert settings.voyage_base_url == "https://ai.mongodb.com/v1"
    assert settings.embedding_model == "voyage-code-4"
    assert settings.rerank_enabled is True
    assert settings.rerank_model == "rerank-3"
    assert settings.evidence_min_score == 0.45
    assert settings.evidence_max_pieces == 12
    assert settings.evidence_max_tokens == 20000
    assert settings.history_max_tokens == 4000
    assert settings.allowed_hosts == ["localhost", "127.0.0.1"]
    assert settings.github_timeout_seconds == 30
    assert settings.search_timeout_seconds == 30
    assert settings.answer_first_text_timeout_seconds == 60
    assert settings.answer_total_timeout_seconds == 120
    assert settings.log_level == "INFO"


def test_default_limits(make_settings: MakeSettings) -> None:
    settings = make_settings()

    assert settings.max_zip_bytes == 100 * MB
    assert settings.max_extracted_bytes == 500 * MB
    assert settings.max_archive_files == 10_000
    assert settings.max_indexable_files == 2_000
    assert settings.max_file_bytes == MB
    assert settings.max_expansion_ratio == 100
    assert settings.max_question_chars == 2_000


def test_data_dir_defaults_to_a_local_folder() -> None:
    settings = Settings(_env_file=None)  # pyright: ignore[reportCallIssue]

    assert settings.data_dir == Path("./data")


@pytest.mark.parametrize(
    "name",
    [
        "max_zip_bytes",
        "max_extracted_bytes",
        "max_archive_files",
        "max_indexable_files",
        "max_file_bytes",
        "max_expansion_ratio",
        "llm_max_output_tokens",
        "evidence_max_pieces",
        "evidence_max_tokens",
        "history_max_tokens",
    ],
)
def test_limits_must_be_positive(make_settings: MakeSettings, name: str) -> None:
    with pytest.raises(ValidationError):
        make_settings(**{name: 0})


def test_values_come_from_environment_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MAX_ZIP_BYTES", "1234")
    monkeypatch.setenv("ALLOWED_HOSTS", "localhost, example.test")
    monkeypatch.setenv("QUERY_MODEL", "claude-haiku-5-5")

    settings = Settings(_env_file=None)  # pyright: ignore[reportCallIssue]

    assert settings.max_zip_bytes == 1234
    assert settings.allowed_hosts == ["localhost", "example.test"]
    assert settings.query_model == "claude-haiku-5-5"


def test_empty_variables_count_as_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    monkeypatch.setenv("EVIDENCE_MIN_SCORE", "")

    settings = Settings(_env_file=None)  # pyright: ignore[reportCallIssue]

    assert settings.claude_code_oauth_token is None
    assert settings.anthropic_api_key is None
    assert settings.evidence_min_score == 0.45


@pytest.mark.parametrize("model", ["voyage-code-4", "voyage-4", "voyage-4-lite", "voyage-4-large"])
def test_supported_embedding_models(make_settings: MakeSettings, model: str) -> None:
    assert make_settings(embedding_model=model).embedding_model == model


def test_unsupported_embedding_model_stops_startup(make_settings: MakeSettings) -> None:
    with pytest.raises(ValidationError, match="embedding_model"):
        make_settings(embedding_model="voyage-3-large")


def test_unknown_provider_is_refused(make_settings: MakeSettings) -> None:
    with pytest.raises(ValidationError):
        make_settings(llm_provider="other")


@pytest.mark.parametrize(
    "endpoint", ["https://ai.mongodb.com", "ai.mongodb.com/v1", "a b", "user@host"]
)
def test_voyage_endpoint_must_be_a_host_name(make_settings: MakeSettings, endpoint: str) -> None:
    with pytest.raises(ValidationError):
        make_settings(voyage_endpoint=endpoint)


def test_default_price_table(make_settings: MakeSettings) -> None:
    prices = make_settings().price_table

    assert prices["claude-opus-5-5"].input == Decimal("4")
    assert prices["claude-opus-5-5"].output == Decimal("20")
    assert (prices["claude-sonnet-5-5"].input, prices["claude-sonnet-5-5"].output) == (2, 10)
    assert prices["claude-haiku-5-5"].input == Decimal("0.10")
    assert prices["claude-haiku-5-5"].output == Decimal("0.50")
    assert prices["voyage-code-4"].input == Decimal("0.12")
    assert prices["voyage-code-4"].output is None
    assert prices["rerank-3"].input == Decimal("0.05")


def test_price_table_variable_replaces_the_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PRICE_TABLE", json.dumps({"m": {"input": 1}}))

    settings = Settings(_env_file=None)  # pyright: ignore[reportCallIssue]

    assert list(settings.price_table) == ["m"]


def test_negative_price_is_refused(make_settings: MakeSettings) -> None:
    with pytest.raises(ValidationError):
        make_settings(price_table={"m": {"input": -1}})


def test_missing_voyage_key_is_reported(make_settings: MakeSettings) -> None:
    settings = make_settings(claude_code_oauth_token="token-value")

    assert settings.missing_settings(claude_signed_in=False) == ["VOYAGE_APIKEY"]


def test_subscription_needs_a_token_or_a_machine_sign_in(
    make_settings: MakeSettings,
) -> None:
    settings = make_settings(voyage_apikey="key-value")

    assert settings.missing_settings(claude_signed_in=False) == ["CLAUDE_CODE_OAUTH_TOKEN"]
    assert settings.missing_settings(claude_signed_in=True) == []


def test_api_provider_needs_the_api_key(make_settings: MakeSettings) -> None:
    settings = make_settings(
        llm_provider="api", voyage_apikey="key-value", claude_code_oauth_token="t"
    )

    assert settings.missing_settings(claude_signed_in=True) == ["ANTHROPIC_API_KEY"]


def test_secrets_are_hidden(make_settings: MakeSettings) -> None:
    settings = make_settings(
        voyage_apikey="voyage-secret-value",
        anthropic_api_key="anthropic-secret-value",
        claude_code_oauth_token="oauth-secret-value",
    )

    shown = f"{settings!r} {settings} {settings.model_dump()} {settings.model_dump_json()}"

    assert "secret-value" not in shown
    assert sorted(settings.secret_values()) == [
        "anthropic-secret-value",
        "oauth-secret-value",
        "voyage-secret-value",
    ]


def test_validation_errors_do_not_echo_input(make_settings: MakeSettings) -> None:
    with pytest.raises(ValidationError) as caught:
        make_settings(voyage_endpoint="https://user:secret-value@host")

    assert "secret-value" not in str(caught.value)


def test_env_example_lists_every_setting() -> None:
    example = Path(__file__).parents[3] / ".env.example"
    text = example.read_text()

    missing = [n.upper() for n in Settings.model_fields if f"{n.upper()}=" not in text]

    assert missing == []
