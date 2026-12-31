# Server deployment

This private repository runs on the Linux server in
`/home/lxy45/Workspace/arxiv-daily-feishu`. GitHub still coordinates jobs and
injects existing repository Secrets. Job execution uses the repository-specific
`arxiv-local-server` runner, labelled `arxiv-server`, rather than GitHub-hosted
compute. The Stock Observer runner is separate.

## Schedule and state

- `arxiv-dispatch.timer` dispatches the main-branch workflow at **10:00 Asia/Hong_Kong daily**.
- `Persistent=true` catches up a missed timer after the server restarts.
- The existing GitHub `02:00 UTC` schedule remains a fallback. It uses the same local runner.
- The dispatcher skips queued/running jobs. Workflow concurrency serializes jobs;
  successful historical paper IDs in `automation-state` prevent repeat publication.
- A dispatch/network failure is retried after 5 minutes, at most 3 starts per hour.
- Daily RSS requests use a 60-second timeout and a 5-second pause between categories.
  Disconnects, incomplete feeds, HTTP 429 and server errors retry only the affected
  category, up to 4 attempts total. The job stops before publication if any feed
  still fails. Logs show the category, retry reason and number of entries read.
- Feishu tenant token requests retry transient HTTP 429/5xx and connection errors
  up to 3 attempts, with a 20-second request timeout. Read-only document access
  checks retry transient failures up to 3 attempts, with a 90-second bridge timeout.
- `arxiv-recovery.timer` checks at **10:30 and 11:30 Beijing time**. It dispatches
  only if today's latest job failed and the `Run arxiv-daily` step was skipped.
  A paper pipeline that started may have partially published; inspect its manifest
  before manually rerunning it. Whole document appends are not automatically replayed.
- The original VLA keyword/category selection, list-only report and destination
  document are unchanged. No PDF/DeepSeek/Zotero processing is enabled.
- Empty valid feeds or fully processed lists produce no new Feishu section.
  A separate read-only Feishu access check runs even when no papers match.
- Failed Feishu writes now fail the job and save `publish_failed`, rather than
  incorrectly entering the completed-paper history.
- List-only publication also reads the document's existing arXiv links before
  writing. Already present IDs (including other versions) are excluded; an entirely
  present list produces no new heading. Requests contain at most 20 blocks.
  Each batch has a `client_token` retained across transient retries, and all
  requested paper links are read back before publication is marked complete.

The default RSS workflow sees the current feed, not a complete historical archive.
Restarting it does not automatically recover every paper missed during the outage.

## Historical backfill

Use the existing `last_n_days` workflow input (inclusive, ending today):

```bash
gh workflow run arxiv-daily.yml --repo Xxyuli/arxiv-daily-feishu --ref main -f last_n_days=11

# Read-only comparison of a saved run against the actual document:
gh workflow run arxiv-daily.yml --repo Xxyuli/arxiv-daily-feishu --ref main -f inspect_run_id=20261129_175614
```

Historical queries use the official Atom API's `submittedDate` filter in UTC,
with 100 records per page and at least 5 seconds between requests. The reported
total and page offsets are checked. A failed/incomplete API result fails the run;
it does not silently substitute today's RSS. Details of dates and pagination:
[arXiv API manual](https://info.arxiv.org/help/api/user-manual.html).

All modes exclude previously completed paper IDs, including different versions,
unless `include_processed=true` is explicitly set. Backfill sections have a date
range title and each link is labelled with its first submission date. These dates
differ from RSS announcement dates; use an overlapping start date and let the
history remove duplicates. Old-paper revisions whose first submission predates
the range are outside this query's coverage.

Inspection skips querying and publishing, saves `feishu_inspect_result.json`
alongside the selected manifest, and reports present/missing paper counts.
After an uncertain write, inspect first. A subsequent list-only rerun checks
document links again so it can complete the remaining papers without resending
ones already present.

## Installed services

Unit templates are in `ops/systemd/`, installed in `~/.config/systemd/user/`:

- `arxiv-runner.service`: runner listener, automatic restart, separate pip/npm
  caches, CPU/memory limits.
- `arxiv-dispatch.service`: runs `ops/dispatch.py` using the existing `gh` login.
- `arxiv-dispatch.timer`: local daily schedule.
- `arxiv-recovery.service` / `arxiv-recovery.timer`: guarded recovery after pre-publication failures.

User lingering is enabled so these services can run without an interactive login.
The runner's directory is `~/Workspace/.arxiv-runner`, accessible only by its owner.
Proxy variables are in that directory's private `.env`; application secrets stay
in GitHub Secrets. Node/Python toolchains are installed by the workflow. No GitHub
cache upload/download is used; local package caches persist between runs.

For another installation, register a **new repository-scoped runner** with label
`arxiv-server` in the private runner directory, copy its `bin/runsvc.sh` to
`runsvc.sh`, and update the paths in the unit templates before installing them.
Do not copy another runner's credentials. Allow only trusted main-branch jobs.

## Operations

```bash
systemctl --user status arxiv-runner.service arxiv-dispatch.timer
systemctl --user list-timers arxiv-dispatch.timer
journalctl --user -u arxiv-runner.service -n 40 --no-pager
journalctl --user -u arxiv-dispatch.service -n 40 --no-pager

# Run through the same overlap guard used by the timer:
systemctl --user start arxiv-dispatch.service
gh run list --repo Xxyuli/arxiv-daily-feishu --workflow arxiv-daily.yml --limit 5

# Stop both daily triggers (stopping only the local timer leaves GitHub cron):
systemctl --user disable --now arxiv-dispatch.timer
systemctl --user disable --now arxiv-recovery.timer
gh workflow disable arxiv-daily.yml --repo Xxyuli/arxiv-daily-feishu
```

Verify a job's runner is `arxiv-local-server`, its document access check succeeds,
and any new `automation-state/automation_runs/*/manifest.json` has
`status=completed` and `feishu.ok=true`. An empty-paper run legitimately creates
no manifest. A successful CI result alone is not evidence of a new document write.

If the server is down, GitHub cannot run the local job. The local proxy and `gh`
authentication must remain available. Secrets changes still take effect through
GitHub repository settings; no server application `.env` needs updating.
