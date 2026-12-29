-- Insert one recorded batch. PostgreSQL assigns seq in component and edge order.
INSERT INTO anchors
    (id, kind, arch_type, arch_module, fingerprint, root_id, src, dst,
     undirected, props, format_version, version, updated_at)
SELECT pg_temp.copy_id(item->>'id', c),
       item->>'kind', item->>'arch_type', item->>'arch_module', item->>'fingerprint',
       pg_temp.copy_id(item->>'root_id', c),
       pg_temp.copy_id(item->>'src', c),
       pg_temp.copy_id(item->>'dst', c),
       (item->>'undirected')::boolean,
       pg_temp.copy_props(item->'props', item->'remap_paths', c),
       (item->>'format_version')::int, (item->>'version')::bigint,
       (item->>'updated_at')::timestamptz
FROM generate_series($1::int, $2::int) AS c
CROSS JOIN pg_temp.seed
ORDER BY c, ordinal;
