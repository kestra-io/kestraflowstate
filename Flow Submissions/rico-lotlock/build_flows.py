#!/usr/bin/env python3
"""Regenerate the self-contained Kestra flows from data/ and sql/."""
import json
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parent
NS = "ricoventures.lotlock"
C = "io.kestra.plugin.core."
D = "io.kestra.plugin.jdbc.duckdb."

def data(name):
    return json.loads((ROOT / "data" / f"{name}.json").read_text())

def sql(name):
    return (ROOT / "sql" / f"{name}.sql").read_text()

def t(id, type_, **kw):
    if not type_.startswith("io.kestra."):
        type_ = C + type_
    return {"id": id, "type": type_, **kw}

def write(id, content, ext=".json"):
    return t(id, "storage.Write", extension=ext, content=content)

def log(id, message, level="INFO"):
    return t(id, "log.Log", level=level, message=message)

def db(id, statement, files=None, source=None, keep=True, **kw):
    x = t(id, D + "Queries", sql=statement, fetchType="FETCH_ONE", outputDbFile=keep,
          retry={"type": "constant", "interval": "PT2S", "maxAttempts": 2}, **kw)
    if files:
        x["inputFiles"] = files
    if source:
        x["databaseUri"] = "{{ outputs." + source + ".databaseUri }}"
    return x

def flow(id, description, tasks, **kw):
    return {
        "id": id, "namespace": NS, "description": description,
        "labels": {"event": "hackathon", "project": "lotlock", "track": "data-pipelines", "dataset": "personal"},
        **kw, "tasks": tasks,
        "errors": [
            log(id.replace("lotlock_", "") + "_error",
                "LotLock flow {{ flow.id }} failed in execution {{ execution.id }}. Check the failed task before retrying.", "ERROR"),
            write(id.replace("lotlock_", "") + "_failure_record",
                  '{{ {"flow": flow.id, "execution": execution.id, "status": "FAILED"} | toJson }}'),
        ],
    }

def inp(id, type_, default, description, **kw):
    return {"id": id, "type": type_, "defaults": default, "description": description, **kw}

def out(id, type_, value, required=False):
    return {"id": id, "type": type_, "value": value, "required": required}

LEDGER = "{{ (kv('lotlock_ledger', errorOnMissing=false) ?? []) | toJson }}"
V = "outputs.validate.outputs[0].row"
T = "outputs.trace.outputs[0].row"

class Literal(str):
    pass

def literal(dumper, value):
    return dumper.represent_scalar("tag:yaml.org,2002:str", value, style="|" if "\n" in value else None)

def convert(x):
    if isinstance(x, str) and "\n" in x:
        return Literal(x)
    if isinstance(x, list):
        return [convert(v) for v in x]
    if isinstance(x, dict):
        return {k: convert(v) for k, v in x.items()}
    return x

yaml.add_representer(Literal, literal, Dumper=yaml.SafeDumper)

# Normalize manual inputs and webhook bodies into one JSON document.
notice = "[{{ {" + ", ".join(
 f"'{n}': inputs.{n}" for n in ["incident_id", "lot_id", "severity", "reason", "scenario"]
) + "} | toJson }}]"

report_sql = r"""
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
 || '</table><footer>LotLock by Rico Ventures. Execution ' || 'EXECUTION_PLACEHOLDER'
 || '. This report coordinates physical removal; staff must still remove the listed stock. The bundled dataset is synthetic.</footer></main></body></html>' AS html
FROM report_summary s;

COPY (SELECT html FROM report) TO 'incident_report.html' (FORMAT csv, HEADER false, QUOTE '', ESCAPE '', DELIMITER '\t', COMPRESSION 'uncompressed');

SELECT (
 SELECT coalesce(to_json(list(p ORDER BY p.incident_id))::VARCHAR,'[]')
 FROM (
   SELECT * FROM prior
   UNION ALL
   SELECT s.incident_id, s.lot_id, s.severity, s.reason, 'OPEN', s.held_units::BIGINT, s.shipped_units::BIGINT, 0::BIGINT,
          (SELECT list(lot_id ORDER BY lot_id) FROM affected), 'EXECUTION_PLACEHOLDER'
   FROM report_summary s
 ) p
) AS ledger_json;
""".strip() + "\n"
report_sql = report_sql.replace("EXECUTION_PLACEHOLDER", "{{ execution.id }}")
(ROOT / "sql" / "report.sql").write_text(report_sql)

