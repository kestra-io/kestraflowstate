#!/usr/bin/env python3
"""Upload the LotLock flows to a running Kestra server."""
import sys
from pathlib import Path
import yaml

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root / "tests"))
from kestra_client import deploy

flows = [yaml.safe_load(p.read_text()) for p in sorted(root.glob("lotlock_*.yaml"))]
deploy(flows)
print(f"Deployed {len(flows)} flows to {flows[0]['namespace']}.")
