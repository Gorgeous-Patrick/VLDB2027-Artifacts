-- Jac PostgreSQL DDL from store, identity_storage.pg and scale/persistence/pg.
CREATE TABLE IF NOT EXISTS anchors (
    id             uuid PRIMARY KEY,
    kind           text NOT NULL,
    arch_type      text NOT NULL DEFAULT '',
    arch_module    text NOT NULL DEFAULT '',
    fingerprint    text NOT NULL DEFAULT '',
    root_id        uuid,
    src            uuid,
    dst            uuid,
    undirected     boolean NOT NULL DEFAULT false,
    props          jsonb NOT NULL DEFAULT '{}'::jsonb,
    format_version integer NOT NULL DEFAULT 1,
    version        bigint NOT NULL DEFAULT 0,
    updated_at     timestamptz NOT NULL DEFAULT now(),
    seq            bigserial
);

CREATE INDEX IF NOT EXISTS idx_anchors_src
    ON anchors (src, arch_type) WHERE src IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_anchors_dst
    ON anchors (dst, arch_type) WHERE dst IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_anchors_edge_src_type_order
    ON anchors (src, arch_type, seq, id)
    INCLUDE (dst, undirected)
    WHERE kind = 'EdgeAnchor' AND src IS NOT NULL AND dst IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_anchors_edge_dst_type_order
    ON anchors (dst, arch_type, seq, id)
    INCLUDE (src, undirected)
    WHERE kind = 'EdgeAnchor' AND src IS NOT NULL AND dst IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_anchors_kind_type
    ON anchors (kind, arch_type);

CREATE INDEX IF NOT EXISTS idx_anchors_root
    ON anchors (root_id) WHERE root_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS graph_types (
    type_name text NOT NULL,
    ancestor  text NOT NULL,
    PRIMARY KEY (type_name, ancestor)
);

CREATE TABLE IF NOT EXISTS kv_state (
    key        text PRIMARY KEY,
    value      text NOT NULL,
    expires_at timestamptz,
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS quarantine (
    missing_id  uuid NOT NULL,
    referrer_id uuid,
    kind        text NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (missing_id, kind)
);

CREATE TABLE IF NOT EXISTS identity_users (
    user_id text PRIMARY KEY,
    doc     jsonb NOT NULL
);

CREATE TABLE IF NOT EXISTS identity_lookups (
    value_normalized text PRIMARY KEY,
    user_id          text NOT NULL
);

CREATE TABLE IF NOT EXISTS sso_lookups (
    provider    text NOT NULL,
    external_id text NOT NULL,
    user_id     text NOT NULL,
    PRIMARY KEY (provider, external_id)
);

CREATE INDEX IF NOT EXISTS idx_identity_lookups_user
    ON identity_lookups (user_id);

CREATE TABLE IF NOT EXISTS jac_docs (
    collection text NOT NULL,
    id text NOT NULL,
    doc jsonb NOT NULL,
    PRIMARY KEY (collection, id)
);
