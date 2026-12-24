-- Ordinary views over the identical native anchors, no materialized closure or added index.
-- Declared subset: exact types/module, directed relationships, one owner; all nodes ACTIVE.
CREATE VIEW vw_atlas_dataset AS
SELECT n.id, n.root_id AS owner_id,
 n.props->'archetype'->>'key' AS key, n.props->'archetype'->>'guid' AS guid,
 n.props->'archetype'->>'type_name' AS type_name, n.props->'archetype'->>'name' AS name,
 n.props->'archetype'->>'qualified_name' AS qualified_name, n.props->'archetype'->>'status' AS status
FROM anchors n WHERE n.kind='NodeAnchor' AND n.arch_type='AtlasDataset' AND n.arch_module='server';

-- Physical process -> dataset input edge; traverse IN from the dataset to its process.
CREATE VIEW vw_atlas_input AS
SELECT n.id, n.root_id AS owner_id, e.id AS edge_id, e.dst AS parent_id, e.seq,
 e.props->'archetype'->>'guid' AS relationship_guid,
 e.props->'archetype'->>'process_guid' AS process_guid,
 e.props->'archetype'->>'dataset_guid' AS dataset_guid,
 n.props->'archetype'->>'key' AS key, n.props->'archetype'->>'guid' AS guid,
 n.props->'archetype'->>'type_name' AS type_name, n.props->'archetype'->>'name' AS name,
 n.props->'archetype'->>'qualified_name' AS qualified_name, n.props->'archetype'->>'status' AS status
FROM anchors e JOIN anchors n ON n.id=e.src JOIN anchors d ON d.id=e.dst
WHERE e.kind='EdgeAnchor' AND e.arch_type='AtlasProcessInput' AND e.arch_module='server'
 AND NOT e.undirected AND n.kind='NodeAnchor' AND n.arch_type='AtlasProcess' AND n.arch_module='server'
 AND d.kind='NodeAnchor' AND d.arch_type='AtlasDataset' AND d.arch_module='server'
 AND e.root_id=n.root_id AND d.root_id=n.root_id;

-- Physical process -> dataset output edge; traverse OUT from process to dataset.
CREATE VIEW vw_atlas_output AS
SELECT n.id, n.root_id AS owner_id, e.id AS edge_id, e.src AS parent_id, e.seq,
 e.props->'archetype'->>'guid' AS relationship_guid,
 e.props->'archetype'->>'process_guid' AS process_guid,
 e.props->'archetype'->>'dataset_guid' AS dataset_guid,
 n.props->'archetype'->>'key' AS key, n.props->'archetype'->>'guid' AS guid,
 n.props->'archetype'->>'type_name' AS type_name, n.props->'archetype'->>'name' AS name,
 n.props->'archetype'->>'qualified_name' AS qualified_name, n.props->'archetype'->>'status' AS status
FROM anchors e JOIN anchors n ON n.id=e.dst JOIN anchors p ON p.id=e.src
WHERE e.kind='EdgeAnchor' AND e.arch_type='AtlasProcessOutput' AND e.arch_module='server'
 AND NOT e.undirected AND n.kind='NodeAnchor' AND n.arch_type='AtlasDataset' AND n.arch_module='server'
 AND p.kind='NodeAnchor' AND p.arch_type='AtlasProcess' AND p.arch_module='server'
 AND e.root_id=n.root_id AND p.root_id=n.root_id;
