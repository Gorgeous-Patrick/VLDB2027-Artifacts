-- Ordinary non-materialized views over the unchanged anchors table.
-- No indexes, precomputed traversal, filter answers, or cached results.
CREATE VIEW vw_ext_network_faults_rootchildren AS
SELECT n.id,e.id AS edge_id,e.src AS parent_id,n.root_id AS owner_id,e.seq,
 n.props->'archetype'->>'key' AS key,
 (n.props->'archetype'->>'level')::integer AS level,
 n.arch_type AS node_type,(n.props->'archetype'->>'power')::integer AS power,
 (n.props->'archetype'->>'online')::boolean AS online
FROM anchors e JOIN anchors n ON n.id=e.dst
WHERE e.kind='EdgeAnchor' AND NOT e.undirected AND n.kind='NodeAnchor'
 AND n.arch_type='Site' AND e.root_id=n.root_id;

CREATE VIEW vw_ext_network_faults_hasrackchildren AS
SELECT n.id,e.id AS edge_id,e.src AS parent_id,n.root_id AS owner_id,e.seq,
 n.props->'archetype'->>'key' AS key,
 (n.props->'archetype'->>'level')::integer AS level,
 n.arch_type AS node_type,(n.props->'archetype'->>'load')::integer AS load,
 (n.props->'archetype'->>'powered')::boolean AS powered
FROM anchors e JOIN anchors n ON n.id=e.dst
WHERE e.kind='EdgeAnchor' AND NOT e.undirected AND n.kind='NodeAnchor'
 AND n.arch_type='Rack' AND e.root_id=n.root_id AND e.arch_type='HasRack';

CREATE VIEW vw_ext_network_faults_hasdevicechildren AS
SELECT n.id,e.id AS edge_id,e.src AS parent_id,n.root_id AS owner_id,e.seq,
 n.props->'archetype'->>'key' AS key,
 (n.props->'archetype'->>'level')::integer AS level,
 n.arch_type AS node_type,(n.props->'archetype'->>'risk')::integer AS risk,
 (n.props->'archetype'->>'online')::boolean AS online
FROM anchors e JOIN anchors n ON n.id=e.dst
WHERE e.kind='EdgeAnchor' AND NOT e.undirected AND n.kind='NodeAnchor'
 AND n.arch_type='Device' AND e.root_id=n.root_id AND e.arch_type='HasDevice';

CREATE VIEW vw_ext_network_faults_uplinkchildren AS
SELECT n.id,e.id AS edge_id,e.src AS parent_id,n.root_id AS owner_id,e.seq,
 n.props->'archetype'->>'key' AS key,
 (n.props->'archetype'->>'level')::integer AS level,
 n.arch_type AS node_type,(n.props->'archetype'->>'latency')::integer AS latency,
 (n.props->'archetype'->>'up')::boolean AS up
FROM anchors e JOIN anchors n ON n.id=e.dst
WHERE e.kind='EdgeAnchor' AND NOT e.undirected AND n.kind='NodeAnchor'
 AND n.arch_type='Link' AND e.root_id=n.root_id AND e.arch_type='Uplink';

CREATE VIEW vw_ext_network_faults_reacheschildren AS
SELECT n.id,e.id AS edge_id,e.src AS parent_id,n.root_id AS owner_id,e.seq,
 n.props->'archetype'->>'key' AS key,
 (n.props->'archetype'->>'level')::integer AS level,
 n.arch_type AS node_type,(n.props->'archetype'->>'power')::integer AS power,
 (n.props->'archetype'->>'online')::boolean AS online
FROM anchors e JOIN anchors n ON n.id=e.dst
WHERE e.kind='EdgeAnchor' AND NOT e.undirected AND n.kind='NodeAnchor'
 AND n.arch_type='Site' AND e.root_id=n.root_id AND e.arch_type='Reaches';
