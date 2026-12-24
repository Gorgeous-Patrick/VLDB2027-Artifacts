-- Ordinary non-materialized views over the unchanged anchors table.
-- No indexes, precomputed traversal, filter answers, or cached results.
CREATE VIEW vw_ext_legal_evidence_rootchildren AS
SELECT n.id,e.id AS edge_id,e.src AS parent_id,n.root_id AS owner_id,e.seq,
 n.props->'archetype'->>'key' AS key,
 (n.props->'archetype'->>'level')::integer AS level,
 n.arch_type AS node_type,(n.props->'archetype'->>'disputed')::integer AS disputed,
 (n.props->'archetype'->>'open')::boolean AS open
FROM anchors e JOIN anchors n ON n.id=e.dst
WHERE e.kind='EdgeAnchor' AND NOT e.undirected AND n.kind='NodeAnchor'
 AND n.arch_type='Case' AND e.root_id=n.root_id;

CREATE VIEW vw_ext_legal_evidence_scheduleschildren AS
SELECT n.id,e.id AS edge_id,e.src AS parent_id,n.root_id AS owner_id,e.seq,
 n.props->'archetype'->>'key' AS key,
 (n.props->'archetype'->>'level')::integer AS level,
 n.arch_type AS node_type,(n.props->'archetype'->>'minutes')::integer AS minutes,
 (n.props->'archetype'->>'held')::boolean AS held
FROM anchors e JOIN anchors n ON n.id=e.dst
WHERE e.kind='EdgeAnchor' AND NOT e.undirected AND n.kind='NodeAnchor'
 AND n.arch_type='Hearing' AND e.root_id=n.root_id AND e.arch_type='Schedules';

CREATE VIEW vw_ext_legal_evidence_presentschildren AS
SELECT n.id,e.id AS edge_id,e.src AS parent_id,n.root_id AS owner_id,e.seq,
 n.props->'archetype'->>'key' AS key,
 (n.props->'archetype'->>'level')::integer AS level,
 n.arch_type AS node_type,(n.props->'archetype'->>'weight')::integer AS weight,
 (n.props->'archetype'->>'admissible')::boolean AS admissible
FROM anchors e JOIN anchors n ON n.id=e.dst
WHERE e.kind='EdgeAnchor' AND NOT e.undirected AND n.kind='NodeAnchor'
 AND n.arch_type='Exhibit' AND e.root_id=n.root_id AND e.arch_type='Presents';

CREATE VIEW vw_ext_legal_evidence_supportedbychildren AS
SELECT n.id,e.id AS edge_id,e.src AS parent_id,n.root_id AS owner_id,e.seq,
 n.props->'archetype'->>'key' AS key,
 (n.props->'archetype'->>'level')::integer AS level,
 n.arch_type AS node_type,(n.props->'archetype'->>'authority')::integer AS authority,
 (n.props->'archetype'->>'accepted')::boolean AS accepted
FROM anchors e JOIN anchors n ON n.id=e.dst
WHERE e.kind='EdgeAnchor' AND NOT e.undirected AND n.kind='NodeAnchor'
 AND n.arch_type='Citation' AND e.root_id=n.root_id AND e.arch_type='SupportedBy';

CREATE VIEW vw_ext_legal_evidence_citescasechildren AS
SELECT n.id,e.id AS edge_id,e.src AS parent_id,n.root_id AS owner_id,e.seq,
 n.props->'archetype'->>'key' AS key,
 (n.props->'archetype'->>'level')::integer AS level,
 n.arch_type AS node_type,(n.props->'archetype'->>'disputed')::integer AS disputed,
 (n.props->'archetype'->>'open')::boolean AS open
FROM anchors e JOIN anchors n ON n.id=e.dst
WHERE e.kind='EdgeAnchor' AND NOT e.undirected AND n.kind='NodeAnchor'
 AND n.arch_type='Case' AND e.root_id=n.root_id AND e.arch_type='CitesCase';
