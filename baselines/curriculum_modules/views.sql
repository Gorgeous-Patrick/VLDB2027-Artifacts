-- Ordinary non-materialized views over the unchanged anchors table.
-- No indexes, precomputed traversal, filter answers, or cached results.
CREATE VIEW vw_ext_curriculum_modules_rootchildren AS
SELECT n.id,e.id AS edge_id,e.src AS parent_id,n.root_id AS owner_id,e.seq,
 n.props->'archetype'->>'key' AS key,
 (n.props->'archetype'->>'level')::integer AS level,
 n.arch_type AS node_type,(n.props->'archetype'->>'hours')::integer AS hours,
 (n.props->'archetype'->>'published')::boolean AS published
FROM anchors e JOIN anchors n ON n.id=e.dst
WHERE e.kind='EdgeAnchor' AND NOT e.undirected AND n.kind='NodeAnchor'
 AND n.arch_type='Module' AND e.root_id=n.root_id;

CREATE VIEW vw_ext_curriculum_modules_submodulechildren AS
SELECT n.id,e.id AS edge_id,e.src AS parent_id,n.root_id AS owner_id,e.seq,
 n.props->'archetype'->>'key' AS key,
 (n.props->'archetype'->>'level')::integer AS level,
 n.arch_type AS node_type,(n.props->'archetype'->>'hours')::integer AS hours,
 (n.props->'archetype'->>'published')::boolean AS published
FROM anchors e JOIN anchors n ON n.id=e.dst
WHERE e.kind='EdgeAnchor' AND NOT e.undirected AND n.kind='NodeAnchor'
 AND n.arch_type='Module' AND e.root_id=n.root_id AND e.arch_type='Submodule';

CREATE VIEW vw_ext_curriculum_modules_teacheschildren AS
SELECT n.id,e.id AS edge_id,e.src AS parent_id,n.root_id AS owner_id,e.seq,
 n.props->'archetype'->>'key' AS key,
 (n.props->'archetype'->>'level')::integer AS level,
 n.arch_type AS node_type,(n.props->'archetype'->>'minutes')::integer AS minutes,
 (n.props->'archetype'->>'released')::boolean AS released
FROM anchors e JOIN anchors n ON n.id=e.dst
WHERE e.kind='EdgeAnchor' AND NOT e.undirected AND n.kind='NodeAnchor'
 AND n.arch_type='Lesson' AND e.root_id=n.root_id AND e.arch_type='Teaches';

CREATE VIEW vw_ext_curriculum_modules_practiceschildren AS
SELECT n.id,e.id AS edge_id,e.src AS parent_id,n.root_id AS owner_id,e.seq,
 n.props->'archetype'->>'key' AS key,
 (n.props->'archetype'->>'level')::integer AS level,
 n.arch_type AS node_type,(n.props->'archetype'->>'points')::integer AS points,
 (n.props->'archetype'->>'enabled')::boolean AS enabled
FROM anchors e JOIN anchors n ON n.id=e.dst
WHERE e.kind='EdgeAnchor' AND NOT e.undirected AND n.kind='NodeAnchor'
 AND n.arch_type='Exercise' AND e.root_id=n.root_id AND e.arch_type='Practices';
