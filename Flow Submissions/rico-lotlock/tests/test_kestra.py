#!/usr/bin/env python3
"""End-to-end tests against a real Kestra server, in an isolated namespace."""
import copy, csv, io, json, os, sys, time, uuid
from datetime import datetime, timezone
from pathlib import Path

import yaml
import kestra_client as k

ROOT = Path(__file__).resolve().parents[1]
NS = "ricoventures.lotlocktest" + uuid.uuid4().hex[:8]

def load(name):
    return json.loads((ROOT / "data" / f"{name}.json").read_text())

def flows(ns=NS):
    result = []
    for path in sorted(ROOT.glob("lotlock_*.yaml")):
        f = yaml.safe_load(path.read_text())
        f["namespace"] = ns
        for tr in f.get("triggers", []):
            for dep in tr.get("dependsOn", []):
                dep["namespace"] = ns
        result.append(f)
    return result

class Suite:
    def __init__(self):
        self.results = []
        self.first = None

    def run(self, flow, inputs=None, expected="SUCCESS"):
        e = k.run(NS, flow, inputs)
        if e["state"]["current"] != expected:
            errors = [l["message"] for l in k.logs(e["id"]) if l["level"] == "ERROR"]
            raise AssertionError(f"{flow}: {e['state']['current']}, expected {expected}; {errors}")
        return e

    def ledger(self):
        return k.kv(NS, "lotlock_ledger") or []

    def csv(self, e, name):
        return list(csv.DictReader(io.StringIO(k.download(e["id"], e["outputs"][name]).decode())))

    def check(self, name, fn):
        started = time.time()
        try:
            detail = fn()
            self.results.append({"test": name, "passed": True, "seconds": round(time.time()-started, 2), "detail": detail})
            print("PASS", name, detail if detail is not None else "", flush=True)
        except Exception as e:
            self.results.append({"test": name, "passed": False, "seconds": round(time.time()-started, 2), "detail": str(e)})
            print("FAIL", name, e, flush=True)

    def empty_digest(self):
        e = self.run("lotlock_digest")
        assert e["outputs"]["open_recalls"] == 0, e["outputs"]
        return "Empty ledger produces a clear daily register."

    def bad_data(self):
        details = {}
        for scenario, issue in [
            ("corrupt_data", "invalid_inventory"),
            ("cyclic_lineage", "cyclic_lineage"),
            ("unknown_lot", "unknown_recalled_lot"),
        ]:
            e = self.run("lotlock_recall", {"scenario": scenario})
            assert e["outputs"]["status"] == "QUARANTINED", e["outputs"]
            assert issue in e["outputs"]["issues"], e["outputs"]
            evidence = self.csv(e, "quarantine")
            assert any(r["dataset"] == "check" for r in evidence)
            details[scenario] = e["outputs"]["issues"]
        assert self.ledger() == []
        return details

    def malicious_input(self):
        for inputs in [
            {"incident_id": "REC'); DROP TABLE lots;--"},
            {"reason": "<script>alert(1)</script>"},
        ]:
            e = self.run("lotlock_recall", inputs)
            assert e["outputs"]["status"] == "QUARANTINED", e["outputs"]
        assert self.ledger() == []
        return "SQL-like and HTML input quarantined."

    def initial(self):
        e = self.run("lotlock_recall")
        self.first = e
        o = e["outputs"]
        assert o["status"] == "HELD", o
        lineage, inventory = load("lineage"), load("inventory")
        affected = {"ING-PEANUT-A"}
        changed = True
        while changed:
            before = len(affected)
            affected.update(x["child_lot"] for x in lineage if x["parent_lot"] in affected)
            changed = len(affected) != before
        rows = self.csv(e, "removals")
        assert {r["lot_id"] for r in rows} == affected
        expected = sum(r["on_hand"] for r in inventory if r["lot_id"] in affected)
        shipped = sum(r["shipped"] for r in inventory if r["lot_id"] in affected)
        assert o["held_units"] == expected and o["shipped_units"] == shipped
        assert sum(int(r["units_to_remove"]) for r in rows) == expected
        html = k.download(e["id"], o["report"]).decode()
        assert html.startswith("<!doctype html>") and html.rstrip().endswith("</html>")
        assert str(expected) in html

        children = self.executions("lotlock_location_manifest")
        manifest_total = 0
        locations = set()
        for child in children:
            child = k.wait(child["id"])
            assert child["state"]["current"] == "SUCCESS"
            m = list(csv.DictReader(io.StringIO(k.download(child["id"], child["outputs"]["manifest"]).decode())))
            locations.update(r["location"] for r in m)
            manifest_total += sum(int(r["units_to_remove"]) for r in m)
        assert len(children) == 4 and len(locations) == 4, (len(children), locations)
        assert manifest_total == expected

        outdir = os.environ.get("LOTLOCK_SAVE_SAMPLES")
        if outdir:
            p = Path(outdir)
            p.mkdir(parents=True, exist_ok=True)
            for name, filename in [
                ("report","incident_report.html"), ("removals","removals.csv"),
                ("inventory_status","inventory_status.csv"), ("replacements","replacements.csv")
            ]:
                (p/filename).write_bytes(k.download(e["id"],o[name]))
        return {"execution": e["id"], "affected_lots": len(affected), "held_units": expected,
                "shipped_units": shipped, "locations": len(locations)}

    def executions(self, flow):
        query = urllib_query(flow)
        return k.req("GET", "/executions/search?" + query)["results"]

    def duplicate(self):
        before = copy.deepcopy(self.ledger())
        e = self.run("lotlock_recall")
        assert e["outputs"]["status"] == "DUPLICATE", e["outputs"]
        assert self.ledger() == before
        e = self.run("lotlock_recall", {"lot_id": "ING-OAT-B"})
        assert e["outputs"]["status"] == "QUARANTINED", e["outputs"]
        assert "conflicting_incident_id" in e["outputs"]["issues"]
        e = self.run("lotlock_recall", {"scenario": "corrupt_data"})
        assert e["outputs"]["status"] == "QUARANTINED"
        assert self.ledger() == before
        return "Duplicate ignored; conflicting and invalid notices left ledger unchanged."

    def webhook(self):
        body = {"incident_id": "REC-2027-002", "lot_id": "MID-FILL-A",
                "severity": "CLASS_II", "reason": "Possible contamination"}
        e = k.req("POST", f"/executions/webhook/{NS}/lotlock_recall/lotlock-local-demo", body)
        e = k.wait(e["id"])
        assert e["state"]["current"] == "SUCCESS", e
        assert e["outputs"]["status"] == "HELD", e["outputs"]
        replacements = self.csv(e, "replacements")
        assert all("ING-PEANUT-A" not in r["replacement_lots"] for r in replacements)
        assert all("-A" not in r["replacement_lots"] for r in replacements), replacements

        missing = k.req("POST", f"/executions/webhook/{NS}/lotlock_recall/lotlock-local-demo",
                        {"lot_id": "ING-OAT-B"})
        missing = k.wait(missing["id"])
        assert missing["outputs"].get("status") == "QUARANTINED", missing["outputs"]
        return {"webhook_execution": e["id"], "held_units": e["outputs"]["held_units"],
                "incomplete_webhook": "QUARANTINED"}

    def overlap_digest(self):
        e = self.run("lotlock_digest")
        assert e["outputs"]["open_recalls"] == 2, e["outputs"]
        assert e["outputs"]["active_held_units"] == self.first["outputs"]["held_units"], e["outputs"]
        outdir = os.environ.get("LOTLOCK_SAVE_SAMPLES")
        if outdir:
            p = Path(outdir)
            (p/"daily_summary.md").write_bytes(k.download(e["id"],e["outputs"]["summary"]))
            (p/"recall_register.csv").write_bytes(k.download(e["id"],e["outputs"]["register"]))
        return {x: e["outputs"][x] for x in ["open_recalls","active_held_units","outstanding_units"]}

    def reconcile(self):
        before = copy.deepcopy(self.ledger())
        assert self.run("lotlock_reconcile")["outputs"]["result"] == "PREVIEW"
        assert self.ledger() == before
        first = next(x for x in before if x["incident_id"] == "REC-2027-001")
        total = first["held_units"] + first["shipped_units"]

        def record(n):
            return self.run("lotlock_reconcile", {"mode":"record","incident_id":"REC-2027-001","recovered_units":n})["outputs"]["result"]

        assert record(100) == "UPDATED"
        assert record(50) == "REJECTED_COUNT"
        assert record(total+1) == "INVALID_COUNT"
        assert record(total) == "CLOSED"
        assert record(total) == "UNCHANGED"
        e = self.run("lotlock_recall")
        assert e["outputs"]["status"] == "DUPLICATE"
        d = self.run("lotlock_digest")
        assert d["outputs"]["closed_recalls"] == 1 and d["outputs"]["open_recalls"] == 1
        return "Preview, partial recovery, rejected counts and full closure verified."

    def concurrent_duplicates(self):
        inputs = {"incident_id":"REC-2027-003","lot_id":"ING-APPLE-B","severity":"CLASS_III","reason":"Supplier quality notice"}
        started = [k.start(NS,"lotlock_recall",inputs) for _ in range(2)]
        results = [k.wait(e["id"]) for e in started]
        statuses = sorted(e["outputs"].get("status","") for e in results)
        assert statuses == ["DUPLICATE","HELD"], statuses
        assert sum(x["incident_id"] == "REC-2027-003" for x in self.ledger()) == 1
        return statuses

    def strict(self):
        before = copy.deepcopy(self.ledger())
        e = self.run("lotlock_recall", {"scenario":"unknown_lot","fail_on_quarantine":True}, expected="FAILED")
        assert self.ledger() == before
        return "Strict mode fails after quarantine and preserves the ledger."

    def standalone(self):
        for flow in ["lotlock_location_manifest","lotlock_audit","lotlock_reconcile"]:
            self.run(flow)
        return "Supporting flows run with their default inputs."

    def audit(self):
        target = self.first["id"]
        deadline = time.time()+30
        while time.time()<deadline:
            value=k.kv(NS,"lotlock_audit_"+target)
            if value:
                break
            time.sleep(.5)
        assert value and value["status"]=="HELD", value
        time.sleep(2)
        recalls=self.executions("lotlock_recall")
        missing=[]
        for e in recalls:
            # Wait briefly for the last event-driven audit.
            for _ in range(10):
                if k.kv(NS,"lotlock_audit_"+e["id"]):
                    break
                time.sleep(.3)
            else:
                missing.append(e["id"])
        assert not missing, missing
        assert all(e["state"]["current"]=="SUCCESS" for e in self.executions("lotlock_audit"))
        return {"audited_recall_executions":len(recalls)}

