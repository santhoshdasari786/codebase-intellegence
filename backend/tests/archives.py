"""Build small ZIP files for tests, including unsafe ones."""

import io
import stat
import zipfile
from collections.abc import Iterable
from pathlib import Path

Entry = tuple[str, bytes]


def zip_bytes(
    entries: Iterable[Entry] = (("app/main.py", b"print('hi')\n"),),
    *,
    compression: int = zipfile.ZIP_STORED,
) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression) as archive:
        for name, content in entries:
            archive.writestr(name, content)
    return buffer.getvalue()


def zip_with_mode(name: str, content: bytes, mode: int) -> bytes:
    """One entry carrying a Unix file type, such as a link or a device."""

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        info = zipfile.ZipInfo(name)
        info.create_system = 3
        info.external_attr = (mode | 0o644) << 16
        archive.writestr(info, content)
    return buffer.getvalue()


def symlink_zip(name: str, target: str) -> bytes:
    return zip_with_mode(name, target.encode(), stat.S_IFLNK)


def encrypted_zip() -> bytes:
    """An archive whose entry is marked as encrypted."""

    data = bytearray(zip_bytes())
    for signature, offset in ((b"PK\x03\x04", 6), (b"PK\x01\x02", 8)):
        start = data.index(signature)
        data[start + offset] |= 0x1
    return bytes(data)


def renamed_zip(placeholder: str, name: bytes) -> bytes:
    """Replace an entry name byte for byte, to write names `zipfile` would clean up."""

    assert len(placeholder.encode()) == len(name)
    return zip_bytes([(placeholder, b"x")]).replace(placeholder.encode(), name)


def write(folder: Path, data: bytes, name: str = "upload.zip") -> Path:
    path = folder / name
    path.write_bytes(data)
    return path
