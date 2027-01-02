
CREATE TABLE ledger AS SELECT * FROM read_json('ledger.json', format='array', columns={incident_id:'VARCHAR', lot_id:'VARCHAR', severity:'VARCHAR', reason:'VARCHAR', status:'VARCHAR', held_units:'BIGINT', shipped_units:'BIGINT', recovered_units:'BIGINT', affected_lots:'VARCHAR[]', execution_id:'VARCHAR'});
CREATE TABLE request AS SELECT * FROM read_json('request.json', format='array', columns={mode:'VARCHAR', incident_id:'VARCHAR', recovered_units:'INTEGER'});
CREATE TABLE result AS
SELECT r.*,
 CASE
  WHEN r.mode='preview' THEN 'PREVIEW'
  WHEN NOT EXISTS (SELECT 1 FROM ledger l WHERE l.incident_id=r.incident_id) THEN 'NOT_FOUND'
  WHEN r.recovered_units < 0 OR r.recovered_units > (SELECT held_units+shipped_units FROM ledger l WHERE l.incident_id=r.incident_id) THEN 'INVALID_COUNT'
  WHEN EXISTS (SELECT 1 FROM ledger l WHERE l.incident_id=r.incident_id AND (l.status='CLOSED' OR r.recovered_units<l.recovered_units)) THEN
       CASE WHEN EXISTS (SELECT 1 FROM ledger l WHERE l.incident_id=r.incident_id AND r.recovered_units=l.recovered_units) THEN 'UNCHANGED' ELSE 'REJECTED_COUNT' END
  WHEN r.recovered_units = (SELECT held_units+shipped_units FROM ledger l WHERE l.incident_id=r.incident_id) THEN 'CLOSED'
  ELSE 'UPDATED'
 END AS result
FROM request r;
SELECT (SELECT result FROM result) AS result,
 coalesce((SELECT to_json(list(p ORDER BY p.incident_id))::VARCHAR FROM (
   SELECT l.incident_id,l.lot_id,l.severity,l.reason,
     CASE WHEN l.incident_id=r.incident_id AND r.result='CLOSED' THEN 'CLOSED' ELSE l.status END AS status,
     l.held_units,l.shipped_units,
     CASE WHEN l.incident_id=r.incident_id AND r.result IN ('CLOSED','UPDATED') THEN r.recovered_units::BIGINT ELSE l.recovered_units END AS recovered_units,
     l.affected_lots,l.execution_id
   FROM ledger l, result r
 ) p),'[]') AS ledger_json;
