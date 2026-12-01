import stat
import zipfile
from pathlib import Path

import pytest

from app.core.errors import AppError, ErrorCode
from app.jobs.stop import JobStopped, StopSignal
from app.sources.archive import ExtractionLimits, extract_archive
from archives import symlink_zip, write, zip_bytes
from fixtures.unsafe import UNSAFE_ARCHIVES

LIMITS = ExtractionLimits(max_files=100, max_extracted_bytes=5_000_000, max_expansion_ratio=100)


def run(tmp_path: Path, data: bytes, limits: ExtractionLimits = LIMITS) -> tuple[Path, list[str]]:
    destination = tmp_path / "out"
    result = extract_archive(write(tmp_path, data), destination, limits, StopSignal())
    return destination, result.links


def _accept(_path: Path, _limits: ExtractionLimits) -> None:
    return None


def files(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def test_files_are_written_as_they_are(tmp_path: Path) -> None:
    root, links = run(tmp_path, zip_bytes([("a.py", b"x = 1\r\n"), ("lib/b.py", b"y")]))

    assert files(root) == {"a.py": b"x = 1\r\n", "lib/b.py": b"y"}
    assert links == []


def test_a_single_top_folder_is_removed(tmp_path: Path) -> None:
    root, _ = run(
        tmp_path, zip_bytes([("repo-abc/", b""), ("repo-abc/a.py", b"1"), ("repo-abc/b/c", b"2")])
    )

    assert sorted(files(root)) == ["a.py", "b/c"]


@pytest.mark.parametrize(
    "names", [("one/a.py", "two/b.py"), ("one/a.py", "b.py"), ("a.py", "b.py")]
)
def test_paths_stay_when_there_is_no_single_top_folder(
    tmp_path: Path, names: tuple[str, str]
) -> None:
    root, _ = run(tmp_path, zip_bytes([(name, b"x") for name in names]))

    assert sorted(files(root)) == sorted(names)


def test_extracted_files_are_private_and_not_executable(tmp_path: Path) -> None:
    info = zipfile.ZipInfo("run.sh")
    info.create_system = 3
    info.external_attr = (stat.S_IFREG | 0o4777) << 16
    archive = tmp_path / "x.zip"
    with zipfile.ZipFile(archive, "w") as target:
        target.writestr(info, b"#!/bin/sh\n")

    extract_archive(archive, tmp_path / "out", LIMITS, StopSignal())

    assert stat.S_IMODE((tmp_path / "out" / "run.sh").stat().st_mode) == 0o600


def test_links_inside_are_reported_and_never_created(tmp_path: Path) -> None:
    destination = tmp_path / "out"
    data = symlink_zip("repo/docs/link", "../a.py")

    result = extract_archive(write(tmp_path, data), destination, LIMITS, StopSignal())

    assert result.links == ["docs/link"]
    assert not any(path.is_symlink() for path in destination.rglob("*"))
    assert files(destination) == {}


@pytest.mark.parametrize("name", sorted(UNSAFE_ARCHIVES))
def test_every_unsafe_archive_is_rejected_with_nothing_written(tmp_path: Path, name: str) -> None:
    data, code = UNSAFE_ARCHIVES[name]
    inside = tmp_path / "area"
    inside.mkdir()

    with pytest.raises(AppError) as caught:
        run(inside, data)

    assert caught.value.code.value == code
    assert not (inside / "out").exists()
    assert sorted(path.name for path in tmp_path.rglob("*")) == ["area", "upload.zip"]


@pytest.mark.parametrize(
    ("limits", "limit"),
    [
        (
            ExtractionLimits(max_files=1, max_extracted_bytes=100, max_expansion_ratio=100),
            "max_archive_files",
        ),
        (
            ExtractionLimits(max_files=5, max_extracted_bytes=3, max_expansion_ratio=100),
            "max_extracted_bytes",
        ),
    ],
)
def test_each_limit(tmp_path: Path, limits: ExtractionLimits, limit: str) -> None:
    with pytest.raises(AppError) as caught:
        run(tmp_path, zip_bytes([("a", b"12"), ("b", b"34")]), limits)

    assert caught.value.code is ErrorCode.LIMIT_EXCEEDED
    assert caught.value.details["limit"] == limit
    assert not (tmp_path / "out").exists()


def test_sizes_are_counted_again_while_writing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Pretend the entry list passed, so only the check made while writing remains.
    monkeypatch.setattr("app.sources.archive.check_archive", _accept)
    small = ExtractionLimits(max_files=5, max_extracted_bytes=10, max_expansion_ratio=100)

    with pytest.raises(AppError) as caught:
        run(tmp_path, zip_bytes([("a", b"x" * 50)]), small)

    assert caught.value.code is ErrorCode.LIMIT_EXCEEDED
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("name", ["../escape", "/escape", "a/../../escape"])
def test_paths_are_checked_again_while_writing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    monkeypatch.setattr("app.sources.archive.check_archive", _accept)
    inside = tmp_path / "area"
    inside.mkdir()

    with pytest.raises(AppError) as caught:
        run(inside, zip_bytes([(name, b"x")]))

    assert caught.value.code is ErrorCode.UNSAFE_ARCHIVE
    assert not (tmp_path / "escape").exists()
    assert not (inside / "out").exists()


def test_a_wrong_checksum_is_corrupt(tmp_path: Path) -> None:
    data = zip_bytes([("a.py", b"original")]).replace(b"original", b"tampered")

    with pytest.raises(AppError) as caught:
        run(tmp_path, data)

    assert caught.value.code is ErrorCode.INVALID_ARCHIVE
    assert not (tmp_path / "out").exists()


def test_a_name_too_long_for_the_disk_is_refused(tmp_path: Path) -> None:
    with pytest.raises(AppError) as caught:
        run(tmp_path, zip_bytes([("n" * 400, b"x")]))

    assert caught.value.code is ErrorCode.INVALID_ARCHIVE


def test_a_stop_ends_extraction_and_removes_the_folder(tmp_path: Path) -> None:
    stop = StopSignal()
    stop.request("delete")

    with pytest.raises(JobStopped):
        extract_archive(write(tmp_path, zip_bytes()), tmp_path / "out", LIMITS, stop)

    assert not (tmp_path / "out").exists()
