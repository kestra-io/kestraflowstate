# kestraflowstate

This is a repository for collecting workflow submissions for the 2027 Kestra Flow State hackathon on Devpost.

Please submit your flows into the [`Flow Submissions`](Flow%20Submissions/) folder. A single `.yaml` is one entry. If your entry has more than one flow, put them in a folder of their own inside `Flow Submissions` and they're scored together.

The `a_*.yaml` files at the top level are example flows (data, AI and infra tracks), not entries.

> **AI scoring not tested yet.** The flows ran end to end on a local Kestra 2.0 EE against a sample repo of 8 entries (valid, invalid, weak, risky, external, multi-flow): sync with deletion, screening, test runs, the sandbox policy, and both shortlist outputs. Ranking was also checked with stubbed AI scores. The AI scoring step (Gemini on Vertex AI) has only run with `score` off, so its prompt and output haven't been checked.

## Flows in `sync/`

- [`sync_and_run_kestraflowstate`](sync/sync_and_run_kestraflowstate.yaml) mirrors `Flow Submissions/` into a namespace (`hackathon` by default), one child namespace per entry folder. Flows deleted from GitHub are deleted in Kestra too, and local edits get overwritten. Invalid flows are skipped with a warning. With `run` on, it then runs every flow there. No checks.
- [`screen_submissions`](sync/screen_submissions.yaml) narrows the entries down to a shortlist for the judges, and returns the ranking as two flow outputs: `shortlist` (JSON) and `shortlist_csv` (a CSV file for a spreadsheet).
- [`screen_entry`](sync/screen_entry.yaml) screens one entry. `screen_submissions` calls it once per entry, so each entry gets its own execution and you can see at a glance which ones passed.
- [`hackathon_sandbox_policy.yaml`](sync/hackathon_sandbox_policy.yaml) is a Kestra policy that blocks code-running plugins in `hackathon_screening`, where entries are test-run.

### How screening works

`screen_submissions` clones the repo and validates every flow with one `kestractl flows validate` call. It groups the files into entries, then runs `screen_entry` for each, 5 at a time. Inside `screen_entry`:

1. **Rules and risk flags** run in parallel. A task that finds a problem ends in WARNING, so failed checks stand out in the execution view.
   - Rules, counted across all the entry's flows:
     - at least 3 runnable tasks,
     - at least 1 flowable task (Parallel, If, Switch or a loop),
     - at least 1 trigger (event triggers are listed separately, since they're a bonus),
     - at least 1 non-core plugin.
   - Risk flags:
     - tasks that run code (`scripts.*`, Docker, Kubernetes, SSH, Ansible, Terraform, task runners, `taskRunner` or `containerImage`),
     - HTTP URLs built at runtime,
     - DuckDB SQL that installs extensions or attaches remote storage,
     - Subflows calling another namespace,
     - with `skip_external` on, any host outside `allowed_url_prefixes`.
2. **Test run,** if `run` is on and the entry is valid, passes the rules and has no flags. It's deployed to `hackathon_screening.<entry>` with triggers disabled, then each flow runs once with its input defaults and gets `run_timeout_seconds` to finish. The sandbox policy is a second line of defence here: if the risk check misses a code-running plugin, Kestra rejects the deploy and the entry's row says "deploy blocked".
3. **AI score,** if `score` is on and the entry passes the rules. Gemini on Vertex AI scores it 1 to 10 on each judging criterion and writes a short description, a strength and a concern.

Each `screen_entry` execution returns its result as a `row` output. `screen_submissions` ranks the rows by total score once, marks the top `shortlist_size` (20 by default) with `shortlist: true`, and returns them as both outputs. Entries that failed validation or the rules sit at the bottom with the reason.

The screening is a filter, not a verdict:
- A flow can be flagged for code that's harmless.
- A flow can fail its test run only because it needs a secret or API key that screening doesn't have.

The judges look at the shortlist and run those entries themselves.

### Setup (Kestra 2.0)

- Deploy the three flows to the same namespace (`kestra.devrel` in the files).
- Create the sandbox policy: `kestractl policies create -f sync/hackathon_sandbox_policy.yaml`.
- Add these secrets there:
  - `KESTRA_API_TOKEN`, an API token the flows use to call Kestra,
  - `GCP_SERVICE_ACCOUNT_JSON`, only if you run screening with `score` on: a service account JSON key for a Google Cloud project with the Vertex AI API enabled and the Vertex AI User role. The project comes from the key; change `vertex_location` in `screen_entry` if `global` doesn't suit.
- Install the plugins:
  - `git`, needed by both flows,
  - `script-shell` and `ai`, needed by the screening flow,
  - whatever plugins the entries use (the jaffle examples need `jdbc-duckdb`, `serdes` and `ai`). Entries that use a plugin the instance doesn't have fail validation.
- Set `kestra_url` in the sync flow so the Kestra worker can reach the webserver.
- For screening:
  - mount the Docker socket into Kestra,
  - set `kestra_url_from_docker` so a sibling container can reach the webserver (for example `host.docker.internal` plus the published port).
- Synced flows keep their triggers in the mirror namespace, so scheduled entries will run there on their own schedule.
- Single-file entries all sync into the same mirror namespace, so two entries with the same flow `id` overwrite each other there. Screening deploys each entry to its own namespace, so it isn't affected.
