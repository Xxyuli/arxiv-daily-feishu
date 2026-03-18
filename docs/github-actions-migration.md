# GitHub Actions Migration

This repo migrates the local `arxiv-daily` pipeline to GitHub Actions while keeping the local Codex skill intact.

## Required Actions Secrets

- `ARXIV_DAILY_FEISHU_DOC_URL`
- `DEEPSEEK_API_KEY`
- `ZOTERO_API_KEY`
- `ZOTERO_USER_ID`
- `JIANGUOYUN_WEBDAV_URL`
- `JIANGUOYUN_WEBDAV_USER`
- `JIANGUOYUN_WEBDAV_PASSWORD`
- `FEISHU_APP_ID`
- `FEISHU_APP_SECRET`

Optional:

- `ARXIV_DAILY_CONTACT_EMAIL`

## GitHub Actions Runtime Model

- `arxiv-daily-skill` runs directly from this repository.
- `Feishu-MCP` is executed inside the GitHub runner, not on your local machine.
- Feishu uses `tenant` auth in CI.
- daily dedupe state is persisted in the `automation-state` branch.

## First Validation

Run the workflow manually with:

- `max_papers = 1`
- `skip_zotero = true`

After Feishu publishing succeeds:

1. run again with `skip_zotero = false`
2. inspect Zotero import results
3. enable schedule later if desired

## State Persistence

The workflow writes run manifests and lightweight report outputs to:

- `automation-state/automation_runs/`

This branch is created automatically on the first successful workflow run.

The workflow removes large binaries before pushing state:

- PDFs
- extracted images
- temporary paper asset folders

## Feishu Requirements

The target wiki or folder must grant edit permission to the Feishu app used by:

- `FEISHU_APP_ID`
- `FEISHU_APP_SECRET`

If the app can read but cannot create child docs, the publish step will fail.

## Schedule Recommendation

Do not enable cron until manual runs are stable.

Suggested production schedule later:

- weekdays only
- 2 evening runs in Hong Kong time

This matches the current `today visible` RSS logic and gives room for delayed arXiv updates.