manifest_rows_default = [
    {"incident_id": "REC-2027-001", "location": "Central warehouse", "record_id": "INV-001",
     "lot_id": "ING-PEANUT-A", "name": "Peanut spread batch A", "units_to_remove": 10,
     "units_already_shipped": 0, "on_hand_value_usd": 35.0, "action": "Remove immediately"}
]

manifest = flow(
 "lotlock_location_manifest",
 "Create a removal checklist for one location. Called by the recall flow, and runnable on its own with sample data.",
 [
   write("load_rows", "{{ inputs.rows | toJson }}"),
   db("make_manifest", """CREATE TABLE rows AS SELECT * FROM read_json('rows.json', format='array', columns={incident_id:'VARCHAR', location:'VARCHAR', record_id:'VARCHAR', lot_id:'VARCHAR', name:'VARCHAR', units_to_remove:'INTEGER', units_already_shipped:'INTEGER', on_hand_value_usd:'DOUBLE', action:'VARCHAR'});
COPY (SELECT *, '' AS removed_by, '' AS removal_time FROM rows ORDER BY record_id) TO 'location_manifest.csv' (HEADER, DELIMITER ',');
SELECT count(*)::INTEGER AS lines, coalesce(sum(units_to_remove),0)::INTEGER AS units,
 coalesce(sum(units_already_shipped),0)::INTEGER AS shipped FROM rows;
""", files={"rows.json": "{{ outputs.load_rows.uri }}"}, keep=False),
   log("manifest_ready", "Removal checklist created: {{ outputs.make_manifest.outputs[0].row.units }} units."),
 ],
 inputs=[inp("rows", "JSON", manifest_rows_default, "Removal rows for one location.")],
 outputs=[
   out("manifest", "FILE", "{{ outputs.make_manifest.outputFiles['location_manifest.csv'] }}", True),
   out("units", "INT", "{{ outputs.make_manifest.outputs[0].row.units }}", True),
 ],
)

location_data_sql = """
SELECT coalesce(to_json(list(x ORDER BY x.location))::VARCHAR,'[]') AS location_payloads
FROM (
 SELECT location, list(struct_pack(
   incident_id := incident_id, location := location, record_id := record_id, lot_id := lot_id,
   name := name, units_to_remove := units_to_remove, units_already_shipped := units_already_shipped,
   on_hand_value_usd := on_hand_value_usd, action := action
 ) ORDER BY record_id) AS rows
 FROM removals GROUP BY location
) x;
"""

