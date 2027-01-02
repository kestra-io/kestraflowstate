import re
import unittest
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[1]

def walk(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from walk(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk(child)

class StructureTests(unittest.TestCase):
    def setUp(self):
        self.flows = [yaml.safe_load(p.read_text()) for p in sorted(ROOT.glob("lotlock_*.yaml"))]

    def test_hackathon_requirements(self):
        main = next(f for f in self.flows if f["id"] == "lotlock_recall")
        tasks = [d for d in walk(main["tasks"]) if "id" in d and "type" in d]
        self.assertGreaterEqual(sum(".core.flow." not in t["type"] for t in tasks), 3)
        self.assertTrue(any(re.search(r"\.core\.flow\.(Parallel|If|Switch|Loop)$", t["type"]) for t in tasks))
        self.assertTrue(main.get("triggers"))
        self.assertTrue(any(not t["type"].startswith("io.kestra.plugin.core.") for t in tasks))

    def test_declarative_and_self_contained(self):
        for f in self.flows:
            self.assertEqual(f["namespace"], "ricoventures.lotlock")
            for i in f.get("inputs", []):
                self.assertIn("defaults", i, (f["id"], i["id"]))
            ids = []
            for d in walk(f):
                typ = d.get("type", "")
                if isinstance(typ, str):
                    self.assertFalse(typ.startswith("io.kestra.plugin.scripts."))
                    if typ.endswith("core.flow.Subflow"):
                        self.assertEqual(d["namespace"], "{{ flow.namespace }}")
                        self.assertIn(d["flowId"], [x["id"] for x in self.flows])
                self.assertNotIn("taskRunner", d)
                if "sql" in d:
                    self.assertIsNone(re.search(r"install|attach|httpfs|s3://|gcs://|az://", d["sql"], re.I))
            for section in ("tasks", "errors"):
                ids += [d["id"] for d in walk(f.get(section, [])) if isinstance(d.get("type"), str)
                        and d["type"].startswith("io.kestra.plugin.") and "id" in d]
            self.assertEqual(len(ids), len(set(ids)), f["id"])

if __name__ == "__main__":
    unittest.main()
