"""Extract an archive safely, checking every entry again while writing it.

Links are never created. Nothing extracted is executed, imported or installed.
"""

import errno
import os
import shutil
import stat
import zipfile
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from app.jobs.stop import StopSignal
from app.sources.archive_check import (
    DAMAGED_DATA,
    ArchiveLimits,
    check_archive,
    check_link,
    invalid_archive,
    safe_parts,
    top_folder,
    unsafe_archive,
)
from app.sources.zip import limit_error

ExtractionLimits = ArchiveLimits
_CHUNK_BYTES = 64 * 1024


class Extraction(BaseModel):
    model_config = ConfigDict(frozen=True)

    # Paths of links inside the repository, which were not created.
    links: list[str]


def _write(
    archive: zipfile.ZipFile,
    destination: Path,
    limits: ArchiveLimits,
    archive_bytes: int,
    stop: StopSignal,
) -> Extraction:
    entries = archive.infolist()
    root = top_folder(entries)
    links: list[str] = []
    files = 0
    written = 0
    for entry in entries:
        stop.check()
        parts = safe_parts(entry.filename)
        mode = stat.S_IFMT(entry.external_attr >> 16)
        if mode not in (0, stat.S_IFREG, stat.S_IFDIR, stat.S_IFLNK):
            raise unsafe_archive("special_file")
        relative = parts[1:] if root else parts
        if entry.is_dir() or not relative:
            continue
        files += 1
        if files > limits.max_files:
            raise limit_error("max_archive_files", limits.max_files, files)
        if mode == stat.S_IFLNK:
            check_link(archive, entry, parts, root)
            links.append("/".join(relative))
            continue
        target = destination.joinpath(*relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        # A new, private, non-executable file; an existing path is never reused.
        descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "wb") as output, archive.open(entry) as source:
            while chunk := source.read(_CHUNK_BYTES):
                stop.check()
                written += len(chunk)
                if written > limits.max_extracted_bytes:
                    raise limit_error("max_extracted_bytes", limits.max_extracted_bytes, written)
                if written > archive_bytes * limits.max_expansion_ratio:
                    raise unsafe_archive("expansion_ratio")
                output.write(chunk)
    return Extraction(links=links)


def extract_archive(
    archive_path: Path, destination: Path, limits: ArchiveLimits, stop: StopSignal
) -> Extraction:
    """Extract into a new folder. On any failure the folder is removed."""

    stop.check()
    check_archive(archive_path, limits)
    destination.mkdir(parents=True)
    try:
        with zipfile.ZipFile(archive_path) as archive:
            return _write(archive, destination, limits, archive_path.stat().st_size, stop)
    except BaseException as error:
        shutil.rmtree(destination, ignore_errors=True)
        if isinstance(error, OSError) and error.errno == errno.ENAMETOOLONG:
            raise invalid_archive("name_too_long") from error
        if isinstance(error, (FileExistsError, NotADirectoryError, IsADirectoryError)):
            raise invalid_archive("duplicate_path") from error
        # A real disk problem keeps its own error; the rest means damaged data.
        if isinstance(error, DAMAGED_DATA) and not (
            isinstance(error, OSError) and error.errno is not None
        ):
            raise invalid_archive("corrupt") from error
        raise
