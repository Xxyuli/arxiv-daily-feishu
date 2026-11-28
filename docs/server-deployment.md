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
  This does not automatically retry a failed publication job; inspect that job's
  manifest before rerunning because a remote write may have partially succeeded.
- The original VLA keyword/category selection, list-only report and destination
  document are unchanged. No PDF/DeepSeek/Zotero processing is enabled.
- Empty valid feeds or fully processed lists produce no new Feishu section.
  A separate read-only Feishu access check runs even when no papers match.
- Failed Feishu writes now fail the job and save `publish_failed`, rather than
  incorrectly entering the completed-paper history.

The default RSS workflow sees the current feed, not a complete historical archive.
Restarting it does not automatically recover every paper missed during the outage.

## Installed services

Unit templates are in `ops/systemd/`, installed in `~/.config/systemd/user/`:

- `arxiv-runner.service`: runner listener, automatic restart, separate pip/npm
  caches, CPU/memory limits.
- `arxiv-dispatch.service`: runs `ops/dispatch.py` using the existing `gh` login.
- `arxiv-dispatch.timer`: local daily schedule.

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
gh workflow disable arxiv-daily.yml --repo Xxyuli/arxiv-daily-feishu
```

Verify a job's runner is `arxiv-local-server`, its document access check succeeds,
and any new `automation-state/automation_runs/*/manifest.json` has
`status=completed` and `feishu.ok=true`. An empty-paper run legitimately creates
no manifest. A successful CI result alone is not evidence of a new document write.

If the server is down, GitHub cannot run the local job. The local proxy and `gh`
authentication must remain available. Secrets changes still take effect through
GitHub repository settings; no server application `.env` needs updating.
