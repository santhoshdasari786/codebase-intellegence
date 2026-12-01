-- Files of an indexed version. Content is stored redacted. See docs/reference/data-model.md.
create table file (
    id text primary key,
    version_id integer not null references repository_version (id) on delete cascade,
    path text not null,
    language text,
    kind text not null
        check (kind in ('source', 'test', 'docs', 'config', 'manifest', 'other')),
    size_bytes integer not null check (size_bytes >= 0),
    line_count integer check (line_count >= 0),
    status text not null check (status in ('indexed', 'skipped')),
    skip_reason text check (skip_reason in (
        'vcs', 'dependency_dir', 'build_output', 'binary', 'generated', 'minified',
        'ignored', 'secret_file', 'too_large', 'encoding', 'lfs_pointer', 'link')),
    parse_status text not null default 'not_parsed'
        check (parse_status in ('parsed', 'partial', 'not_parsed')),
    content text,
    redaction_count integer not null default 0 check (redaction_count >= 0),
    unique (version_id, path),
    check ((status = 'skipped') = (skip_reason is not null)),
    check (status = 'indexed' or content is null)
);