main = flow(
 "lotlock_recall",
 """LotLock turns a supplier recall notice into location-specific removal lists.
It validates the notice and traceability data, follows ingredient lots through every finished product, and records persistent holds.
Duplicate notices do not create another hold. Invalid data is quarantined without changing the ledger.
The bundled data is a synthetic dataset by Rico Ventures.""",
 [
   t("ingest", "flow.Parallel", tasks=[
      write("load_lots", "{{ inputs.lots | toJson }}"),
      write("load_lineage", "{{ inputs.lineage | toJson }}"),
      write("load_inventory", "{{ inputs.inventory | toJson }}"),
      write("load_notice", notice),
      write("load_ledger", LEDGER),
   ]),
   db("validate", sql("load_and_validate"), files={
      "lots.json": "{{ outputs.load_lots.uri }}",
      "lineage.json": "{{ outputs.load_lineage.uri }}",
      "inventory.json": "{{ outputs.load_inventory.uri }}",
      "notice.json": "{{ outputs.load_notice.uri }}",
      "ledger.json": "{{ outputs.load_ledger.uri }}",
   }),
   t("route", "flow.Switch", value="{{ " + V + ".decision }}", **{
     "cases": {
       "NEW": [
         db("trace", sql("trace"), source="validate"),
         t("prepare", "flow.Parallel", tasks=[
            db("render_report", report_sql, source="trace", keep=False),
            db("group_locations", location_data_sql, source="trace", keep=False),
         ]),
         t("location_manifests", "flow.Loop",
           values="{{ outputs.group_locations.outputs[0].row.location_payloads }}",
           parseValues=True, concurrencyLimit=4,
           tasks=[
             t("create_manifest", "flow.Subflow", namespace="{{ flow.namespace }}",
               flowId="lotlock_location_manifest", wait=True, transmitFailed=True,
               inputs={"rows": "{{ item.value.rows | toJson }}"})
           ]),
         t("save_hold", "kv.Set", key="lotlock_ledger", kvType="JSON",
           kvDescription="LotLock recall ledger. Written after all removal lists and the incident report are ready.",
           value="{{ outputs.render_report.outputs[0].row.ledger_json }}"),
         t("publish_metrics", "metric.Publish", metrics=[
            {"type": "counter", "name": "lotlock.holds", "value": 1},
            {"type": "gauge", "name": "lotlock.held_units", "value": "{{ " + T + ".held_units }}"},
         ]),
         t("held_status", "debug.Return", format="HELD"),
         log("hold_issued", "HOLD: {{ " + T + ".held_units }} units across {{ " + T + ".location_count }} locations; {{ " + T + ".shipped_units }} shipped units need tracing."),
       ],
       "DUPLICATE": [
         write("duplicate_record", '{{ {"status":"DUPLICATE","incident_id":' + V + '.incident_id,"message":"This notice was already processed. Existing holds are unchanged."} | toJson }}'.replace(
             "{{ {", "{{ {")),
         log("duplicate_notice", "Duplicate notice {{ " + V + ".incident_id }}. Existing holds are unchanged."),
       ],
       "QUARANTINED": [
         t("save_quarantine", "flow.Sequential", tasks=[
           db("quarantine_evidence", """COPY (
 SELECT 'notice' AS dataset, to_json(n)::VARCHAR AS record FROM notice n
 UNION ALL SELECT 'check', to_json(c)::VARCHAR FROM checks c WHERE problems>0
 UNION ALL SELECT 'inventory', to_json(i)::VARCHAR FROM inventory i
 UNION ALL SELECT 'lineage', to_json(e)::VARCHAR FROM lineage e
 UNION ALL SELECT 'lots', to_json(l)::VARCHAR FROM lots l
 ) TO 'quarantine.csv' (HEADER, DELIMITER ',');
 SELECT count(*)::INTEGER AS failed_checks FROM checks WHERE problems>0;
""", source="validate", keep=False),
           log("quarantine_notice", "QUARANTINED: {{ " + V + ".issues }}. The recall ledger was not changed.", "WARN"),
           t("strict_gate", "execution.Fail", condition="{{ inputs.fail_on_quarantine }}",
             errorMessage="Recall data quarantined: {{ " + V + ".issues }}"),
         ]),
       ],
     },
     "defaults": [t("unknown_decision", "execution.Fail", errorMessage="Unknown recall decision.")],
   }),
   t("finish", "debug.Return", format="{{ " + V + ".decision }}"),
 ],
 inputs=[
   inp("incident_id", "STRING", "REC-2027-001", "Unique recall notice identifier: uppercase letters, digits and hyphens."),
   inp("lot_id", "STRING", "ING-PEANUT-A", "Identifier of the recalled source lot."),
   inp("severity", "STRING", "CLASS_I", "CLASS_I, CLASS_II or CLASS_III."),
   inp("reason", "STRING", "Undeclared allergen reported by supplier", "Short reason, up to 160 characters."),
   inp("scenario", "SELECT", "normal", "Use a fault scenario to demonstrate the data-quality gate.", values=["normal","corrupt_data","cyclic_lineage","unknown_lot"]),
   inp("fail_on_quarantine", "BOOL", False, "Fail the execution after saving quarantine evidence."),
   inp("lots", "JSON", data("lots"), "Lot catalog."),
   inp("lineage", "JSON", data("lineage"), "Ingredient-to-product relationships."),
   inp("inventory", "JSON", data("inventory"), "Inventory by lot and location."),
 ],
 concurrency={"limit": 1, "behavior": "QUEUE", "queueLimit": 100},
 outputs=[
   out("status", "STRING", "{{ (outputs.held_status.value ?? " + V + ".decision ?? 'FAILED') }}", True),
   out("issues", "STRING", "{{ " + V + ".issues ?? 'Execution failed before validation.' }}", True),
   out("held_units", "INT", "{{ " + T + ".held_units ?? 0 }}", True),
   out("shipped_units", "INT", "{{ " + T + ".shipped_units ?? 0 }}", True),
   out("report", "FILE", "{{ outputs.render_report.outputFiles['incident_report.html'] ?? null }}"),
   out("removals", "FILE", "{{ outputs.trace.outputFiles['removals.csv'] ?? null }}"),
   out("inventory_status", "FILE", "{{ outputs.trace.outputFiles['inventory_status.csv'] ?? null }}"),
   out("replacements", "FILE", "{{ outputs.trace.outputFiles['replacements.csv'] ?? null }}"),
   out("quarantine", "FILE", "{{ outputs.quarantine_evidence.outputFiles['quarantine.csv'] ?? null }}"),
 ],
 triggers=[
   {"id": "supplier_webhook", "type": C + "trigger.Webhook", "key": "lotlock-local-demo",
    "description": "Local demo webhook. Replace this key with a secret before exposing Kestra to other machines.",
    "inputs": {
       "incident_id": "{{ trigger.body.incident_id ?? '' }}",
       "lot_id": "{{ trigger.body.lot_id ?? '' }}",
       "severity": "{{ trigger.body.severity ?? '' }}",
       "reason": "{{ trigger.body.reason ?? '' }}",
       "scenario": "normal",
    }},
 ],
)

