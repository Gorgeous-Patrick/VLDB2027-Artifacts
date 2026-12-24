-- Ordinary non-materialized views over the unchanged anchors table.
-- No indexes, precomputed traversal, filter answers, or cached results.
CREATE VIEW vw_ext_assembly_bom_rootchildren AS
SELECT n.id,e.id AS edge_id,e.src AS parent_id,n.root_id AS owner_id,e.seq,
 n.props->'archetype'->>'key' AS key,
 (n.props->'archetype'->>'level')::integer AS level,
 n.arch_type AS node_type,(n.props->'archetype'->>'overhead')::integer AS overhead,
 (n.props->'archetype'->>'released')::boolean AS released
FROM anchors e JOIN anchors n ON n.id=e.dst
WHERE e.kind='EdgeAnchor' AND NOT e.undirected AND n.kind='NodeAnchor'
 AND n.arch_type='Part' AND e.root_id=n.root_id;

CREATE VIEW vw_ext_assembly_bom_subassemblychildren AS
SELECT n.id,e.id AS edge_id,e.src AS parent_id,n.root_id AS owner_id,e.seq,
 n.props->'archetype'->>'key' AS key,
 (n.props->'archetype'->>'level')::integer AS level,
 n.arch_type AS node_type,(n.props->'archetype'->>'overhead')::integer AS overhead,
 (n.props->'archetype'->>'released')::boolean AS released
FROM anchors e JOIN anchors n ON n.id=e.dst
WHERE e.kind='EdgeAnchor' AND NOT e.undirected AND n.kind='NodeAnchor'
 AND n.arch_type='Part' AND e.root_id=n.root_id AND e.arch_type='Subassembly';

CREATE VIEW vw_ext_assembly_bom_consumeschildren AS
SELECT n.id,e.id AS edge_id,e.src AS parent_id,n.root_id AS owner_id,e.seq,
 n.props->'archetype'->>'key' AS key,
 (n.props->'archetype'->>'level')::integer AS level,
 n.arch_type AS node_type,(n.props->'archetype'->>'mass')::integer AS mass,
 (n.props->'archetype'->>'available')::boolean AS available
FROM anchors e JOIN anchors n ON n.id=e.dst
WHERE e.kind='EdgeAnchor' AND NOT e.undirected AND n.kind='NodeAnchor'
 AND n.arch_type='Material' AND e.root_id=n.root_id AND e.arch_type='Consumes';
