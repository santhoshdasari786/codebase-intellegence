"""What the two search indexes share."""

from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict

# Chunk ids under a path prefix of one version. The prefix is compared as plain text.
PREFIX_CHUNKS = (
    "select chunk.id from chunk join file on file.id = chunk.file_id "
    "where chunk.version_id = ? and substr(file.path, 1, length(?)) = ?"
)


class Match(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    chunk_id: int
    # Lower is closer, for both indexes.
    score: float


def one_of(column: str, values: Sequence[str]) -> str:
    """A condition limiting `column` to `values`, with one placeholder for each."""

    return f" and {column} in ({', '.join('?' * len(values))})"
