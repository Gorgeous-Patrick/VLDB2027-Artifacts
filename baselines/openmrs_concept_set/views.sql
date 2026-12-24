-- Ordinary views over the SAME Jac anchors; no indexes or materialization.
-- Scope: current directed, exact-type, single-owner validated fixtures.
CREATE VIEW vw_rf_om_concept AS
SELECT c.id,c.root_id AS owner_id,c.props->'archetype'->>'key' AS key,
 (c.props->'archetype'->>'is_set')::boolean AS is_set,
 (c.props->'archetype'->>'retired')::boolean AS retired
FROM anchors c WHERE c.kind='NodeAnchor' AND c.arch_type='Concept';

CREATE VIEW vw_rf_om_membership AS
SELECT e.id AS edge_id,e.src AS parent_id,m.root_id AS owner_id,m.id,
 m.props->'archetype'->>'key' AS key,
 (m.props->'archetype'->>'sort_weight')::integer AS sort_weight
FROM anchors e JOIN anchors m ON m.id=e.dst
WHERE e.kind='EdgeAnchor' AND e.arch_type='HasMember' AND NOT e.undirected
 AND m.kind='NodeAnchor' AND m.arch_type='ConceptMember' AND e.root_id=m.root_id;

CREATE VIEW vw_rf_om_member_concept AS
SELECT e.id AS edge_id,e.src AS member_id,c.*
FROM anchors e JOIN vw_rf_om_concept c ON c.id=e.dst
WHERE e.kind='EdgeAnchor' AND e.arch_type='MemberConcept' AND NOT e.undirected
 AND e.root_id=c.owner_id;