# Fix duplicate record construction: build escaped JSON through the Pebble encoder.
main["tasks"][2]["cases"]["DUPLICATE"][0]["content"] = (
 '[{"status": {{ (' + V + '.incident_id) | toJson }}}]'
)
main["tasks"][2]["cases"]["DUPLICATE"][0]["content"] = (
 '{{ {"status": "DUPLICATE", "incident_id": ' + V + '.incident_id, "message": "Already processed; existing holds are unchanged."} | toJson }}'
)

# All ledger mutations are serialized by routing them through one entry flow below.
recovery_sql = """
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
"""
(ROOT / "sql" / "reconcile.sql").write_text(recovery_sql)

reconcile = flow(
 "lotlock_reconcile",
 "Record the cumulative number of recalled units recovered or documented as destroyed. Close a recall only when every held and shipped unit is accounted for. The default preview changes nothing.",
 [
   t("load", "flow.Parallel", tasks=[
      write("ledger", LEDGER),
      write("request", "[{{ {'mode': inputs.mode, 'incident_id': inputs.incident_id, 'recovered_units': inputs.recovered_units} | toJson }}]"),
   ]),
   db("check_recovery", recovery_sql, files={"ledger.json":"{{ outputs.ledger.uri }}","request.json":"{{ outputs.request.uri }}"}, keep=False),
   t("apply", "flow.If",
     condition="{{ outputs.check_recovery.outputs[0].row.result == 'CLOSED' or outputs.check_recovery.outputs[0].row.result == 'UPDATED' }}",
     then_=[
       t("save_recovery", "kv.Set", key="lotlock_ledger", kvType="JSON",
         value="{{ outputs.check_recovery.outputs[0].row.ledger_json }}")
     ]),
   log("recovery_result", "Recovery result: {{ outputs.check_recovery.outputs[0].row.result }}"),
 ],
 inputs=[
   inp("mode","SELECT","preview","preview makes no changes; record saves the cumulative recovery count.",values=["preview","record"]),
   inp("incident_id","STRING","REC-2027-001","Recall to reconcile."),
   inp("recovered_units","INT",0,"Cumulative recovered or documented destroyed units.",min=0),
 ],
 concurrency={"limit":1,"behavior":"QUEUE","queueLimit":100},
 outputs=[out("result","STRING","{{ outputs.check_recovery.outputs[0].row.result }}",True)],
)
rec_if=reconcile["tasks"][2]
rec_if["then"]=rec_if.pop("then_")
rec_if["else"]=[log("no_recovery_change","Ledger unchanged.")]

digest_sql = """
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
"""
(ROOT / "sql" / "digest.sql").write_text(digest_sql)

