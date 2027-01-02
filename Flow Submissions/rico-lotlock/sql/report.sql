CREATE TABLE report_summary AS
SELECT n.*,
 (SELECT count(*) FROM affected)::INTEGER AS affected_lots,
 (SELECT coalesce(sum(on_hand),0) FROM stock WHERE affected)::INTEGER AS held_units,
 (SELECT coalesce(sum(shipped),0) FROM stock WHERE affected)::INTEGER AS shipped_units,
 (SELECT coalesce(sum(on_hand),0) FROM stock WHERE NOT affected AND lot_id NOT IN (SELECT lot_id FROM other_holds))::INTEGER AS safe_units,
 (SELECT units FROM broad) AS broad_units,
 (SELECT round(coalesce(sum(on_hand*unit_cost_cents),0)/100.0,2) FROM stock WHERE affected)::VARCHAR AS held_value
FROM notice n;

CREATE TABLE report AS
SELECT
 '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
 || '<title>LotLock incident ' || s.incident_id || '</title><style>'
 || 'body{font-family:Arial,sans-serif;color:#17212b;background:#f5f6f4;margin:0}main{max-width:1080px;margin:auto;padding:32px 24px}'
 || 'header{border-bottom:3px solid #9e2a2b;padding-bottom:18px}.brand{font-weight:700;letter-spacing:.08em;color:#9e2a2b}'
 || 'h1{font-size:34px;margin:10px 0}h2{font-size:21px;margin:32px 0 12px}p{line-height:1.5}'
 || '.cards{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:24px 0}.card{background:white;border:1px solid #d9dedb;padding:16px;border-radius:6px}'
 || '.card b{display:block;font-size:30px;margin-bottom:6px}.card span{color:#46515b;font-size:14px}'
 || 'table{width:100%;border-collapse:collapse;background:white;font-size:14px}th,td{text-align:left;padding:10px 12px;border-bottom:1px solid #e0e4e1}th{background:#e9eeeb}'
 || 'footer{margin-top:28px;color:#52606b;font-size:13px}@media(max-width:700px){.cards{grid-template-columns:repeat(2,1fr)}table{display:block;overflow:auto}}'
 || '</style></head><body><main><header><div class="brand">LOTLOCK / RECALL RESPONSE</div>'
 || '<h1>Hold issued for ' || s.lot_id || '</h1><p>' || s.incident_id || ' | ' || replace(s.severity,'_',' ') || ' | ' || s.reason || '</p></header>'
 || '<section class="cards">'
 || '<div class="card"><b>' || s.held_units || '</b><span>Units on hand to remove</span></div>'
 || '<div class="card"><b>' || s.shipped_units || '</b><span>Units already shipped</span></div>'
 || '<div class="card"><b>' || s.affected_lots || '</b><span>Affected lots, including source</span></div>'
 || '<div class="card"><b>' || (s.broad_units-s.held_units) || '</b><span>Same-product units spared by lot tracing</span></div>'
 || '</section><p>On-hand value affected: $' || s.held_value || '. Units currently available across the network: ' || s.safe_units
 || '. A product-wide withdrawal would have held ' || s.broad_units || ' units before excluding any other active recalls.</p>'
 || '<h2>Actions by location</h2><table><tr><th>Location</th><th>Remove now</th><th>Trace shipments</th><th>Available units</th></tr>'
 || coalesce((SELECT string_agg('<tr><td>' || location || '</td><td>' || held_units || '</td><td>' || shipped_units || '</td><td>' || safe_units || '</td></tr>','' ORDER BY held_units DESC,location) FROM locations),'')
 || '</table><h2>Affected product chain</h2><table><tr><th>Lot</th><th>Item</th><th>Type</th><th>Steps from recalled lot</th></tr>'
 || (SELECT string_agg('<tr><td>' || lot_id || '</td><td>' || name || '</td><td>' || kind || '</td><td>' || depth || '</td></tr>','' ORDER BY depth,lot_id) FROM affected)
 || '</table><h2>Available replacements at the same location</h2><table><tr><th>Location</th><th>Product</th><th>Units removed</th><th>Available replacement lots</th><th>Replacement units</th></tr>'
 || coalesce((SELECT string_agg('<tr><td>' || location || '</td><td>' || product || '</td><td>' || needed || '</td><td>'
 || CASE WHEN len(replacement_lots)=0 THEN 'None' ELSE array_to_string(replacement_lots,', ') END || '</td><td>' || replacement_units || '</td></tr>','' ORDER BY location,product) FROM replacements),'')
 || '</table><footer>LotLock by Rico Ventures. Execution ' || '{{ execution.id }}'
 || '. This report coordinates physical removal; staff must still remove the listed stock. The bundled dataset is synthetic.</footer></main></body></html>' AS html
FROM report_summary s;

COPY (SELECT html FROM report) TO 'incident_report.html' (FORMAT csv, HEADER false, QUOTE '', ESCAPE '', DELIMITER '\t', COMPRESSION 'uncompressed');

SELECT (
 SELECT coalesce(to_json(list(p ORDER BY p.incident_id))::VARCHAR,'[]')
 FROM (
   SELECT * FROM prior
   UNION ALL
   SELECT s.incident_id, s.lot_id, s.severity, s.reason, 'OPEN', s.held_units::BIGINT, s.shipped_units::BIGINT, 0::BIGINT,
          (SELECT list(lot_id ORDER BY lot_id) FROM affected), '{{ execution.id }}'
   FROM report_summary s
 ) p
) AS ledger_json;
