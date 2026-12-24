-- Ordinary non-materialized views over the unchanged anchors table.
-- No indexes, precomputed traversal, filter answers, or cached results.
CREATE VIEW vw_ext_supply_provenance_rootchildren AS
SELECT n.id,e.id AS edge_id,e.src AS parent_id,n.root_id AS owner_id,e.seq,
 n.props->'archetype'->>'key' AS key,
 (n.props->'archetype'->>'level')::integer AS level,
 n.arch_type AS node_type,(n.props->'archetype'->>'units')::integer AS units,
 (n.props->'archetype'->>'released')::boolean AS released
FROM anchors e JOIN anchors n ON n.id=e.dst
WHERE e.kind='EdgeAnchor' AND NOT e.undirected AND n.kind='NodeAnchor'
 AND n.arch_type='Batch' AND e.root_id=n.root_id;

CREATE VIEW vw_ext_supply_provenance_producedbychildren AS
SELECT n.id,e.id AS edge_id,e.src AS parent_id,n.root_id AS owner_id,e.seq,
 n.props->'archetype'->>'key' AS key,
 (n.props->'archetype'->>'level')::integer AS level,
 n.arch_type AS node_type,(n.props->'archetype'->>'energy')::integer AS energy,
 (n.props->'archetype'->>'approved')::boolean AS approved
FROM anchors e JOIN anchors n ON n.id=e.dst
WHERE e.kind='EdgeAnchor' AND NOT e.undirected AND n.kind='NodeAnchor'
 AND n.arch_type='Process' AND e.root_id=n.root_id AND e.arch_type='ProducedBy';

CREATE VIEW vw_ext_supply_provenance_certifiedbychildren AS
SELECT n.id,e.id AS edge_id,e.src AS parent_id,n.root_id AS owner_id,e.seq,
 n.props->'archetype'->>'key' AS key,
 (n.props->'archetype'->>'level')::integer AS level,
 n.arch_type AS node_type,(n.props->'archetype'->>'score')::integer AS score,
 (n.props->'archetype'->>'valid')::boolean AS valid
FROM anchors e JOIN anchors n ON n.id=e.dst
WHERE e.kind='EdgeAnchor' AND NOT e.undirected AND n.kind='NodeAnchor'
 AND n.arch_type='Certificate' AND e.root_id=n.root_id AND e.arch_type='CertifiedBy';

CREATE VIEW vw_ext_supply_provenance_usesinputchildren AS
SELECT n.id,e.id AS edge_id,e.src AS parent_id,n.root_id AS owner_id,e.seq,
 n.props->'archetype'->>'key' AS key,
 (n.props->'archetype'->>'level')::integer AS level,
 n.arch_type AS node_type,(n.props->'archetype'->>'volume')::integer AS volume,
 (n.props->'archetype'->>'usable')::boolean AS usable
FROM anchors e JOIN anchors n ON n.id=e.dst
WHERE e.kind='EdgeAnchor' AND NOT e.undirected AND n.kind='NodeAnchor'
 AND n.arch_type='Input' AND e.root_id=n.root_id AND e.arch_type='UsesInput';

CREATE VIEW vw_ext_supply_provenance_frombatchchildren AS
SELECT n.id,e.id AS edge_id,e.src AS parent_id,n.root_id AS owner_id,e.seq,
 n.props->'archetype'->>'key' AS key,
 (n.props->'archetype'->>'level')::integer AS level,
 n.arch_type AS node_type,(n.props->'archetype'->>'units')::integer AS units,
 (n.props->'archetype'->>'released')::boolean AS released
FROM anchors e JOIN anchors n ON n.id=e.dst
WHERE e.kind='EdgeAnchor' AND NOT e.undirected AND n.kind='NodeAnchor'
 AND n.arch_type='Batch' AND e.root_id=n.root_id AND e.arch_type='FromBatch';