def urllib_query(flow):
    import urllib.parse
    return urllib.parse.urlencode({
        "size":100,
        "filters[namespace][EQUALS]":NS,
        "filters[flowId][EQUALS]":flow,
    })

def cleanup():
    for f in flows():
        try:
            k.req("DELETE",f"/flows/{NS}/{f['id']}")
        except RuntimeError as e:
            print("cleanup:",e,file=sys.stderr)
    data=k.req("GET","/kv?"+__import__("urllib.parse",fromlist=["urlencode"]).urlencode({"size":100,"filters[namespace][EQUALS]":NS}))
    for item in data.get("results",[]):
        if item["namespace"]==NS:
            k.req("DELETE",f"/namespaces/{NS}/kv/{item['key']}")

def main():
    k.deploy(flows())
    s=Suite()
    try:
        for name in ["empty_digest","bad_data","malicious_input","initial","duplicate","webhook",
                     "overlap_digest","reconcile","concurrent_duplicates","strict","standalone","audit"]:
            s.check(name,getattr(s,name))
    finally:
        if os.environ.get("LOTLOCK_KEEP_TEST_DATA")!="1":
            cleanup()
    report={
        "tested_at_utc":datetime.now(timezone.utc).isoformat(),
        "kestra_version":"2.1.3",
        "passed":sum(r["passed"] for r in s.results),
        "total":len(s.results),
        "results":s.results,
    }
    if os.environ.get("LOTLOCK_TEST_REPORT"):
        Path(os.environ["LOTLOCK_TEST_REPORT"]).write_text(json.dumps(report, indent=2) + chr(10))
    print(f"{report['passed']}/{report['total']} tests passed")
    return 0 if report["passed"]==report["total"] else 1

if __name__=="__main__":
    sys.exit(main())
