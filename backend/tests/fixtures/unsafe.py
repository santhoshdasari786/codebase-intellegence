"""Every kind of archive that must be rejected (SC-010)."""

import stat
import zipfile

from archives import (
    encrypted_zip,
    renamed_zip,
    symlink_zip,
    zip_bytes,
    zip_with_mode,
)

# name -> (archive, error code)
UNSAFE_ARCHIVES: dict[str, tuple[bytes, str]] = {
    "parent-traversal": (zip_bytes([("../escape.py", b"x")]), "unsafe_archive"),
    "nested-traversal": (zip_bytes([("a/../../escape.py", b"x")]), "unsafe_archive"),
    "absolute-path": (zip_bytes([("/etc/cron.d/x", b"x")]), "unsafe_archive"),
    "drive-letter": (zip_bytes([("C:/x.py", b"x")]), "unsafe_archive"),
    "backslash-traversal": (zip_bytes([("a\\..\\..\\x", b"x")]), "unsafe_archive"),
    "null-byte": (renamed_zip("a_.py", b"a\x00.py"), "unsafe_archive"),
    "link-absolute": (symlink_zip("repo/link", "/etc/passwd"), "unsafe_archive"),
    "link-outside": (symlink_zip("repo/link", "../../outside"), "unsafe_archive"),
    "character-device": (zip_with_mode("dev", b"", stat.S_IFCHR), "unsafe_archive"),
    "named-pipe": (zip_with_mode("pipe", b"", stat.S_IFIFO), "unsafe_archive"),
    "expansion-bomb": (
        zip_bytes([("zeros.txt", b"0" * 2_000_000)], compression=zipfile.ZIP_DEFLATED),
        "unsafe_archive",
    ),
    "encrypted": (encrypted_zip(), "invalid_archive"),
    "corrupt": (zip_bytes()[:-12], "invalid_archive"),
    "duplicate-path": (zip_bytes([("a.py", b"1"), ("A.py", b"2")]), "invalid_archive"),
}
