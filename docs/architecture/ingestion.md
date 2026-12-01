# Ingestion

## Stages

A job moves through these stages and records progress counts.

| Stage | Work |
| --- | --- |
| `fetching` | Download from GitHub or accept the uploaded ZIP |
| `extracting` | Safe extraction into a temporary folder |
| `discovering` | Filter files, detect language, redact secrets |
| `analysing` | Symbols, endpoints, dependencies, imports |
| `chunking` | Build pieces |
| `embedding` | Batch calls to the embedding service |
| `publishing` | Switch the repository to the new version in one transaction |

Data is written to a new version that searches cannot see until `publishing`. On failure
or when the run is stopped by deletion, the new version is deleted and the previous one stays. The temporary
folder is always removed.

## Sources

**GitHub.** Only `https://github.com/{owner}/{repo}` with an optional `.git` suffix; the
branch or tag is a separate field. The service reads repository metadata and the commit
identifier from `api.github.com`, then downloads that commit as a ZIP from
`codeload.github.com`, stopping at the size limit. Its single wrapper folder is removed and
it passes the same checks as an upload. Private repositories are refused. No
credentials are used, so GitHub's anonymous rate limit applies (60 API requests an hour);
the reset time is shown. No `git` binary is needed.

**ZIP.** The request is cut off once it passes the size limit, then the file is written to
disk and hashed. Encrypted or corrupt
files are rejected. During the upload request the entry list is checked for corruption,
encryption, unsafe or clashing paths and declared sizes and counts. A failure deletes the
upload and creates no repository. Extraction checks again while writing.

**Duplicates.** GitHub: same owner, repository (case ignored) and ref. ZIP: same SHA-256.
Both return `409` with the existing repository. After a successful ZIP re-index the new hash
identifies the repository; a hash belonging to another repository is refused.

**Names.** GitHub: `owner/repo`, plus `@ref` when given. ZIP: file name without `.zip`,
editable at upload. A missing branch or tag gives `ref_not_found`.

**ZIP paths.** A single top folder is removed. Two entries with the same path, or paths
differing only in letter case, reject the upload.

**Calls.** GitHub: 30 s timeout, 2 retries.

## Temporary files

An uploaded archive is stored as `DATA_DIR/uploads/{job_id}.zip` and extracted into
`DATA_DIR/work/{job_id}/`. Both hold unredacted content. They are removed when the job
succeeds or fails, when the repository is deleted, and at startup for every job that is not
still queued. The work folder is always cleared at startup. Retrying a failed ZIP
repository therefore needs the file to be uploaded again.

## Safe extraction

Every entry is checked before anything is written.

| Check | Result |
| --- | --- |
| Absolute path, `..`, drive letter, null byte, or path leaving the root | Reject the upload |
| Link pointing outside the root | Reject the upload |
| Link inside the root | Skip, reason `link` |
| Device or other special file | Reject the upload |
| Total size, file count or expansion ratio over limit (counted while writing) | Reject the upload |
| Nested archive, submodule folder | Skip, not opened (archives are reported as `binary`) |

Entries are written by our own code to resolved paths. Nothing is executed, imported,
built or installed.

## Filtering

Skip reasons: `vcs`, `dependency_dir`, `build_output`, `binary`, `generated`, `minified`,
`ignored` (from `.gitignore`, read with `pathspec`), `secret_file`, `too_large`,
`encoding`, `lfs_pointer`, `link`.

A single file over the size limit is skipped (`too_large`). Every other limit breach rejects
or fails the repository.

- Binary: null byte in the first 8 KB. Text must decode as UTF-8.
- Version control: `.git`, `.hg`, `.svn`.
- Dependency folders: `node_modules`, `bower_components`, `vendor`, `.venv`, `venv`,
  `site-packages`, `__pypackages__`.
- Build output and caches: `dist`, `build`, `out`, `target`, `.next`, `coverage`,
  `__pycache__`, `.pytest_cache`, `.mypy_cache`, `.ruff_cache`.
- Generated: lock files (`package-lock.json`, `yarn.lock`, `pnpm-lock.yaml`, `uv.lock`,
  `poetry.lock`), `*.min.js`, `*.min.css`, `*.map`, `*_pb2.py`, `*.generated.*`, or one of
  `@generated`, `Code generated`, `DO NOT EDIT`, `auto-generated` (any case) in the first
  5 lines.
- Minified (`.js`, `.ts`, `.css`, `.json`): larger than 5 KB with an average line over 200
  characters, or any line over 5,000 characters.
