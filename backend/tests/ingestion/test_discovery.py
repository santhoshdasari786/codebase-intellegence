from pathlib import Path

import pytest

from app.core.errors import AppError, ErrorCode
from app.ingestion.discovery import DiscoveryLimits, discover
from app.ingestion.languages import detect_language, file_kind
from app.jobs.stop import JobStopped, StopSignal
from app.repositories.models import FileKind, IndexedFile
from fixtures.repositories import FILES, INDEXED, PLANTED, SKIPPED

LIMITS = DiscoveryLimits(max_file_bytes=1024 * 1024, max_indexable_files=2000)


def build(root: Path, files: dict[str, bytes]) -> Path:
    for name, content in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    return root


def found(
    root: Path, links: list[str] | None = None, limits: DiscoveryLimits = LIMITS
) -> dict[str, IndexedFile]:
    return {item.path: item for item in discover(root, links or [], limits, StopSignal())}


@pytest.fixture(scope="module")
def result(tmp_path_factory: pytest.TempPathFactory) -> dict[str, IndexedFile]:
    return found(build(tmp_path_factory.mktemp("repo"), FILES), ["app/link"])


def test_the_expected_files_are_indexed(result: dict[str, IndexedFile]) -> None:
    indexed = {
        path: (item.language, item.kind)
        for path, item in result.items()
        if item.status == "indexed"
    }

    assert indexed == INDEXED


def test_the_expected_files_are_skipped_with_reasons(
    result: dict[str, IndexedFile],
) -> None:
    skipped = {path: item.skip_reason for path, item in result.items() if item.status == "skipped"}

    assert skipped == SKIPPED | {"app/link": "link"}
    assert set(skipped.values()) == {
        "vcs", "dependency_dir", "build_output", "binary", "generated", "minified",
        "ignored", "secret_file", "too_large", "encoding", "lfs_pointer", "link",
    }  # fmt: skip


def test_skipped_files_keep_no_content(result: dict[str, IndexedFile]) -> None:
    for item in result.values():
        if item.status == "skipped":
            assert item.content is None
            assert item.line_count is None
            assert item.redaction_count == 0


def test_content_is_normalised_redacted_and_counted(
    result: dict[str, IndexedFile],
) -> None:
    main = result["app/main.py"]
    assert main.content == "def main() -> None:\n    print('hello')\n"
    assert main.line_count == 2
    assert main.parse_status == "not_parsed"
    assert result["app/bom.py"].content == "x = 1\n"
    assert result["app/empty.py"].line_count == 0
    settings = result["app/settings.py"]
    assert settings.redaction_count >= 8
    assert settings.line_count == FILES["app/settings.py"].decode().count("\n")


def test_no_planted_secret_survives(result: dict[str, IndexedFile]) -> None:
    kept = "".join(item.content or "" for item in result.values())

    assert [secret for secret in PLANTED if secret in kept] == []


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("# @generated\n", "generated"),
        ("\n\n\n\n// Auto-Generated file\n", "generated"),
        ("\n\n\n\n\n// do not edit\n", None),
    ],
)
def test_generated_markers_count_only_in_the_first_five_lines(
    tmp_path: Path, text: str, reason: str | None
) -> None:
    # A second file, so the repository still has something to index.
    build(tmp_path, {"a.ts": text.encode(), "keep.py": b"x"})

    assert found(tmp_path)["a.ts"].skip_reason == reason


@pytest.mark.parametrize(
    ("name", "content", "reason"),
    [
        ("a.js", ("x" * 300 + "\n") * 20, "minified"),
        ("a.json", "x" * 6000 + "\n" + "y\n" * 500, "minified"),
        ("a.js", "x" * 3000 + "\n", None),
        ("a.py", "x" * 8000 + "\n", None),
        ("a.ts", "short line\n" * 1000, None),
    ],
)
def test_minified_files(tmp_path: Path, name: str, content: str, reason: str | None) -> None:
    build(tmp_path, {name: content.encode(), "keep.py": b"x"})

    assert found(tmp_path)[name].skip_reason == reason


