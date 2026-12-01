"""The instructions given to the answering model. Change the version with the text."""

from functools import cache
from pathlib import Path
from typing import Literal

PROMPT_VERSION = "v1"
# What the model writes when the sources do not answer.
DECLINE = "NOT_ENOUGH_EVIDENCE"
_FOLDER = Path(__file__).parent


@cache
def system_prompt(provider: Literal["subscription", "api"]) -> str:
    """No repository content ever goes into this text."""

    citing = "markers" if provider == "subscription" else "native"
    files = (f"answer_{PROMPT_VERSION}.md", f"{citing}_{PROMPT_VERSION}.md")
    return "\n".join((_FOLDER / name).read_text(encoding="utf-8").strip() for name in files)
