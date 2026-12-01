import io
import stat
import zipfile
from pathlib import Path

import pytest

from app.core.errors import AppError, ErrorCode
from app.sources.archive_check import ArchiveLimits, check_archive
from archives import (
    encrypted_zip,
    renamed_zip,
    symlink_zip,
    write,
    zip_bytes,
    zip_with_mode,
)

LIMITS = ArchiveLimits(max_files=10, max_extracted_bytes=10_000, max_expansion_ratio=100)


def refusal(tmp_path: Path, data: bytes, limits: ArchiveLimits = LIMITS) -> AppError:
    with pytest.raises(AppError) as caught:
        check_archive(write(tmp_path, data), limits)
    return caught.value


def accepted(tmp_path: Path, data: bytes) -> None:
    check_archive(write(tmp_path, data), LIMITS)


def test_an_ordinary_archive_passes(tmp_path: Path) -> None:
    accepted(
        tmp_path,
        zip_bytes([("repo/", b""), ("repo/app.py", b"x = 1\n"), ("repo/lib/a.py", b"y")]),
    )


def test_an_empty_archive_passes_and_fails_later(tmp_path: Path) -> None:
    accepted(tmp_path, zip_bytes([]))


@pytest.mark.parametrize(
    "data",
    [b"", b"not a zip", b"PK\x03\x04broken", zip_bytes()[:-10]],
    ids=["empty", "text", "header only", "truncated"],
)
def test_corrupt_files(tmp_path: Path, data: bytes) -> None:
    error = refusal(tmp_path, data)

    assert error.code is ErrorCode.INVALID_ARCHIVE
    assert error.details == {"reason": "corrupt"}


def test_encrypted_archives(tmp_path: Path) -> None:
    error = refusal(tmp_path, encrypted_zip())

    assert error.code is ErrorCode.INVALID_ARCHIVE
    assert error.details == {"reason": "encrypted"}
    assert "encrypted" in error.message


def test_unsupported_compression(tmp_path: Path) -> None:
    data = bytearray(zip_bytes())
    for signature, offset in ((b"PK\x03\x04", 8), (b"PK\x01\x02", 10)):
        data[data.index(signature) + offset] = 99

    assert refusal(tmp_path, bytes(data)).details == {"reason": "unsupported_compression"}


@pytest.mark.parametrize(
    "name",
    [
        "/etc/passwd",
        "../outside.py",
        "a/../../outside.py",
        "a/b/..",
        "C:/windows.py",
        "c:evil.py",
        "\\\\server\\share.py",
        "a\\..\\..\\outside.py",
    ],
)
def test_unsafe_paths(tmp_path: Path, name: str) -> None:
    error = refusal(tmp_path, zip_bytes([(name, b"x")]))

    assert error.code is ErrorCode.UNSAFE_ARCHIVE
    assert error.details == {"reason": "unsafe_path"}


def test_a_null_byte_in_a_name_is_unsafe(tmp_path: Path) -> None:
    error = refusal(tmp_path, renamed_zip("a_.py", b"a\x00.py"))

    assert error.details == {"reason": "unsafe_path"}


@pytest.mark.parametrize("mode", [stat.S_IFCHR, stat.S_IFBLK, stat.S_IFIFO, stat.S_IFSOCK])
def test_special_files(tmp_path: Path, mode: int) -> None:
    error = refusal(tmp_path, zip_with_mode("device", b"", mode))

    assert error.code is ErrorCode.UNSAFE_ARCHIVE
    assert error.details == {"reason": "special_file"}


@pytest.mark.parametrize(
    "target", ["/etc/passwd", "../../outside", "..", "a/../../../x", "C:\\x", "x" * 5000]
)
def test_links_leaving_the_archive(tmp_path: Path, target: str) -> None:
    error = refusal(tmp_path, symlink_zip("repo/link", target))

    assert error.code is ErrorCode.UNSAFE_ARCHIVE
    assert error.details == {"reason": "unsafe_link"}


def test_links_inside_the_archive_pass(tmp_path: Path) -> None:
    accepted(tmp_path, symlink_zip("repo/docs/link", "../app.py"))


@pytest.mark.parametrize(
    "names",
    [
        ("a.py", "a.py"),
        ("src/App.py", "src/app.py"),
        ("Src/a.py", "src/A.PY"),
        ("a/b.py", "./a/b.py"),
        ("a/b.py", "a//b.py"),
        ("a/b.py", "a\\b.py"),
        ("lib", "lib/a.py"),
        ("Lib/a.py", "lib"),
        ("caf\u00e9.py", "cafe\u0301.py"),
    ],
)
@pytest.mark.filterwarnings("ignore:Duplicate name:UserWarning")
def test_paths_that_clash(tmp_path: Path, names: tuple[str, str]) -> None:
    error = refusal(tmp_path, zip_bytes([(name, b"x") for name in names]))

    assert error.code is ErrorCode.INVALID_ARCHIVE
    assert error.details == {"reason": "duplicate_path"}


def test_too_many_files(tmp_path: Path) -> None:
    error = refusal(tmp_path, zip_bytes([(f"f{i}.py", b"x") for i in range(11)]))

    assert error.code is ErrorCode.LIMIT_EXCEEDED
    assert error.details == {"limit": "max_archive_files", "value": 10, "actual": 11}
    assert "10" in error.message
    assert "11" in error.message


def test_folders_do_not_count_as_files(tmp_path: Path) -> None:
    entries = [(f"d{i}/", b"") for i in range(20)] + [("a.py", b"x")]

    accepted(tmp_path, zip_bytes(entries))


def test_declared_size_over_the_limit(tmp_path: Path) -> None:
    error = refusal(tmp_path, zip_bytes([("a.py", b"x" * 10_001)]))

    assert error.code is ErrorCode.LIMIT_EXCEEDED
    assert error.details == {"limit": "max_extracted_bytes", "value": 10_000, "actual": 10_001}


def test_extreme_expansion_is_unsafe(tmp_path: Path) -> None:
    limits = ArchiveLimits(max_files=10, max_extracted_bytes=10_000_000, max_expansion_ratio=100)
    data = zip_bytes([("zeros.txt", b"0" * 1_000_000)], compression=zipfile.ZIP_DEFLATED)

    error = refusal(tmp_path, data, limits)

    assert error.code is ErrorCode.UNSAFE_ARCHIVE
    assert error.details == {"reason": "expansion_ratio"}


def test_errors_do_not_repeat_entry_names(tmp_path: Path) -> None:
    error = refusal(tmp_path, zip_bytes([("../private-name.py", b"x")]))

    assert "private-name" not in f"{error.message} {error.details}"


@pytest.mark.parametrize("compression", [zipfile.ZIP_DEFLATED, zipfile.ZIP_BZIP2, zipfile.ZIP_LZMA])
def test_damaged_compressed_data_is_corrupt(tmp_path: Path, compression: int) -> None:
    # A link is the one entry whose content the check reads.
    info = zipfile.ZipInfo("repo/link")
    info.create_system = 3
    info.external_attr = (stat.S_IFLNK | 0o644) << 16
    info.compress_type = compression
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(info, b"target/file/name " * 20)
    data = bytearray(buffer.getvalue())
    start = 30 + len("repo/link") + 12
    data[start : start + 12] = b"\xff" * 12

    error = refusal(tmp_path, bytes(data))

    assert error.code is ErrorCode.INVALID_ARCHIVE
    assert error.details == {"reason": "corrupt"}
