# LLD E: analysis and indexing

Chunking rules are in [ingestion](../ingestion.md#chunking). Parser choice:
[decision 0005](../../decisions/0005-code-parsing-strategy.md).

## Flow

```mermaid
flowchart TB
  F[Redacted file] --> T{Supported language?}
  T -->|yes| P[tree-sitter parse]
  T -->|no| W[Line windows or headings]
  P --> S[Symbols]
  P --> E[Endpoints]
  P --> I[Imports]
  M[Manifest files] --> D[Dependencies]
  I --> RES[Resolve to file, package or unresolved]
  D --> RES
  S --> C[Symbol-aware chunks]
  P -->|parts lost to errors| W
  C --> EMB[Embed in batches]
  W --> EMB
  EMB --> STAGE[(Staging version)]
  S & E & RES & D --> STAGE
  STAGE --> PUB[Publish in one transaction]
```

## Contracts

| Part | Input | Output |
| --- | --- | --- |
| `LanguageParser` | File text | `ParsedFile`: symbols, imports, parse status |
| `EndpointExtractor` | Syntax tree | Endpoints, resolved or not |
| `ManifestReader` | Manifest text | Dependencies with lines |
| `ImportResolver` | Imports, files, dependencies | Relationships |
| `Chunker` | File and symbols | Chunks with exact line ranges |
| `Embedder` | Chunk texts | Vectors |

A parse failure marks the file `partial` or `not_parsed` and indexing continues.

**Stages:** 1 adds parsing, symbols, chunking, embedding and publishing. 4 adds endpoints,
dependencies and import resolution.
