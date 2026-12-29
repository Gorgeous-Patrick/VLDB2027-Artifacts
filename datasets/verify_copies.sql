-- Check every background row from its position in the original import.
-- $1 is the number of seed rows, $2 the width of one copy, $3 the total.
-- With a unique primary key and an exact row count, any missing or duplicated
-- position must also produce an out-of-range position or an incorrect ID.
WITH copies AS (
    SELECT a.*, (seq - $1::bigint - 1) / $2::bigint + 1 AS copy_no,
           (seq - $1::bigint - 1) % $2::bigint + 5 AS source_seq
    FROM anchors a
    WHERE seq > $1 OR seq < 1
)
SELECT a.seq
FROM copies a
LEFT JOIN pg_temp.seed s ON s.ordinal = a.source_seq
WHERE a.seq < 1 OR a.seq > $3 OR s.ordinal IS NULL
   OR a.id IS DISTINCT FROM pg_temp.copy_id(item->>'id', copy_no)
   OR a.root_id IS DISTINCT FROM pg_temp.copy_id(item->>'root_id', copy_no)
   OR a.src IS DISTINCT FROM pg_temp.copy_id(item->>'src', copy_no)
   OR a.dst IS DISTINCT FROM pg_temp.copy_id(item->>'dst', copy_no)
   OR a.kind <> item->>'kind'
   OR a.arch_type <> item->>'arch_type'
   OR a.arch_module <> item->>'arch_module'
   OR a.fingerprint <> item->>'fingerprint'
   OR a.undirected <> (item->>'undirected')::boolean
   OR a.format_version <> (item->>'format_version')::integer
   OR a.version <> (item->>'version')::bigint
   OR a.updated_at <> (item->>'updated_at')::timestamptz
   OR a.props IS DISTINCT FROM pg_temp.copy_props(item->'props', item->'remap_paths', copy_no)
LIMIT 5;
