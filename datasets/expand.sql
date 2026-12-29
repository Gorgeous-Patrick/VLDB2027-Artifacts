-- The selected seed is copy 0. Only actor-owned components are replicated.
-- Each ID uses exactly the namespace, copy number and UUID of the recorded build.
CREATE TEMP TABLE seed (ordinal integer PRIMARY KEY, item jsonb NOT NULL);

CREATE FUNCTION pg_temp.copy_id(original text, copy_no bigint)
RETURNS uuid LANGUAGE sql STABLE STRICT AS $$
    SELECT md5(current_setting('vw.namespace') || ':' || copy_no::text ||
               ':' || original::uuid::text)::uuid
$$;

-- Rewrite only the typed identity paths identified by clone_layout.py.
-- For Atlas, some business fields also refer to other objects by GUID.
CREATE FUNCTION pg_temp.copy_props(props jsonb, paths jsonb, copy_no bigint)
RETURNS jsonb LANGUAGE plpgsql STABLE STRICT AS $$
DECLARE
    ref jsonb;
    new_id text;
BEGIN
    FOR ref IN SELECT * FROM jsonb_array_elements(paths) LOOP
        new_id := pg_temp.copy_id(ref->>'uuid', copy_no)::text;
        IF (ref->>'hex')::boolean THEN
            new_id := replace(new_id, '-', '');
        END IF;
        props := jsonb_set(props, ARRAY(SELECT jsonb_array_elements_text(ref->'path')),
                           to_jsonb(new_id), false);
    END LOOP;
    RETURN props;
END
$$;