digest = flow(
 "lotlock_digest",
 "Daily register of open and closed recalls and a deduplicated list of inventory still on hold. Holds from overlapping recalls count each inventory record once.",
 [
   t("load", "flow.Parallel", tasks=[
      write("ledger",LEDGER),
      write("inventory","{{ inputs.inventory | toJson }}"),
   ]),
   db("build_digest",digest_sql,files={"ledger.json":"{{ outputs.ledger.uri }}","inventory.json":"{{ outputs.inventory.uri }}"},keep=False),
   t("priority","flow.Switch",value="{{ outputs.build_digest.outputs[0].row.urgent_recalls > 0 ? 'URGENT' : (outputs.build_digest.outputs[0].row.open_recalls > 0 ? 'OPEN' : 'CLEAR') }}",
     cases={
       "URGENT":[log("urgent","URGENT: {{ outputs.build_digest.outputs[0].row.urgent_recalls }} Class I recall(s) remain open.","WARN")],
       "OPEN":[log("open","{{ outputs.build_digest.outputs[0].row.open_recalls }} recall(s) remain open.")],
     },
     defaults=[log("clear","No open recalls.")]),
   write("summary","""# LotLock daily recall register

- Open recalls: {{ outputs.build_digest.outputs[0].row.open_recalls }}
- Open Class I recalls: {{ outputs.build_digest.outputs[0].row.urgent_recalls }}
- Closed recalls: {{ outputs.build_digest.outputs[0].row.closed_recalls }}
- Unique units on hand currently held: {{ outputs.build_digest.outputs[0].row.active_held_units }}
- Outstanding units across open recalls: {{ outputs.build_digest.outputs[0].row.outstanding_units }}
""",".md"),
 ],
 inputs=[inp("inventory","JSON",data("inventory"),"Current inventory snapshot.")],
 outputs=[
   out("open_recalls","INT","{{ outputs.build_digest.outputs[0].row.open_recalls }}",True),
   out("closed_recalls","INT","{{ outputs.build_digest.outputs[0].row.closed_recalls }}",True),
   out("active_held_units","INT","{{ outputs.build_digest.outputs[0].row.active_held_units }}",True),
   out("outstanding_units","INT","{{ outputs.build_digest.outputs[0].row.outstanding_units }}",True),
   out("summary","FILE","{{ outputs.summary.uri }}",True),
   out("register","FILE","{{ outputs.build_digest.outputFiles['recall_register.csv'] }}",True),
   out("active_holds","FILE","{{ outputs.build_digest.outputFiles['active_holds.csv'] }}",True),
 ],
 triggers=[{"id":"daily","type":C+"trigger.Schedule","cron":"0 7 * * *","timezone":"UTC","disabled":True}],
)
# Remove the unnecessary single-file concatenation.
digest["tasks"]=[x for x in digest["tasks"] if x["id"]!="combine"]

audit = flow(
 "lotlock_audit",
 "React to completed recall executions and keep a per-execution audit record in the Kestra KV store. Default manual runs write a demonstration record.",
 [
   write("audit_json", """{{ '[' ~ ({"execution_id": (trigger.executionId ?? inputs.source_execution), "status": (trigger.outputs.status ?? (trigger.state ?? inputs.status)), "issues": (trigger.outputs.issues ?? inputs.issues)} | toJson) ~ ']' }}"""),
   db("classify", """SELECT execution_id,status,issues,
 CASE WHEN status='QUARANTINED' OR status='FAILED' THEN 'Review the source data and resend the recall notice.'
      WHEN status='HELD' THEN 'Send location removal lists to stock handlers.'
      ELSE 'No further action.' END AS next_action
 FROM read_json('audit.json',format='array',columns={execution_id:'VARCHAR',status:'VARCHAR',issues:'VARCHAR'});
""",files={"audit.json":"{{ outputs.audit_json.uri }}"},keep=False),
   t("save_audit","kv.Set",key="lotlock_audit_{{ outputs.classify.outputs[0].row.execution_id }}",kvType="JSON",
     value="{{ outputs.classify.outputs[0].row | toJson }}",ttl="P30D"),
   log("audit_saved","Audit {{ inputs.source_execution }}: {{ outputs.classify.outputs[0].row.next_action }}"),
 ],
 inputs=[
   inp("source_execution","STRING","manual-demo","Recall execution being audited."),
   inp("status","STRING","PREVIEW","Result of the recall execution."),
   inp("issues","STRING","none","Validation issues, if any."),
 ],
 outputs=[out("next_action","STRING","{{ outputs.classify.outputs[0].row.next_action }}",True)],
 triggers=[{
   "id":"recall_completed","type":C+"trigger.Flow",
   "dependsOn":[{"namespace":NS,"flowId":"lotlock_recall","states":["SUCCESS","FAILED"]}],
 }],
)

def save():
    for f in [manifest,main,reconcile,digest,audit]:
        (ROOT / f"{f['id']}.yaml").write_text(yaml.safe_dump(convert(f),sort_keys=False,allow_unicode=True,width=140))

if __name__=="__main__":
    save()
