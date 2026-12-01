"""Check an uploaded ZIP's entry list before anything is created.

Extraction checks every entry again while writing, because declared sizes can lie.
"""

import lzma
import posixpath
import re
import stat
import struct
import unicodedata
import zipfile
import zlib
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.core.errors import AppError, ErrorCode
from app.sources.zip import limit_error

MAX_LINK_BYTES = 4096
_SUPPORTED_COMPRESSION = frozenset(
    {zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED, zipfile.ZIP_BZIP2, zipfile.ZIP_LZMA}
)
_ENCRYPTED_FLAG = 0x1
_DRIVE = re.compile(r"[A-Za-z]:")

InvalidReason = Literal[
    "corrupt", "encrypted", "unsupported_compression", "duplicate_path", "name_too_long"
]
UnsafeReason = Literal["unsafe_path", "unsafe_link", "special_file", "expansion_ratio"]

_MESSAGES: dict[InvalidReason | UnsafeReason, str] = {
    "corrupt": "The ZIP file is corrupt and cannot be read.",
    "encrypted": "The ZIP file is encrypted. Upload it without a password.",
    "unsupported_compression": "The ZIP file uses a compression method that is not supported.",
    "duplicate_path": "The ZIP file has entries whose paths match or differ only in letter case.",
    "name_too_long": "The ZIP file has a file or folder name that is too long.",
    "unsafe_path": "Rejected as unsafe: an entry has a path leading outside the archive.",
    "unsafe_link": "Rejected as unsafe: a link points outside the archive.",
    "special_file": "Rejected as unsafe: the archive contains a device or other special file.",
    "expansion_ratio": "Rejected as unsafe: the archive expands far more than expected.",
}


# Everything the standard library raises for damaged or hostile data.
DAMAGED_DATA = (
    zipfile.BadZipFile,
    zlib.error,
    lzma.LZMAError,
    struct.error,
    EOFError,
    OSError,
    OverflowError,
    RuntimeError,
    ValueError,
)


class ArchiveLimits(BaseModel):
    model_config = ConfigDict(frozen=True)

    max_files: int
    max_extracted_bytes: int
    max_expansion_ratio: int


def invalid_archive(reason: InvalidReason) -> AppError:
    return AppError(ErrorCode.INVALID_ARCHIVE, _MESSAGES[reason], details={"reason": reason})


def unsafe_archive(reason: UnsafeReason) -> AppError:
    return AppError(ErrorCode.UNSAFE_ARCHIVE, _MESSAGES[reason], details={"reason": reason})


def _escapes(path: str) -> bool:
    return path.startswith("/") or bool(_DRIVE.match(path)) or "\x00" in path


def safe_parts(name: str) -> list[str]:
    """The folder and file names of an entry, refusing anything that could leave the root."""

    path = name.replace("\\", "/")
    parts = [part for part in path.split("/") if part not in ("", ".")]
    if _escapes(path) or ".." in parts:
        raise unsafe_archive("unsafe_path")
    return parts


def top_folder(entries: list[zipfile.ZipInfo]) -> str:
    """The single folder holding everything, which is removed from paths, or empty."""

    tops: set[str] = set()
    for entry in entries:
        parts = safe_parts(entry.filename)
        if not parts:
            continue
        if len(parts) == 1 and not entry.is_dir():
            return ""
        tops.add(parts[0])
    return tops.pop() if len(tops) == 1 else ""


def check_link(
    archive: zipfile.ZipFile, entry: zipfile.ZipInfo, parts: list[str], root: str
) -> None:
    with archive.open(entry) as stream:
        raw = stream.read(MAX_LINK_BYTES + 1)
    target = raw.decode("utf-8", errors="replace").replace("\\", "/")
    if len(raw) > MAX_LINK_BYTES or _escapes(target):
        raise unsafe_archive("unsafe_link")
    resolved = posixpath.normpath(posixpath.join(*parts[:-1], target))
    outside_archive = resolved == ".." or resolved.startswith("../")
    outside_root = bool(root) and resolved != root and not resolved.startswith(f"{root}/")
    if outside_archive or outside_root:
        raise unsafe_archive("unsafe_link")


def _check_entries(archive: zipfile.ZipFile, limits: ArchiveLimits, archive_bytes: int) -> None:
    entries = archive.infolist()
    files = [entry for entry in entries if not entry.is_dir()]
    if len(files) > limits.max_files:
        raise limit_error("max_archive_files", limits.max_files, len(files))

    links: list[tuple[zipfile.ZipInfo, list[str]]] = []
    seen_files: set[str] = set()
    seen_folders: set[str] = set()
    for entry in entries:
        if entry.flag_bits & _ENCRYPTED_FLAG:
            raise invalid_archive("encrypted")
        if entry.compress_type not in _SUPPORTED_COMPRESSION:
            raise invalid_archive("unsupported_compression")
        # `orig_filename` still holds anything after a null byte.
        if "\x00" in entry.orig_filename:
            raise unsafe_archive("unsafe_path")
        parts = safe_parts(entry.filename)
        mode = stat.S_IFMT(entry.external_attr >> 16)
        if mode not in (0, stat.S_IFREG, stat.S_IFDIR, stat.S_IFLNK):
            raise unsafe_archive("special_file")
        if not parts:
            continue
        # Compared the way a case-insensitive file system would see them.
        keys = [unicodedata.normalize("NFC", part).casefold() for part in parts]
        folders = {"/".join(keys[:end]) for end in range(1, len(keys))}
        key = "/".join(keys)
        if entry.is_dir():
            folders.add(key)
        elif key in seen_files or key in seen_folders:
            raise invalid_archive("duplicate_path")
        else:
            seen_files.add(key)
        if folders & seen_files:
            raise invalid_archive("duplicate_path")
        seen_folders |= folders
        if mode == stat.S_IFLNK:
            links.append((entry, parts))

    expanded = sum(entry.file_size for entry in files)
    if expanded > limits.max_extracted_bytes:
        raise limit_error("max_extracted_bytes", limits.max_extracted_bytes, expanded)
    if expanded > archive_bytes * limits.max_expansion_ratio:
        raise unsafe_archive("expansion_ratio")

    # Links are read last, once every path is known to be safe and the sizes are bounded.
    root = top_folder(entries)
    for entry, parts in links:
        check_link(archive, entry, parts, root)


def check_archive(path: Path, limits: ArchiveLimits) -> None:
    """Raise `AppError` if the archive must be rejected."""

    try:
        with zipfile.ZipFile(path) as archive:
            _check_entries(archive, limits, path.stat().st_size)
    except AppError:
        raise
    except DAMAGED_DATA as error:
        raise invalid_archive("corrupt") from error
