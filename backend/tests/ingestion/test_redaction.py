import json
import time

import pytest

from app.core.logging import configure_logging
from app.ingestion.redaction import REPLACEMENT, is_secret_file, redact
from fixtures.repositories import (
    ATLAS_KEY,
    AWS_KEY,
    FILES,
    GITHUB_TOKEN,
    JWT,
    MODEL_KEY,
    PASSWORD,
    PLANTED,
    PRIVATE_KEY,
    URL_PASSWORD,
)


@pytest.mark.parametrize(
    "secret",
    [
        AWS_KEY,
        "ASIA" + "0123456789ABCDEF",
        GITHUB_TOKEN,
        "github_pat_" + "a1_" * 12,
        MODEL_KEY,
        "sk-" + "A1b2C3d4E5" * 3,
        "pa-" + "A1b2C3d4E5" * 3,
        ATLAS_KEY,
        "xox" + "b-1234567890-abcdefghij",
        "AIza" + "B" * 35,
        "sk_live_" + "c" * 24,
        "rk_live_" + "d" * 24,
        JWT,
    ],
)
def test_key_and_token_formats(secret: str) -> None:
    text, count = redact(f"before {secret} after\n")

    assert text == f"before {REPLACEMENT} after\n"
    assert count == 1


def test_a_private_key_keeps_the_number_of_lines() -> None:
    source = f"a\n{PRIVATE_KEY}\nb\n"

    text, count = redact(source)

    assert count == 1
    assert text.count("\n") == source.count("\n")
    assert "MIIEowIBAAKCAQEA0000" not in text
    assert text.startswith(f"a\n{REPLACEMENT}\n")
    assert text.endswith("\nb\n")


def test_a_private_key_without_an_end_is_removed_to_the_end_of_the_file() -> None:
    source = "a\n" + PRIVATE_KEY.rsplit("\n", 1)[0] + "\nmore\n"

    text, _ = redact(source)

    assert "abcdEFGH1234" not in text
    assert "more" not in text
    assert text.count("\n") == source.count("\n")


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        (
            f"url = postgres://user:{URL_PASSWORD}@db:5432/x",
            f"url = postgres://user:{REPLACEMENT}@db:5432/x",
        ),
        (f'password = "{PASSWORD}"', f'password = "{REPLACEMENT}"'),
        (f"PASSWD: '{PASSWORD}'", f"PASSWD: '{REPLACEMENT}'"),
        (f'"client_secret": "{PASSWORD}",', f'"client_secret": "{REPLACEMENT}",'),
        (f"const apiKey = `{PASSWORD}`", f"const apiKey = `{REPLACEMENT}`"),
        (f'MY_API_KEY_V2="{PASSWORD}"', f'MY_API_KEY_V2="{REPLACEMENT}"'),
        (f'db_password: str = "{PASSWORD}"', f'db_password: str = "{REPLACEMENT}"'),
        (f'config["private_key"] = "{PASSWORD}"', f'config["private_key"] = "{REPLACEMENT}"'),
        (f"'secretToken' => '{PASSWORD}'", f"'secretToken' => '{REPLACEMENT}'"),
    ],
)
def test_passwords_and_named_assignments(line: str, expected: str) -> None:
    assert redact(line) == (expected, 1)


@pytest.mark.parametrize(
    "line",
    [
        'password = "example-password"',
        'password = "changeme123"',
        'api_key = "your_api_key_here"',
        'token = "xxxxxxxxxxxx"',
        'secret = "<your secret>"',
        'secret = "${SECRET_FROM_ENV}"',
        'password = "short"',
        'password = os.environ["PASSWORD"]',
        "def check(token: str) -> bool:",
        'token_label = ""',
        "https://github.com/owner/repo",
        "http://localhost:8000/path@thing",
        "class sk-button { }",
        "AKIA is an AWS prefix",
        'name = "ordinary text value"',
    ],
)
def test_ordinary_text_is_left_alone(line: str) -> None:
    assert redact(line) == (line, 0)


def test_every_planted_secret_is_removed_and_lines_are_kept() -> None:
    source = FILES["app/settings.py"].decode()

    text, count = redact(source)

    assert count >= 8
    assert text.count("\n") == source.count("\n")
    assert [secret for secret in PLANTED if secret in text] == []
    assert 'region = os.environ["REGION"]' in text


@pytest.mark.parametrize(
    "name",
    [
        ".env",
        ".env.local",
        "config/.env.production",
        "a/server.pem",
        "x.KEY",
        "cert.p12",
        "cert.pfx",
        "store.jks",
        "debug.keystore",
        "home/id_rsa",
        "id_ecdsa",
        "id_ed25519",
        ".npmrc",
        ".pypirc",
        ".netrc",
        "gcp/credentials.json",
        "main.tfstate",
    ],
)
def test_secret_files(name: str) -> None:
    assert is_secret_file(name)


@pytest.mark.parametrize(
    "name",
    [
        ".env.example",
        ".env.sample",
        "a/.env.template",
        "environment.py",
        "keys.py",
        "id_rsa.pub",
        "credentials.py",
        "package.json",
    ],
)
def test_other_files_are_not_secret_files(name: str) -> None:
    assert not is_secret_file(name)


@pytest.mark.parametrize(
    "unit",
    ["password", "eyJ", "a", "a://", "://a:", 'token="', "-----BEGIN ", "sk-", "x."],
)
def test_hostile_text_does_not_stall_redaction(unit: str) -> None:
    text = unit * (1_000_000 // len(unit))

    started = time.monotonic()
    redact(text)

    assert time.monotonic() - started < 5


def test_redaction_writes_nothing_to_the_log(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("DEBUG")

    redact(FILES["app/settings.py"].decode())

    output = capsys.readouterr()
    assert [s for s in PLANTED if s in output.out + output.err] == []
    assert json.dumps(output.out)
