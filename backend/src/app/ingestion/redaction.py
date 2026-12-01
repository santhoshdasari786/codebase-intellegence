"""Keep secrets out of everything that is stored, shown or sent.

Pattern rules only: they will miss unusual secrets, and the interface says so.
Every repeat in the patterns is bounded or anchored, so hostile text cannot stall them.
"""

import re
from fnmatch import fnmatchcase
from pathlib import PurePosixPath

REPLACEMENT = "[REDACTED]"

_SECRET_FILES = (
    ".env", ".env.*", "*.pem", "*.key", "*.p12", "*.pfx", "*.jks", "*.keystore",
    "id_rsa", "id_ecdsa", "id_ed25519", ".npmrc", ".pypirc", ".netrc",
    "credentials.json", "*.tfstate",
)  # fmt: skip
_EXAMPLE_FILES = frozenset({".env.example", ".env.sample", ".env.template"})

_KEY_START = re.compile(r"-----BEGIN [A-Z0-9 ]{0,40}PRIVATE KEY-----")
_KEY_END = re.compile(r"-----END [A-Z0-9 ]{0,40}PRIVATE KEY-----")

_TOKENS = tuple(
    re.compile(pattern)
    for pattern in (
        r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b",
        r"(?<![A-Za-z0-9])gh[pousr]_[A-Za-z0-9]{36,255}",
        r"(?<![A-Za-z0-9])github_pat_[A-Za-z0-9_]{20,255}",
        r"(?<![A-Za-z0-9_-])(?:sk-ant-|sk-|pa-)[A-Za-z0-9_-]{20,512}",
        # MongoDB model keys. A digit is required, to leave long CSS class names alone.
        r"(?<![A-Za-z0-9_-])al-(?=[A-Za-z_-]{0,100}[0-9])[A-Za-z0-9_-]{20,512}",
        r"(?<![A-Za-z0-9])xox[abprs]-[A-Za-z0-9-]{10,255}",
        r"(?<![A-Za-z0-9])AIza[0-9A-Za-z_-]{35}",
        r"(?<![A-Za-z0-9])(?:sk|rk)_live_[A-Za-z0-9]{16,255}",
        r"(?<![A-Za-z0-9_-])eyJ[A-Za-z0-9_-]{5,2048}\."
        r"eyJ[A-Za-z0-9_-]{5,4096}\.[A-Za-z0-9_-]{5,2048}",
    )
)
# Only the password of `scheme://user:password@host`.
_URL_PASSWORD = re.compile(
    r"""(?P<head>://[^\s/:@"'<>]{0,256}:)(?P<value>[^\s/@"'<>]{1,256})(?=@)"""
)
_NAMED = re.compile(
    r"(?P<head>"
    r"(?:password|passwd|secret|token|api_?key|client_secret|private_key)"
    r"[A-Za-z0-9_.-]{0,64}"
    r"""(?:["']?\s{0,8}\])?["']?\s{0,8}"""
    # An optional type annotation, as in `password: str = "..."`.
    r"(?::\s{0,8}[A-Za-z_][A-Za-z0-9_\[\]|. ]{0,60}(?==))?"
    r"(?:=>|:=|=|:)\s{0,8}"
    r""")(?P<quote>["'`])(?P<value>(?:\\.|(?!(?P=quote))[^\\\n]){8,4096})(?P=quote)""",
    re.IGNORECASE,
)
_PLACEHOLDER = re.compile(r"example|changeme|your_|xxx|^<.*>$|^\$\{.*\}$", re.IGNORECASE)


def is_secret_file(path: str) -> bool:
    name = PurePosixPath(path).name.lower()
    if name in _EXAMPLE_FILES:
        return False
    return any(fnmatchcase(name, pattern) for pattern in _SECRET_FILES)


def _redact_private_keys(text: str) -> tuple[str, int]:
    parts: list[str] = []
    count = 0
    position = 0
    while start := _KEY_START.search(text, position):
        end = _KEY_END.search(text, start.end())
        # Without an end line, everything after the start line is treated as key.
        stop = end.end() if end else len(text)
        parts.append(text[position : start.start()])
        parts.append(REPLACEMENT + "\n" * text.count("\n", start.start(), stop))
        position = stop
        count += 1
    parts.append(text[position:])
    return "".join(parts), count


def redact(text: str) -> tuple[str, int]:
    """Replace secrets, keeping the number of lines. Returns the text and the count."""

    text, count = _redact_private_keys(text)
    for pattern in _TOKENS:
        text, found = pattern.subn(REPLACEMENT, text)
        count += found

    named = 0

    def hide(match: re.Match[str]) -> str:
        nonlocal named
        value = match.group("value")
        if REPLACEMENT in value or _PLACEHOLDER.search(value):
            return match.group(0)
        named += 1
        quote = match.group("quote")
        return f"{match.group('head')}{quote}{REPLACEMENT}{quote}"

    text, found = _URL_PASSWORD.subn(rf"\g<head>{REPLACEMENT}", text)
    count += found
    text = _NAMED.sub(hide, text)
    return text, count + named
