# LotLock

**Food-recall response with Kestra** · by Rico Ventures

When a supplier recalls an ingredient, a food producer needs to know which finished products contain that batch, which locations still have them, and how much has already shipped. LotLock traces a recalled lot through every downstream product and creates a removal checklist for each location. Other batches of the same products remain available unless another recall affects them.

**Dataset:** the bundled dataset is **synthetic**, created specifically for this project. It contains no real businesses, people or personal information. It has 18 lots, 20 lineage relationships and 42 inventory records across four locations.

In the default example, a recalled peanut-spread lot affects 5 lots and **448 units on hand** across four locations. Another **165 units** have already shipped and need tracing. LotLock leaves **508 units of the same products from other batches** available, compared with withdrawing those products entirely.

![Synthetic recall incident report](screenshots/incident-report.png)

## How it works

| Flow | Purpose |
| --- | --- |
| `lotlock_recall` | Receives a recall through a webhook or a manual run. Loads data in parallel, validates it with DuckDB, traces lineage recursively, calls a subflow for each location, and saves the hold in Kestra's KV store. |
| `lotlock_location_manifest` | Creates a CSV removal checklist for one location. |
| `lotlock_audit` | Starts automatically after a recall execution succeeds or fails and stores an audit record for 30 days. |
| `lotlock_digest` | Produces a register of open and closed recalls. Overlapping recalls count each inventory record only once in the active-hold list. |
| `lotlock_reconcile` | Records the cumulative number of recovered or documented destroyed units. Closes the recall only when all held and shipped units are accounted for. |

Each recall run ends in one of three states:

- **HELD:** removal lists and an HTML incident report are ready, and the hold is saved.
- **DUPLICATE:** the same notice was already processed; nothing changes.
- **QUARANTINED:** invalid data, an unknown lot, a lineage cycle or a conflicting notice was saved as evidence; existing holds are unchanged.

Recall executions are queued one at a time, so simultaneous duplicate notices create only one hold. The ledger is updated only after the reports and location checklists succeed. DuckDB tasks retry once if they fail.

The flows are declarative and self-contained. They need no external data download, paid service or API key. Every input has a default.

## Run with Docker

Requires Docker Compose and Python 3.10 or later for the upload and test scripts.

```bash
cd "Flow Submissions/rico-lotlock"
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt

python3 - <<'PY'
import secrets
from pathlib import Path
p = Path(".env")
p.write_text(
    "KESTRA_USERNAME=admin@example.com\n"
    f"KESTRA_PASSWORD=Aa1{secrets.token_urlsafe(18)}\n"
    f"POSTGRES_PASSWORD={secrets.token_urlsafe(18)}\n"
)
p.chmod(0o600)
PY

docker compose up -d
set -a
. ./.env
set +a
export KESTRA_URL=http://127.0.0.1:8080
```

Open http://localhost:8080 and sign in with the username and password in `.env`. Once Kestra is ready, upload the flows:

```bash
python deploy.py
```

Alternatively, import each `lotlock_*.yaml` file through the Kestra interface. Kestra's standard Docker image includes the required DuckDB plugin (`io.kestra.plugin.jdbc.duckdb`).

If you use a native Kestra installation instead, install the DuckDB plugin and set `KESTRA_URL`, `KESTRA_USERNAME` and `KESTRA_PASSWORD` before running `deploy.py`:

```bash
kestra plugins install --locally io.kestra.plugin:plugin-jdbc-duckdb:4.1.8
```

## Try it

1. In Kestra, open **Flows**, choose the `ricoventures.lotlock` namespace, and execute `lotlock_recall` with the default inputs. Open the execution outputs and download `report`, `removals`, `replacements` and `inventory_status`. Each location subflow produces its own CSV checklist.
2. Run `lotlock_recall` again. The result is `DUPLICATE`.
3. Run it with `scenario` set to `corrupt_data`, `cyclic_lineage` or `unknown_lot`. The result is `QUARANTINED`.
4. Send a new recall through the local webhook:

```bash
curl -X POST http://localhost:8080/api/v1/main/executions/webhook/ricoventures.lotlock/lotlock_recall/lotlock-local-demo \
  -H 'Content-Type: application/json' \
  -d '{"incident_id":"REC-2027-002","lot_id":"ING-APPLE-B","severity":"CLASS_II","reason":"Supplier quality notice"}'
```

5. Run `lotlock_digest` to review open recalls.
6. Run `lotlock_reconcile` with `mode=record`, `incident_id=REC-2027-001` and `recovered_units=613` to close the first recall. A smaller count records partial recovery and leaves it open.

The daily digest trigger is disabled by default. Set `disabled: false` on its `daily` trigger to run it at 07:00 UTC.

### Reset the demo

Delete the `lotlock_ledger` entry from **Namespaces → ricoventures.lotlock → KV Store**. This deletes all recorded recalls in that namespace.

## Use your own data

Replace the `lots`, `lineage` and `inventory` inputs when starting `lotlock_recall`, using the structures in `data/`. To change the defaults permanently, edit the JSON files in `data/` or the SQL files in `sql/`, then run:

```bash
python build_flows.py
python deploy.py
```

Use one namespace per organization. The digest defaults to the bundled inventory; pass the current inventory snapshot when using your own data.

## Tests

```bash
python -m unittest discover -s tests -p 'test_structure.py'
python tests/test_kestra.py
```

The integration tests run against a real Kestra server in a separate temporary namespace and remove the flows and KV data they created there afterward.

Verified with Kestra **2.1.3** running natively: 12 integration tests and 2 structural tests. The Docker Compose configuration is provided for judges; Docker was not available in the development environment. See `sample-output/test-results.json`.

## Security and limitations

- The webhook key `lotlock-local-demo` is a public demonstration value. Docker binds Kestra to localhost only. Before exposing the server, replace the key with `{{ secret('WEBHOOK_KEY') }}` and configure that secret.
- LotLock records holds and creates checklists. It does not physically lock inventory or send messages to customers.
- Recall and reconciliation flows each serialize their own executions. Run reconciliation when no recall execution is active, because both flows update the same ledger.
- Recovery counts are cumulative and cannot decrease. Total outstanding units in the daily summary can count overlapping units across separate recalls; the active-hold inventory count does not.

## License

Apache License 2.0. See [LICENSE](LICENSE).
