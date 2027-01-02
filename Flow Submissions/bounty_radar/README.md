# Bounty Radar

**What changed in the bug bounty directory, and what is worth reading first.**

Security researchers earn most when they read new code on day one: a new bug bounty program, or new
smart contracts added to an existing program's scope. Immunefi, the largest directory, publishes this
only as one big JSON list that changes silently. Bounty Radar compares two snapshots of that list,
finds every change, scores it and returns a short reading list with the reason for each score.

Dataset: our own archive of four Immunefi snapshots (Dec 2026 to Jan 2027), published as CSV at
https://github.com/0xradarapp/bounty-radar/tree/main/data (public data, no personal information).

## Run it

1. Start Kestra (the Docker Compose quickstart is enough; no secrets, no plugins to add).
2. Open `radar.bounty / snapshot_replay` and click **Execute** with the defaults.
3. Read the ranked list in the logs, download the full table from the **Outputs** tab
   (`ranked_events`), and open `event_alert`: it started by itself when the replay succeeded.

Try `2026-12-24` → `2027-01-02`: one event, the 4 files added to Enzyme Onyx on 28 Dec, after its
last listed audit.

## The three flows

```
snapshot_replay ──(Flow trigger: SUCCESS)──▶ event_alert
  Parallel: 6 HTTP downloads                   DuckDB: keep events >= min_score
  DuckDB: diff + score + rank (one session)    If any → Loop (4 at a time): log each event
  If best score >= 50: reading list / quiet      └ If notify: Telegram (optional secrets)
  KV: remember the newest snapshot
live_watch ──(same Flow trigger)──────────────▶ event_alert
  HTTP: the live Immunefi feed
  DuckDB: same diff and score, against the previous fetch kept in KV
  Schedule every 2 h (disabled in this submission)
```

No code tasks, no containers: every step is a Kestra task or a DuckDB query in process.

## How an event is scored

| Term | Points |
|---|---:|
| New program | +40 |
| New in-scope assets on an existing program (counted by Immunefi asset id) | +30 |
| One of them is code on GitHub | +20 |
| Added after the program's last listed audit | +20 |
| Max bounty (new program or new assets only), per $10k, capped at $500k | +1 each, up to +50 |
| KYC required | −20 |
| Program paused | −50 |
| Program removed from the directory | −10 |
| Max bounty raised / lowered | +10 / −10 |

`min_bounty_usd` (default 10,000) hides changes on small programs; new programs are always kept.

## Inputs

`snapshot_replay`: `from_snapshot`, `to_snapshot` (either order; the older one is the baseline),
`min_bounty_usd`, `top_n`. `event_alert`: `events_file`, `min_score` (50), `notify` (false).
`live_watch`: `min_bounty_usd`, `top_n`; its first run only stores a baseline.

## Limits

Immunefi only. Scores are a reading order, not a vulnerability signal. The live flow needs the
schedule enabled and keeps its baseline in KV.
