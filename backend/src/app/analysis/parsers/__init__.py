"""Pick the parser for a file."""

from app.analysis.parsers.base import ParsedFile
from app.analysis.parsers.python import PythonParser
from app.analysis.parsers.typescript import ScriptParser
from app.ingestion.languages import detect_language

_PYTHON = PythonParser()
_SCRIPT = ScriptParser()
PARSED_LANGUAGES = frozenset({"python", "typescript", "javascript"})


def parse_source(path: str, content: str) -> ParsedFile:
    """Symbols and imports of a file. Languages without a parser yield nothing."""

    language = detect_language(path)
    if language == "python":
        return _PYTHON.parse(path, content)
    if language in PARSED_LANGUAGES:
        return _SCRIPT.parse(path, content)
    return ParsedFile(parse_status="not_parsed")
