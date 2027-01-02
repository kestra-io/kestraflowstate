# Jaffle Ops Sentinel (`kestra.hackathon.jaffle_ops`)

Multi-flow Kestra 2.0 retail margin, cohort retention, perishable supply exposure, and anomaly control plane built on the official Jaffle Shop dataset.

## Files Included

1. `01_jaffle_ops_sentinel_pipeline.yaml` — Concurrent 6-table ingestion (`Parallel`), referential integrity gate (`DuckDB` + `If`/`Fail`), 4 parallel DuckDB analytical tracks (`store_momentum_anomaly`, `menu_unit_economics`, `customer_cohort_retention`, `peak_hour_staffing`), deterministic fleet severity rollup, `IonToCsv` margin export, per-store & fleet `KV Store` snapshots (`ForEach` + `kv.Set`), optional `GoogleGemini` analyst (`If` gated on `GEMINI_API_KEY`), Markdown briefing (`storage.Write`), `Switch` alert routing, and `Schedule` + `Webhook` triggers.
2. `02_jaffle_ops_incident_responder.yaml` — Event-driven responder triggered via Kestra 2.0 `io.kestra.plugin.core.trigger.Flow` (`dependsOn: SUCCESS`), reading `jaffle_ops_latest_summary` from KV Store (with safe standalone fallback defaults), routing by severity via `Switch`, writing a Store Manager Action Playbook (`.md`), and recording response telemetry to KV Store.

## Running with Kestra & Docker

```bash
docker run --pull=always --rm -it -p 8080:8080 --user=root \
  -v kestra-data:/app/storage \
  kestra/kestra:latest server standalone
```

1. Open `http://localhost:8080` and import `01_jaffle_ops_sentinel_pipeline.yaml` and `02_jaffle_ops_incident_responder.yaml` into namespace `kestra.hackathon.jaffle_ops`.
2. Click **Execute** on `jaffle_ops_sentinel_pipeline` — works out of the box with **zero API keys or secrets**.
3. Open the **Outputs** tab to download `ops_briefing` (`.md`) and `sku_unit_economics_csv` (`.csv`).
4. *(Optional)* Add `GEMINI_API_KEY` in **Namespaces → `kestra.hackathon.jaffle_ops` → KV Store** to activate optional Gemini JSON recommendations, and set `disabled: false` on triggers for automated event chaining.
