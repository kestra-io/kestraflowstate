CREATE TABLE affected AS
SELECT l.*,
 CASE WHEN l.lot_id=n.lot_id THEN 0 ELSE (
   WITH RECURSIVE w(node,depth) AS (
     SELECT n.lot_id,0
     UNION
     SELECT e.child_lot,w.depth+1 FROM w JOIN lineage e ON e.parent_lot=w.node WHERE w.depth<100
   ) SELECT min(depth)::INTEGER FROM w WHERE node=l.lot_id
 ) END AS depth
FROM lots l, notice n
WHERE l.lot_id=n.lot_id OR EXISTS (SELECT 1 FROM reachable r WHERE r.root=n.lot_id AND r.node=l.lot_id);

CREATE TABLE stock AS
SELECT i.record_id, i.lot_id, l.name, l.product, l.kind, i.location,
 i.on_hand::INTEGER AS on_hand, i.shipped::INTEGER AS shipped, i.unit_cost_cents::INTEGER AS unit_cost_cents,
 (a.lot_id IS NOT NULL) AS affected
FROM inventory i JOIN lots l USING(lot_id)
LEFT JOIN affected a ON a.lot_id=i.lot_id;

CREATE TABLE other_holds AS
SELECT DISTINCT unnest(affected_lots) AS lot_id FROM prior WHERE status='OPEN';

CREATE TABLE removals AS
SELECT n.incident_id, s.location, s.record_id, s.lot_id, s.name, s.on_hand AS units_to_remove,
 s.shipped AS units_already_shipped, round(s.on_hand*s.unit_cost_cents/100.0,2) AS on_hand_value_usd,
 CASE n.severity WHEN 'CLASS_I' THEN 'Remove immediately' WHEN 'CLASS_II' THEN 'Remove within 24 hours' ELSE 'Remove within 72 hours' END AS action
FROM stock s, notice n WHERE s.affected;

CREATE TABLE locations AS
SELECT location,
 sum(on_hand) FILTER (WHERE affected)::INTEGER AS held_units,
 sum(shipped) FILTER (WHERE affected)::INTEGER AS shipped_units,
 coalesce(sum(on_hand) FILTER (WHERE NOT affected AND lot_id NOT IN (SELECT lot_id FROM other_holds)),0)::INTEGER AS safe_units
FROM stock GROUP BY location HAVING count(*) FILTER (WHERE affected)>0;

CREATE TABLE replacements AS
SELECT needs.location, needs.product, needs.needed,
 coalesce(list(DISTINCT s.lot_id ORDER BY s.lot_id) FILTER (WHERE s.lot_id IS NOT NULL), []) AS replacement_lots,
 coalesce(sum(s.on_hand),0)::INTEGER AS replacement_units
FROM (
 SELECT location, product, sum(on_hand)::INTEGER AS needed FROM stock
 WHERE affected AND kind='finished' GROUP BY location,product
) needs
LEFT JOIN stock s ON s.location=needs.location AND s.product=needs.product AND NOT s.affected
 AND s.lot_id NOT IN (SELECT lot_id FROM other_holds) AND s.on_hand>0
GROUP BY needs.location,needs.product,needs.needed;

CREATE TABLE broad AS
SELECT coalesce(sum(on_hand),0)::INTEGER AS units FROM stock
WHERE product IN (SELECT product FROM affected);

COPY (SELECT * FROM removals ORDER BY location,record_id) TO 'removals.csv' (HEADER, DELIMITER ',');
COPY (SELECT location, lot_id, name, on_hand, shipped,
 CASE WHEN lot_id IN (SELECT lot_id FROM other_holds) THEN 'HELD_BY_ANOTHER_RECALL'
      WHEN affected THEN 'HOLD' ELSE 'AVAILABLE' END AS status
 FROM stock ORDER BY location,lot_id) TO 'inventory_status.csv' (HEADER, DELIMITER ',');
COPY (SELECT location, product, needed, array_to_string(replacement_lots,' ') AS replacement_lots, replacement_units
 FROM replacements ORDER BY location,product) TO 'replacements.csv' (HEADER, DELIMITER ',');

SELECT
 (SELECT count(*) FROM affected)::INTEGER AS affected_lots,
 (SELECT coalesce(sum(on_hand),0) FROM stock WHERE affected)::INTEGER AS held_units,
 (SELECT coalesce(sum(shipped),0) FROM stock WHERE affected)::INTEGER AS shipped_units,
 (SELECT coalesce(sum(on_hand),0) FROM stock WHERE NOT affected AND lot_id NOT IN (SELECT lot_id FROM other_holds))::INTEGER AS safe_units,
 (SELECT units FROM broad) AS broad_recall_units,
 (SELECT round(coalesce(sum(on_hand*unit_cost_cents),0)/100.0,2)::VARCHAR FROM stock WHERE affected) AS held_value_usd,
 (SELECT count(*) FROM locations)::INTEGER AS location_count,
 (SELECT coalesce(to_json(list(location ORDER BY location))::VARCHAR,'[]') FROM locations) AS locations_json,
 (SELECT coalesce(to_json(list(lot_id ORDER BY lot_id))::VARCHAR,'[]') FROM affected) AS affected_json;