def test_a_manifest_in_an_ignored_or_dependency_folder(tmp_path: Path) -> None:
    build(
        tmp_path,
        {
            ".gitignore": b"package.json\nthird/\n",
            "package.json": b"{}",
            "third/pyproject.toml": b"",
            "vendor/package.json": b"{}",
            "build/requirements.txt": b"x",
        },
    )

    result = found(tmp_path)

    assert result["package.json"].status == "indexed"
    assert result["third/pyproject.toml"].status == "indexed"
    assert result["vendor/package.json"].skip_reason == "dependency_dir"
    assert result["build/requirements.txt"].skip_reason == "build_output"


def test_an_unreadable_ignore_file_is_not_fatal(tmp_path: Path) -> None:
    build(tmp_path, {".gitignore": b"\xff\xfe\x00", "a.py": b"x"})

    assert found(tmp_path)["a.py"].status == "indexed"


def test_files_come_in_a_stable_order(tmp_path: Path) -> None:
    build(tmp_path, {"b/z": b"1", "a/y": b"1", "c": b"1"})

    order = [item.path for item in discover(tmp_path, [], LIMITS, StopSignal())]

    assert order == sorted(order)


def test_symbolic_links_on_disk_are_never_followed(tmp_path: Path) -> None:
    root = build(tmp_path / "root", {"a.py": b"x"})
    (tmp_path / "secret").write_text("outside")
    (root / "link").symlink_to(tmp_path / "secret")

    result = found(root)

    assert result["link"].skip_reason == "link"
    assert result["link"].content is None


def test_too_many_indexable_files(tmp_path: Path) -> None:
    build(tmp_path, {f"f{i}.py": b"x" for i in range(5)})
    limits = DiscoveryLimits(max_file_bytes=100, max_indexable_files=3)

    with pytest.raises(AppError) as caught:
        found(tmp_path, limits=limits)

    assert caught.value.code is ErrorCode.LIMIT_EXCEEDED
    assert caught.value.details == {"limit": "max_indexable_files", "value": 3, "actual": 5}


def test_no_indexable_files_lists_the_reasons(tmp_path: Path) -> None:
    build(tmp_path, {".env": b"A=1", "logo.png": b"\x00", "a.png": b"\x00"})

    with pytest.raises(AppError) as caught:
        found(tmp_path)

    assert caught.value.code is ErrorCode.NO_INDEXABLE_FILES
    assert caught.value.details == {"binary": 2, "secret_file": 1}
    # Reason codes stay out of the sentence people read.
    assert "secret_file" not in caught.value.message
    assert "every file was skipped" in caught.value.message


def test_an_empty_repository_has_no_indexable_files(tmp_path: Path) -> None:
    with pytest.raises(AppError) as caught:
        found(tmp_path)

    assert caught.value.code is ErrorCode.NO_INDEXABLE_FILES


def test_a_stop_ends_discovery(tmp_path: Path) -> None:
    build(tmp_path, {"a.py": b"x"})
    stop = StopSignal()
    stop.request("shutdown")

    with pytest.raises(JobStopped):
        list(discover(tmp_path, [], LIMITS, stop))


@pytest.mark.parametrize(
    ("path", "language"),
    [
        ("a.py", "python"),
        ("a.PY", "python"),
        ("a.ts", "typescript"),
        ("a.tsx", "typescript"),
        ("a.js", "javascript"),
        ("a.jsx", "javascript"),
        ("a.mjs", "javascript"),
        ("a.cjs", "javascript"),
        ("x/a.rs", "rs"),
        ("Makefile", "unknown"),
        (".bashrc", "unknown"),
        ("a.d.ts", "typescript"),
    ],
)
def test_languages(path: str, language: str) -> None:
    assert detect_language(path) == language


@pytest.mark.parametrize(
    ("path", "kind"),
    [
        ("src/a.py", "source"),
        ("test/a.py", "test"),
        ("pkg/tests/helpers.py", "test"),
        ("src/__tests__/a.tsx", "test"),
        ("src/a.test.ts", "test"),
        ("src/a.spec.js", "test"),
        ("conftest.py", "test"),
        ("a_test.py", "test"),
        ("docs/guide.html", "docs"),
        ("notes.rst", "docs"),
        ("LICENSE.md", "docs"),
        ("tests/data.json", "config"),
        ("settings.yaml", "config"),
        ("Dockerfile", "config"),
        ("pyproject.toml", "manifest"),
        ("a/requirements-dev.txt", "manifest"),
        ("package.json", "manifest"),
        ("image.svg", "other"),
    ],
)
def test_file_kinds(path: str, kind: FileKind) -> None:
    assert file_kind(path) == kind
