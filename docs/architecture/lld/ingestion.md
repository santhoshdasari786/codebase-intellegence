# LLD D: sources and safe ingestion

Rules, limits and skip reasons are in [ingestion](../ingestion.md).

## Flow

```mermaid
flowchart TB
  IN{Source} -->|link| V[Validate GitHub URL] --> META[Read metadata and commit] --> DL[Download ZIP with size cap]
  IN -->|upload| UP[Stream to disk with size cap] --> PRE[Check entry list during the request]
  PRE -->|fails| NONE[Delete upload, create nothing]
  PRE -->|passes| JOB[Create repository and job]
  DL --> CHECK
  JOB --> CHECK[Check every entry while extracting]
  CHECK -->|unsafe or over limit| REJ[Reject and remove everything]
  CHECK -->|safe| EX[Write files to a temporary folder]
  EX --> FILTER[Filter files, record skip reason]
  FILTER --> RED[Redact secrets, keep line count]
  RED --> LANG[Detect language and file kind]
  LANG --> OUT[Files for analysis]
  OUT --> CLEAN[Temporary folder removed, also on failure]
```

## Parts

| Part | Input | Output |
| --- | --- | --- |
| `GitHubSource` | URL and ref | Archive and commit id |
| `ZipSource` | Upload | Archive and content hash |
| `ArchiveChecker` | Entry list and limits | Pass, or `invalid_archive`, `unsafe_archive`, `limit_exceeded` |
| `ArchiveExtractor` | Archive and limits | Folder, or `unsafe_archive` / `limit_exceeded` |
| `FileDiscovery` | Folder | Indexed and skipped files |
| `Redactor` | Text | Redacted text and count |

Errors: ES-001 to ES-007. Nothing from the repository is ever run.

Temporary files live in `DATA_DIR/uploads/` and `DATA_DIR/work/` and are removed after the
job, on delete and at startup. The wrapper folder of a GitHub or ZIP archive is removed.

**Stages:** all in stage 1.
