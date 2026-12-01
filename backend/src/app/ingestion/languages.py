"""Language and kind of a file, from its path."""

from pathlib import PurePosixPath

from app.repositories.models import FileKind

_LANGUAGES = {
    ".py": "python",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
}
_CODE = frozenset(_LANGUAGES) | {
    ".go", ".rs", ".java", ".kt", ".c", ".h", ".cc", ".cpp", ".hpp", ".cs", ".rb", ".php",
    ".swift", ".scala", ".sh", ".bash", ".sql", ".css", ".scss", ".html", ".vue",
    ".svelte", ".r", ".lua", ".pl",
}  # fmt: skip
_DOCS = frozenset({".md", ".mdx", ".rst", ".adoc", ".txt"})
_CONFIG = frozenset(
    {".toml", ".yaml", ".yml", ".json", ".ini", ".cfg", ".conf", ".xml", ".properties"}
)
_CONFIG_NAMES = frozenset(
    {"dockerfile", "makefile", ".gitignore", ".gitattributes", ".dockerignore",
     ".editorconfig", ".prettierrc"}
)  # fmt: skip
_TEST_FOLDERS = frozenset({"test", "tests", "__tests__", "spec"})
_DOC_FOLDERS = frozenset({"docs", "doc"})


def detect_language(path: str) -> str:
    suffix = PurePosixPath(path).suffix.lower()
    return _LANGUAGES.get(suffix, suffix.removeprefix(".") or "unknown")


def is_manifest(path: str) -> bool:
    pure = PurePosixPath(path)
    name = pure.name.lower()
    if name in ("pyproject.toml", "package.json"):
        return True
    in_requirements_folder = "requirements" in (part.lower() for part in pure.parts[:-1])
    return name.endswith(".txt") and (name.startswith("requirements") or in_requirements_folder)


def _is_test(folders: set[str], name: str) -> bool:
    stem = name.rsplit(".", 1)[0]
    return (
        bool(folders & _TEST_FOLDERS)
        or name == "conftest.py"
        or (name.endswith(".py") and (stem.startswith("test_") or stem.endswith("_test")))
        or stem.endswith((".test", ".spec"))
    )


def file_kind(path: str) -> FileKind:
    pure = PurePosixPath(path)
    name = pure.name.lower()
    suffix = pure.suffix.lower()
    folders = {part.lower() for part in pure.parts[:-1]}
    if is_manifest(path):
        return "manifest"
    if suffix in _CODE and _is_test(folders, name):
        return "test"
    if suffix in _DOCS or folders & _DOC_FOLDERS:
        return "docs"
    if suffix in _CONFIG or name in _CONFIG_NAMES or name.startswith(".env"):
        return "config"
    return "source" if suffix in _CODE else "other"
