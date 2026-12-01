"""Accept only public GitHub repository links and well-formed branch or tag names."""

import re

from pydantic import BaseModel, ConfigDict

from app.core.errors import AppError, ErrorCode

MAX_REF_CHARS = 255
_LINK = re.compile(
    r"https://(?i:github\.com)/"
    r"(?P<owner>[A-Za-z0-9][A-Za-z0-9-]{0,38})/"
    r"(?P<repo>[A-Za-z0-9._-]{1,104})"
)
# What git forbids in a ref name.
_BAD_REF = re.compile(r"[\x00-\x20\x7f~^:?*\[\\]|\.\.|@\{|//|(^|/)\.|^[-/]|[/.]$|\.lock(/|$)|^@$")
_LINK_HELP = "Enter a link like https://github.com/owner/repository, without extra path or query."


class GitHubSource(BaseModel):
    model_config = ConfigDict(frozen=True)

    owner: str
    repo: str
    ref: str | None = None

    @property
    def url(self) -> str:
        return f"https://github.com/{self.owner}/{self.repo}"

    @property
    def source_key(self) -> str:
        # GitHub ignores the case of owner and repository, but not of branches and tags.
        return f"{self.owner}/{self.repo}".lower() + f"@{self.ref or ''}"

    @property
    def name(self) -> str:
        name = f"{self.owner}/{self.repo}"
        return f"{name}@{self.ref}" if self.ref else name


def parse_github_url(url: str, ref: str | None) -> GitHubSource:
    match = _LINK.fullmatch(url.strip())
    repo = match.group("repo").removesuffix(".git") if match else ""
    if match is None or repo in ("", ".", "..") or len(repo) > 100:
        raise AppError(ErrorCode.INVALID_REPOSITORY_URL, _LINK_HELP, details={"field": "url"})
    cleaned = (ref or "").strip() or None
    if cleaned is not None and (len(cleaned) > MAX_REF_CHARS or _BAD_REF.search(cleaned)):
        raise AppError(
            ErrorCode.INVALID_REPOSITORY_URL,
            "That is not a valid branch, tag or commit name.",
            details={"field": "ref"},
        )
    return GitHubSource(owner=match.group("owner"), repo=repo, ref=cleaned)
