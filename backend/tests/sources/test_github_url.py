import pytest

from app.core.errors import AppError, ErrorCode
from app.sources.github_url import parse_github_url


@pytest.mark.parametrize(
    ("url", "owner", "repo"),
    [
        ("https://github.com/fastapi/fastapi", "fastapi", "fastapi"),
        ("https://github.com/Fast-API/Full.Stack_x.git", "Fast-API", "Full.Stack_x"),
        ("  https://github.com/a/b  ", "a", "b"),
        ("https://GitHub.com/a/b", "a", "b"),
        ("https://github.com/a/.github", "a", ".github"),
    ],
)
def test_accepted_links(url: str, owner: str, repo: str) -> None:
    source = parse_github_url(url, None)

    assert (source.owner, source.repo, source.ref) == (owner, repo, None)
    assert source.url == f"https://github.com/{owner}/{repo}"


@pytest.mark.parametrize(
    "url",
    [
        "",
        "github.com/a/b",
        "http://github.com/a/b",
        "git@github.com:a/b.git",
        "ssh://git@github.com/a/b",
        "https://gitlab.com/a/b",
        "https://github.com.evil.example/a/b",
        "https://evil.example/github.com/a/b",
        "https://www.github.com/a/b",
        "https://user:secret@github.com/a/b",
        "https://github.com:443/a/b",
        "https://github.com/a",
        "https://github.com/a/b/",
        "https://github.com/a/b/tree/main",
        "https://github.com/a/b?tab=readme",
        "https://github.com/a/b#readme",
        "https://github.com//b",
        "https://github.com/a/..",
        "https://github.com/a/.",
        "https://github.com/a/.git",
        "https://github.com/-a/b",
        "https://github.com/a_b/c",
        "https://github.com/a/b c",
        "https://github.com/a/%2e%2e",
        "https://github.com/a/b\nhttps://evil.example",
        f"https://github.com/{'a' * 40}/b",
        f"https://github.com/a/{'b' * 101}",
    ],
)
def test_rejected_links(url: str) -> None:
    with pytest.raises(AppError) as caught:
        parse_github_url(url, None)

    assert caught.value.code is ErrorCode.INVALID_REPOSITORY_URL
    assert caught.value.details == {"field": "url"}
    assert "https://github.com/owner/repository" in caught.value.message


@pytest.mark.parametrize("ref", ["main", "v1.2.3", "feature/new-thing", "a1b2c3d", "Release_2"])
def test_accepted_refs(ref: str) -> None:
    assert parse_github_url("https://github.com/a/b", f" {ref} ").ref == ref


@pytest.mark.parametrize("ref", [None, "", "   "])
def test_an_empty_ref_means_the_default_branch(ref: str | None) -> None:
    assert parse_github_url("https://github.com/a/b", ref).ref is None


@pytest.mark.parametrize(
    "ref",
    [
        "has space",
        "-flag",
        "/start",
        "end/",
        "end.",
        "a..b",
        "a//b",
        "a@{1}",
        "a~1",
        "a^",
        "a:b",
        "a?",
        "a*",
        "a[1]",
        "a\\b",
        "x.lock",
        ".hidden",
        "a/.hidden",
        "line\nbreak",
        "@",
        "r" * 256,
    ],
)
def test_rejected_refs(ref: str) -> None:
    with pytest.raises(AppError) as caught:
        parse_github_url("https://github.com/a/b", ref)

    assert caught.value.code is ErrorCode.INVALID_REPOSITORY_URL
    assert caught.value.details == {"field": "ref"}


def test_identity_ignores_the_case_of_owner_and_repository_but_not_of_the_ref() -> None:
    first = parse_github_url("https://github.com/Owner/Repo.git", "Main")
    second = parse_github_url("https://github.com/owner/repo", "Main")
    third = parse_github_url("https://github.com/owner/repo", "main")

    assert first.source_key == second.source_key == "owner/repo@Main"
    assert third.source_key != first.source_key
    assert parse_github_url("https://github.com/owner/repo", None).source_key == "owner/repo@"


def test_names_follow_the_link_and_ref() -> None:
    assert parse_github_url("https://github.com/Owner/Repo.git", None).name == "Owner/Repo"
    assert parse_github_url("https://github.com/Owner/Repo", "v2").name == "Owner/Repo@v2"
