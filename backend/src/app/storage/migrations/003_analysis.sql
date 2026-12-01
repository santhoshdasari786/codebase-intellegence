-- What analysis found in a version. See docs/reference/data-model.md.
create table symbol (
    id text primary key,
    version_id integer not null references repository_version (id) on delete cascade,
    file_id text not null references file (id) on delete cascade,
    name text not null,
    qualified_name text not null,
    kind text not null check (kind in (
        'module', 'class', 'function', 'method', 'interface', 'type', 'enum', 'constant')),
    parent_id text references symbol (id) deferrable initially deferred,
    signature text,
    line_start integer not null check (line_start >= 1),
    line_end integer not null check (line_end >= line_start)
);
create index symbol_name on symbol (version_id, name);
create index symbol_file on symbol (file_id);
create index symbol_parent on symbol (parent_id);

create table dependency (
    id text primary key,
    version_id integer not null references repository_version (id) on delete cascade,
    name text not null,
    normalized_name text not null,
    ecosystem text not null check (ecosystem in ('pypi', 'npm')),
    "constraint" text,
    scope text not null
        check (scope in ('runtime', 'development', 'optional', 'peer')),
    manifest_file_id text not null references file (id) on delete cascade,
    line_start integer check (line_start >= 1),
    line_end integer check (line_end >= line_start)
);
create index dependency_name on dependency (version_id, normalized_name);
create index dependency_manifest on dependency (manifest_file_id);

create table endpoint (
    id text primary key,
    version_id integer not null references repository_version (id) on delete cascade,
    file_id text not null references file (id) on delete cascade,
    framework text not null check (framework in ('fastapi', 'flask', 'express')),
    method text not null,
    path text not null,
    resolved integer not null check (resolved in (0, 1)),
    handler text,
    line_start integer not null check (line_start >= 1),
    line_end integer not null check (line_end >= line_start)
);
create index endpoint_path on endpoint (version_id, path);
create index endpoint_file on endpoint (file_id);

create table import_edge (
    id text primary key,
    version_id integer not null references repository_version (id) on delete cascade,
    file_id text not null references file (id) on delete cascade,
    raw_target text not null,
    target_file_id text references file (id) on delete cascade,
    dependency_id text references dependency (id) on delete cascade,
    resolution text not null
        check (resolution in ('file', 'package', 'stdlib', 'unresolved')),
    line_start integer not null check (line_start >= 1),
    line_end integer not null check (line_end >= line_start),
    check ((resolution = 'file') = (target_file_id is not null)),
    check ((resolution = 'package') = (dependency_id is not null))
);
create index import_edge_file on import_edge (file_id);
create index import_edge_target on import_edge (target_file_id);
create index import_edge_dependency on import_edge (dependency_id);
create index import_edge_version on import_edge (version_id);
