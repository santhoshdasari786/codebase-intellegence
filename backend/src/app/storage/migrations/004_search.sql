-- Pieces of files and the two indexes that search them. See docs/reference/data-model.md.
create table chunk (
    -- Never reused: it is the row id in both search indexes.
    id integer primary key autoincrement,
    version_id integer not null references repository_version (id) on delete cascade,
    file_id text not null references file (id) on delete cascade,
    symbol_id text references symbol (id) on delete cascade,
    line_start integer not null check (line_start >= 1),
    line_end integer not null check (line_end >= line_start),
    language text,
    file_kind text not null
        check (file_kind in ('source', 'test', 'docs', 'config', 'manifest', 'other')),
    symbol_kind text,
    content text not null,
    token_estimate integer not null check (token_estimate > 0)
);
create index chunk_version on chunk (version_id, id);
create index chunk_file on chunk (file_id);
create index chunk_symbol on chunk (symbol_id);

-- Virtual tables do not cascade: their rows are removed with the version.
create virtual table chunk_vector using vec0(
    chunk_id integer primary key,
    version_id integer partition key,
    language text,
    file_kind text,
    symbol_kind text,
    embedding float[1024] distance_metric=cosine
);
create virtual table chunk_fts using fts5(path, symbol_name, content, tokenize='trigram');
