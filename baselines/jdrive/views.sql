-- Ordinary (NOT MATERIALIZED) views; no extra indexes or stored answers.
-- Scope: validated directed, exact-type, single-owner fixtures only.
CREATE VIEW vw_holding AS
SELECT h.id, e.src AS account_id, e.seq, e.id AS edge_id,
 (h.props->'archetype'->>'holding_id')::integer AS holding_id,
 (h.props->'archetype'->>'quantity')::integer AS quantity,
 (h.props->'archetype'->>'purchase_price_cents')::integer AS purchase_price_cents,
 h.props->'archetype'->>'purchase_date' AS purchase_date,
 h.props->'archetype'->>'quote_symbol' AS quote_symbol
FROM anchors e JOIN anchors h ON h.id=e.dst
WHERE e.kind='EdgeAnchor' AND e.arch_type='OwnsHolding' AND NOT e.undirected
 AND h.kind='NodeAnchor' AND h.arch_type='Holding'
 AND e.root_id=h.root_id AND e.src=h.root_id;

CREATE VIEW vw_quote_for_holding AS
SELECT e.id AS edge_id, e.src AS holding_id, q.root_id AS owner_id, q.id AS quote_id,
 q.props->'archetype'->>'symbol' AS symbol,
 q.props->'archetype'->>'company_name' AS company_name,
 (q.props->'archetype'->>'price_cents')::integer AS price_cents,
 (q.props->'archetype'->>'open_cents')::integer AS open_cents,
 (q.props->'archetype'->>'low_cents')::integer AS low_cents,
 (q.props->'archetype'->>'high_cents')::integer AS high_cents,
 (q.props->'archetype'->>'change_cents')::integer AS change_cents,
 (q.props->'archetype'->>'volume')::integer AS volume
FROM anchors e JOIN anchors q ON q.id=e.dst
WHERE e.kind='EdgeAnchor' AND e.arch_type='QuotedBy' AND NOT e.undirected
 AND q.kind='NodeAnchor' AND q.arch_type='Quote' AND e.root_id=q.root_id;

CREATE VIEW vw_folder AS
SELECT f.id,f.root_id AS owner_id,
 f.props->'archetype'->>'name' AS name,
 f.props->'archetype'->>'created_at' AS created_at,
 f.props->'archetype'->>'updated_at' AS updated_at,
 (f.props->'archetype'->>'trashed')::boolean AS trashed
FROM anchors f WHERE f.kind='NodeAnchor' AND f.arch_type='Folder';

CREATE VIEW vw_child_folder AS
SELECT e.id AS edge_id,e.src AS parent_id,f.owner_id,f.id,e.seq,
 f.name,f.created_at,f.updated_at,f.trashed
FROM anchors e JOIN vw_folder f ON f.id=e.dst
WHERE e.kind='EdgeAnchor' AND e.arch_type='Contains' AND NOT e.undirected
 AND e.root_id=f.owner_id;