- Nested `.gitignore` files apply. Manifests are read even when an ignore rule matches, but
  not inside dependency or build folders.
- Language by extension: `.py` Python; `.ts`, `.tsx` TypeScript; `.js`, `.jsx`, `.mjs`,
  `.cjs` JavaScript; other text files use their extension, or `unknown`.
- More than 2,000 indexable files fails the job with the actual count.

## Secrets

These files are never stored: `.env` and `.env.*` (except `.env.example`, `.env.sample`
and `.env.template`), `*.pem`, `*.key`, `*.p12`, `*.pfx`, `*.jks`, `*.keystore`, `id_rsa`,
`id_ecdsa`, `id_ed25519`, `.npmrc`, `.pypirc`, `.netrc`, `credentials.json`, `*.tfstate`. Other files pass through pattern rules for common key and token
formats and assignments of secret-looking names. A match is replaced with `[REDACTED]`
without changing the number of lines, before anything is stored or sent. Pattern rules
will miss some secrets; this limit is stated in the interface and the README.

| Pattern | Matches |
| --- | --- |
| Private key | `-----BEGIN ... PRIVATE KEY-----` to its end line |
| AWS access key id | `AKIA` or `ASIA` then 16 capitals or digits |
| GitHub token | `ghp_`, `gho_`, `ghu_`, `ghs_`, `ghr_` then 36 or more characters; `github_pat_` |
| Model service keys | `sk-ant-`, `sk-` or `pa-` then 20 or more key characters; `al-` likewise when it holds a digit |
| Slack, Google, Stripe | `xox[abprs]-...`; `AIza` then 35 characters; `sk_live_`, `rk_live_` |
| JSON web token | Three base64url parts, the first two starting `eyJ` |
| Password in a URL | `scheme://user:password@host` (only the password) |
| Named assignment | A name containing `password`, `passwd`, `secret`, `token`, `api_key`, `apikey`, `client_secret` or `private_key` given a quoted value of 8 or more characters |

Named assignments are ignored when the value is a placeholder: it contains `example`,
`changeme`, `your_` or `xxx`, or has the form `<...>` or `${...}`.

## Analysis

- **Symbols**, including nested ones, with parent, signature and line range. Python:
  module, class, function, method, constant. TypeScript and JavaScript: class, function
  (including named arrow functions and components), method, interface, type, enum, exported
  constant. A range starts at the decorator or leading comment.
- **Lines**: 1-based, both ends included, CRLF counts as one line. Dependencies and imports
  keep start and end.
- **Endpoints**: FastAPI route decorators and `APIRouter`/`include_router` prefixes; Flask
  `route`, method shortcuts and blueprints; Express `app`/`router` methods and `use`
  mounts, joining literal prefixes. One row per method; anonymous handlers are empty;
  non-literal paths are stored with `resolved = false`.
- **Dependencies**: `pyproject.toml` (project, optional, dependency groups, Poetry),
  `requirements*.txt` including files under a `requirements/` folder, and `package.json`.
  An invalid manifest is reported and skipped; every manifest is read; duplicates are kept
  with their manifest.
- **Imports**: resolved to a repository file (relative paths, Python package roots) or to
  a declared package (with a small table for names that differ, such as `yaml` and
  `PyYAML`); otherwise unresolved.

Details of what is read:

- A file with a syntax error is `partial` when something was found and `not_parsed`
  otherwise. Languages without a parser are `not_parsed`.
- A manifest that cannot be read is marked `not_parsed` and counted with the parse
  problems. In a requirements file an unreadable line is skipped and the rest is kept.
  Files whose name contains `dev` or `test` count as development dependencies.
- Manifest line numbers are found by searching the text and can be missing.

## Chunking

| Content | Rule |
| --- | --- |
| Function or method | One piece, including decorators and the comment above |
| Class | One header piece (declaration and fields) and one piece per method; a class of about 400 tokens or less stays whole |
| Module level code | Imports and top-level statements grouped |
| Unit over about 1,500 tokens | Split at child statements, then by line windows with 10 lines of overlap |
| Markdown | By heading, split if oversized |
| Other text and unparsed files | 80 line windows with 10 lines of overlap |

Each piece keeps its exact start and end line, path, language, file kind, symbol name and
kind. A header with path, language and symbol is added to the text that is embedded but is
not part of the cited lines. Token counts are estimated at four characters per token.

A large class gives pieces for the code between its methods as well as its header. Other
documentation formats, such as reStructuredText, use line windows. A very long line stays
one piece; only the text sent to the search service is cut, at 24,000 characters.
Statements are found by indentation.
