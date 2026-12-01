-- Chats, their messages, citations and how each answer was found. See data-model.md.
create table conversation (
    id text primary key,
    repository_id text not null references repository (id) on delete cascade,
    title text not null check (length(title) between 1 and 200),
    created_at text not null,
    updated_at text not null
);
create index conversation_repository on conversation (repository_id, updated_at, id);

create table message (
    id text primary key,
    conversation_id text not null references conversation (id) on delete cascade,
    -- A question takes an even number and its answer the next one, so a retry fits.
    sequence integer not null check (sequence >= 0),
    role text not null check (role in ('user', 'assistant')),
    content text not null,
    status text not null check (status in ('pending', 'done', 'stopped', 'failed')),
    outcome text check (outcome in ('answered', 'partly_supported', 'not_enough_evidence')),
    unsupported_spans text not null default '[]',
    closest_files text not null default '[]',
    tips text not null default '[]',
    truncated integer not null default 0 check (truncated in (0, 1)),
    search_limited integer not null default 0 check (search_limited in (0, 1)),
    history_trimmed integer not null default 0 check (history_trimmed in (0, 1)),
    -- No foreign key: history outlives the version it was answered from.
    version_id integer,
    model text,
    prompt_version text,
    trace_id text not null,
    created_at text not null,
    unique (conversation_id, sequence)
);
create index message_pending on message (status) where status = 'pending';

create table citation (
    id text primary key,
    message_id text not null references message (id) on delete cascade,
    ordinal integer not null check (ordinal >= 1),
    answer_start integer not null check (answer_start >= 0),
    answer_end integer not null check (answer_end >= answer_start),
    file_path text not null,
    line_start integer not null check (line_start >= 1),
    line_end integer not null check (line_end >= line_start),
    excerpt text not null,
    version_id integer not null
);
create index citation_message on citation (message_id, ordinal);

create table answer_trace (
    message_id text primary key references message (id) on delete cascade,
    search_plan text not null,
    candidates text not null,
    citation_check text,
    usage text not null,
    -- Decimal text, saved once and never recalculated.
    estimated_cost_usd text,
    timings text not null
);
