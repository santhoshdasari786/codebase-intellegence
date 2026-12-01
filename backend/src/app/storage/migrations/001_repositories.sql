-- Repositories, their indexed versions and indexing jobs. See docs/reference/data-model.md.
create table repository (
    id text primary key,
    name text not null,
    source_type text not null check (source_type in ('github', 'zip')),
    source_key text not null unique,
    source_url text,
    ref text,
    -- Checked at commit, because a repository and its versions reference each other.
    current_version_id integer
        references repository_version (id) deferrable initially deferred,
    delete_requested_at text,
    created_at text not null,
    updated_at text not null
);
create index repository_created on repository (created_at, id);

create table repository_version (
    -- Never reused: it partitions the search vectors.
    id integer primary key autoincrement,
    repository_id text not null references repository (id) on delete cascade,
    status text not null check (status in ('staging', 'current')),
    revision text not null,
    embedding_model text not null,
    embedding_dimensions integer not null check (embedding_dimensions > 0),
    indexed_at text,
    summary text
);
create index repository_version_repository on repository_version (repository_id);

create table ingestion_job (
    id text primary key,
    repository_id text not null references repository (id) on delete cascade,
    version_id integer references repository_version (id) on delete set null,
    kind text not null check (kind in ('index', 'reindex')),
    status text not null
        check (status in ('queued', 'running', 'succeeded', 'failed', 'cancelled')),
    stage text check (stage in (
        'fetching', 'extracting', 'discovering', 'analysing',
        'chunking', 'embedding', 'publishing')),
    progress_done integer not null default 0 check (progress_done >= 0),
    progress_total integer not null default 0 check (progress_total >= 0),
    error_code text,
    error_message text,
    error_details text,
    trace_id text not null,
    created_at text not null,
    started_at text,
    finished_at text
);
create unique index ingestion_job_one_active on ingestion_job (repository_id)
    where status in ('queued', 'running');
create index ingestion_job_repository on ingestion_job (repository_id, created_at);
create index ingestion_job_queue on ingestion_job (status, created_at);
