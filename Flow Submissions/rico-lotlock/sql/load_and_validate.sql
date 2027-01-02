CREATE TABLE lots AS SELECT * FROM read_json('lots.json', format='array', columns={lot_id:'VARCHAR', name:'VARCHAR', product:'VARCHAR', kind:'VARCHAR'});
CREATE TABLE lineage AS SELECT * FROM read_json('lineage.json', format='array', columns={parent_lot:'VARCHAR', child_lot:'VARCHAR'});
CREATE TABLE inventory AS SELECT * FROM read_json('inventory.json', format='array', columns={record_id:'VARCHAR', lot_id:'VARCHAR', location:'VARCHAR', on_hand:'VARCHAR', shipped:'VARCHAR', unit_cost_cents:'VARCHAR'});
CREATE TABLE notice AS SELECT * FROM read_json('notice.json', format='array', columns={incident_id:'VARCHAR', lot_id:'VARCHAR', severity:'VARCHAR', reason:'VARCHAR', scenario:'VARCHAR'});
CREATE TABLE prior AS SELECT * FROM read_json('ledger.json', format='array', columns={incident_id:'VARCHAR', lot_id:'VARCHAR', severity:'VARCHAR', reason:'VARCHAR', status:'VARCHAR', held_units:'BIGINT', shipped_units:'BIGINT', recovered_units:'BIGINT', affected_lots:'VARCHAR[]', execution_id:'VARCHAR'});

UPDATE inventory SET on_hand='-5' WHERE record_id='INV-001' AND (SELECT scenario FROM notice)='corrupt_data';
INSERT INTO lineage SELECT 'FIN-BOX-A', 'ING-PEANUT-A' WHERE (SELECT scenario FROM notice)='cyclic_lineage';
UPDATE notice SET lot_id='ING-UNKNOWN' WHERE (SELECT scenario FROM notice)='unknown_lot';

CREATE TABLE checks AS
SELECT 'empty_dataset' AS issue, (CASE WHEN (SELECT count(*) FROM lots)=0 OR (SELECT count(*) FROM inventory)=0 THEN 1 ELSE 0 END)::INTEGER AS problems
UNION ALL SELECT 'invalid_notice', count(*)::INTEGER FROM notice
 WHERE NOT coalesce(regexp_full_match(incident_id, '[A-Z0-9][A-Z0-9-]{2,39}'), false)
    OR NOT coalesce(regexp_full_match(lot_id, '[A-Z0-9][A-Z0-9-]{2,39}'), false)
    OR NOT coalesce(severity IN ('CLASS_I','CLASS_II','CLASS_III'), false)
    OR NOT coalesce(regexp_full_match(reason, '[A-Za-z0-9 .,:-]{1,160}'), false)
UNION ALL SELECT 'invalid_lot', count(*)::INTEGER FROM lots
 WHERE NOT coalesce(regexp_full_match(lot_id, '[A-Z0-9][A-Z0-9-]{2,39}'), false)
    OR NOT coalesce(regexp_full_match(name, '[A-Za-z0-9 .()-]{1,80}'), false)
    OR NOT coalesce(regexp_full_match(product, '[A-Za-z0-9 .()-]{1,80}'), false)
    OR NOT coalesce(kind IN ('ingredient','intermediate','finished'), false)
UNION ALL SELECT 'duplicate_lot', (count(*)-count(DISTINCT lot_id))::INTEGER FROM lots
UNION ALL SELECT 'unknown_recalled_lot', count(*)::INTEGER FROM notice n WHERE NOT EXISTS (SELECT 1 FROM lots l WHERE l.lot_id=n.lot_id)
UNION ALL SELECT 'orphan_lineage', count(*)::INTEGER FROM lineage e
 WHERE NOT EXISTS (SELECT 1 FROM lots l WHERE l.lot_id=e.parent_lot)
    OR NOT EXISTS (SELECT 1 FROM lots l WHERE l.lot_id=e.child_lot)
UNION ALL SELECT 'duplicate_lineage', (count(*)-count(DISTINCT struct_pack(p:=parent_lot,c:=child_lot)))::INTEGER FROM lineage
UNION ALL SELECT 'invalid_inventory', count(*)::INTEGER FROM inventory i
 WHERE NOT coalesce(regexp_full_match(record_id, '[A-Z0-9][A-Z0-9-]{2,39}'), false)
    OR NOT coalesce(regexp_full_match(location, '[A-Za-z0-9 .()-]{1,80}'), false)
    OR NOT coalesce(regexp_full_match(on_hand, '[0-9]{1,7}'), false)
    OR NOT coalesce(regexp_full_match(shipped, '[0-9]{1,7}'), false)
    OR NOT coalesce(regexp_full_match(unit_cost_cents, '[0-9]{1,7}'), false)
    OR NOT EXISTS (SELECT 1 FROM lots l WHERE l.lot_id=i.lot_id)
UNION ALL SELECT 'duplicate_inventory', (count(*)-count(DISTINCT record_id))::INTEGER FROM inventory;

CREATE TABLE reachable AS
WITH RECURSIVE walk(root, node, depth) AS (
 SELECT parent_lot, child_lot, 1 FROM lineage
 UNION
 SELECT w.root, e.child_lot, w.depth+1
 FROM walk w JOIN lineage e ON e.parent_lot=w.node
 WHERE w.depth < 100
)
SELECT DISTINCT root,node FROM walk;

INSERT INTO checks SELECT 'cyclic_lineage', count(*)::INTEGER FROM reachable WHERE root=node;
INSERT INTO checks SELECT 'lineage_too_deep', (CASE WHEN (SELECT count(*) FROM lineage)>0 AND EXISTS (
 WITH RECURSIVE w(node,depth) AS (
   SELECT child_lot,1 FROM lineage
   UNION
   SELECT e.child_lot,w.depth+1 FROM w JOIN lineage e ON e.parent_lot=w.node WHERE w.depth<100
 ) SELECT 1 FROM w WHERE depth>=100
) THEN 1 ELSE 0 END)::INTEGER;

CREATE TABLE decision AS
SELECT
 CASE
  WHEN (SELECT sum(problems) FROM checks)>0 THEN 'QUARANTINED'
  WHEN EXISTS (SELECT 1 FROM prior p, notice n WHERE p.incident_id=n.incident_id AND (p.lot_id<>n.lot_id OR p.severity<>n.severity OR p.reason<>n.reason)) THEN 'QUARANTINED'
  WHEN EXISTS (SELECT 1 FROM prior p, notice n WHERE p.incident_id=n.incident_id) THEN 'DUPLICATE'
  ELSE 'NEW'
 END AS decision;

INSERT INTO checks
SELECT 'conflicting_incident_id', count(*)::INTEGER FROM prior p, notice n
WHERE p.incident_id=n.incident_id AND (p.lot_id<>n.lot_id OR p.severity<>n.severity OR p.reason<>n.reason);

SELECT
 (SELECT decision FROM decision) AS decision,
 (SELECT coalesce(sum(problems),0) FROM checks)::INTEGER AS problems,
 (SELECT coalesce(string_agg(issue || ' (' || problems || ')', ', ' ORDER BY issue),'none') FROM checks WHERE problems>0) AS issues,
 (SELECT incident_id FROM notice) AS incident_id,
 (SELECT lot_id FROM notice) AS lot_id,
 (SELECT count(*) FROM checks)::INTEGER AS checks_run;
