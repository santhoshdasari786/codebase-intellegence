from app.analysis.repository import RepositoryAnalysis, SourceFile, analyse_files
from app.ingestion.languages import detect_language, file_kind


def analyse(files: dict[str, str]) -> RepositoryAnalysis:
    return analyse_files(
        [
            SourceFile(
                path=path,
                language=detect_language(path),
                kind=file_kind(path),
                content=content,
            )
            for path, content in files.items()
        ]
    )


def endpoint_rows(result: RepositoryAnalysis) -> set[tuple[str, str, str, str, bool]]:
    return {
        (item.method, item.path, item.handler, item.file, item.resolved)
        for item in result.endpoints
    }
