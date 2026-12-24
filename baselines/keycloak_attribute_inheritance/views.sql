-- Ordinary views over the SAME Jac anchors; no indexes or materialization.
-- Scope: current directed, exact-type, single-owner validated fixtures.
CREATE VIEW vw_rf_kc_user AS
SELECT u.id,u.root_id AS owner_id,u.props->'archetype'->>'key' AS key
FROM anchors u WHERE u.kind='NodeAnchor' AND u.arch_type='UserAccount';

CREATE VIEW vw_rf_kc_attribute AS
SELECT e.id AS edge_id,e.src AS parent_id,a.root_id AS owner_id,a.id,
 a.props->'archetype'->>'key' AS key,a.props->'archetype'->>'name' AS name,
 a.props->'archetype'->>'value' AS value,
 (a.props->'archetype'->>'position')::integer AS position
FROM anchors e JOIN anchors a ON a.id=e.dst
WHERE e.kind='EdgeAnchor' AND e.arch_type='HasAttribute' AND NOT e.undirected
 AND a.kind='NodeAnchor' AND a.arch_type='Attribute' AND e.root_id=a.root_id;

CREATE VIEW vw_rf_kc_group AS
SELECT g.id,g.root_id AS owner_id,g.props->'archetype'->>'key' AS key,
 (g.props->'archetype'->>'port_order')::integer AS port_order,
 g.props->'archetype'->>'parent_key' AS parent_key
FROM anchors g WHERE g.kind='NodeAnchor' AND g.arch_type='Group';

CREATE VIEW vw_rf_kc_member_group AS
SELECT e.id AS edge_id,e.src AS user_id,g.*
FROM anchors e JOIN vw_rf_kc_group g ON g.id=e.dst
WHERE e.kind='EdgeAnchor' AND e.arch_type='MemberOf' AND NOT e.undirected
 AND e.root_id=g.owner_id;

CREATE VIEW vw_rf_kc_parent_group AS
SELECT e.id AS edge_id,e.src AS child_id,g.*
FROM anchors e JOIN vw_rf_kc_group g ON g.id=e.dst
WHERE e.kind='EdgeAnchor' AND e.arch_type='ParentGroup' AND NOT e.undirected
 AND e.root_id=g.owner_id;
