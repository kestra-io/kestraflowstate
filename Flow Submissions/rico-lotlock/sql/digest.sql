
CREATE TABLE ledger AS SELECT * FROM read_json('ledger.json', format='array', columns={incident_id:'VARCHAR', lot_id:'VARCHAR', severity:'VARCHAR', reason:'VARCHAR', status:'VARCHAR', held_units:'BIGINT', shipped_units:'BIGINT', recovered_units:'BIGINT', affected_lots:'VARCHAR[]', execution_id:'VARCHAR'});
CREATE TABLE inventory AS SELECT * FROM read_json('inventory.json', format='array', columns={record_id:'VARCHAR', lot_id:'VARCHAR', location:'VARCHAR', on_hand:'INTEGER', shipped:'INTEGER', unit_cost_cents:'INTEGER'});
CREATE TABLE active_stock AS
SELECT i.*, string_agg(l.incident_id, ' ' ORDER BY l.incident_id) AS incidents
FROM inventory i JOIN ledger l ON l.status='OPEN' AND list_contains(l.affected_lots,i.lot_id)
GROUP BY ALL;
COPY (SELECT incident_id,lot_id,severity,status,held_units,shipped_units,recovered_units,
 held_units+shipped_units-recovered_units AS outstanding_units
 FROM ledger ORDER BY status DESC,severity,incident_id) TO 'recall_register.csv' (HEADER, DELIMITER ',');
COPY (SELECT * FROM active_stock ORDER BY location,lot_id) TO 'active_holds.csv' (HEADER, DELIMITER ',');
SELECT
 (SELECT count(*) FROM ledger WHERE status='OPEN')::INTEGER AS open_recalls,
 (SELECT count(*) FROM ledger WHERE status='CLOSED')::INTEGER AS closed_recalls,
 (SELECT count(*) FROM ledger WHERE status='OPEN' AND severity='CLASS_I')::INTEGER AS urgent_recalls,
 (SELECT coalesce(sum(on_hand),0) FROM active_stock)::INTEGER AS active_held_units,
 (SELECT coalesce(sum(held_units+shipped_units-recovered_units),0) FROM ledger WHERE status='OPEN')::INTEGER AS outstanding_units;
