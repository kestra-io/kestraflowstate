# kestraflowstate

This is a repository for collecting workflow submissions for the 2027 Kestra Flow State hackathon on Devpost.

Please submit your flows into the [`Flow Submissions`](Flow%20Submissions/) folder. A single `.yaml` is one entry. If your entry has more than one flow, put them in a folder of their own inside `Flow Submissions` and they're scored together.

The `a_*.yaml` files at the top level are example flows (data, AI and infra tracks), not entries.

> **Not tested yet.** `screen_submissions` and the sync flow's deletion and child-namespace changes haven't run end to end on a Kestra instance. The screening script was only checked on its own against sample entries, and the Gemini scoring step hasn't run at all. Test both before relying on the shortlist.

## Flows in `sync/`

- [`sync_and_run_kestraflowstate`](sync/sync_and_run_kestraflowstate.yaml) mirrors `Flow Submissions/` into a namespace (`hackathon` by default), one child namespace per entry folder. Flows deleted from GitHub are deleted in Kestra too, and local edits get overwritten. With `run` on, it then runs every flow there. No checks.
- [`screen_submissions`](sync/screen_submissions.yaml) narrows the entries down to a shortlist for the judges, and writes a ranked CSV with one row per entry.

### How screening works

For each entry, in an Alpine container:

1. **Valid:** `kestractl flows validate` against this Kestra instance.
2. **Rules,** counted across all the entry's flows:
   - at least 3 runnable tasks,
   - at least 1 flowable task (Parallel, If, Switch or a loop),
   - at least 1 trigger (event triggers are listed separately, since they're a bonus),
   - at least 1 non-core plugin.
3. **Risk flags:**
   - tasks that run code (`scripts.*`, Docker, Kubernetes, SSH, Ansible, Terraform, task runners, `taskRunner` or `containerImage`),
   - HTTP URLs built at runtime,
   - DuckDB SQL that installs extensions or attaches remote storage,
   - Subflows calling another namespace,
   - with `skip_external` on, any host outside `allowed_url_prefixes`.
4. **Test run:** only for entries that pass the rules and have no flags. They're deployed to `hackathon_screening.<entry>` with triggers disabled, then each flow runs once with its input defaults. A flow gets `run_timeout_seconds` to finish.

Entries that pass the rules are then scored by Gemini, 1 to 10 on each judging criterion. Gemini also writes a short description, a strength and a concern for each. The CSV ranks entries by total score and marks the top `shortlist_size` (20 by default). Entries that failed the rules sit at the bottom with the reason.

The screening is a filter, not a verdict:
- A flow can be flagged for code that's harmless.
- A flow can fail its test run only because it needs a secret or API key that screening doesn't have.

The judges look at the shortlist and run those entries themselves.

### Setup (Kestra 2.0)

- Deploy both flows to the same namespace (`kestra.devrel` in the files).
- Add these secrets there:
  - `KESTRA_API_TOKEN`, an API token the flows use to call Kestra,
  - `GEMINI_API_KEY` for the screening flow.
- Install the plugins:
  - `git`, needed by both flows,
  - `script-shell` and `ai`, needed by the screening flow,
  - whatever plugins the entries use (the jaffle examples need `jdbc-duckdb`, `serdes` and `ai`). Entries that use a plugin the instance doesn't have fail validation.
- Set `kestra_url` in the sync flow so the Kestra worker can reach the webserver.
- For the screening flow:
  - mount the Docker socket into Kestra,
  - set `kestra_url_from_docker` so a sibling container can reach the webserver (for example `host.docker.internal` plus the published port).
- Synced flows keep their triggers in the mirror namespace, so scheduled entries will run there on their own schedule.
- Single-file entries all sync into the same mirror namespace, so two entries with the same flow `id` overwrite each other there. Screening deploys each entry to its own namespace, so it isn't affected.
