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
- the workflow is scheduled to run every day at `10:00` Beijing / Hong Kong time
- when no new papers are found, the workflow exits early and does not generate an empty report

## First Validation

Run the workflow manually with:

- `max_papers = 1`
- `skip_zotero = true`

After Feishu publishing succeeds:

1. run again with `skip_zotero = false`
2. inspect Zotero import results
3. keep the scheduled run enabled

## State Persistence

The workflow writes run manifests and lightweight report outputs to:

- `automation-state/automation_runs/`

This branch is created automatically on the first successful workflow run.

The workflow removes large binaries before pushing state:

- PDFs
- extracted images
- temporary paper asset folders

## Feishu Requirements

The publish path depends on the anchor URL:

- `wiki` URL: create a child wiki document
- `docx/docs` URL: append a dated section into the existing document

The app used by CI is:

- `FEISHU_APP_ID`
- `FEISHU_APP_SECRET`

For `wiki` targets, the app must be able to create child docs.

For `docx/docs` targets, the app must be able to append blocks into the existing document.

For `docx/docs`, the workflow appends after the current content and does not overwrite the document.

## Current Schedule

UTC cron:

- `0 2 * * *`

Equivalent local time:

- `10:00` Beijing / Hong Kong time every day

## Main Change Points

Prompt template:

- [arxiv-daily-skill/references/default_prompt.md](../arxiv-daily-skill/references/default_prompt.md)

Feishu report rendering:

- [arxiv-daily-skill/scripts/report_renderer.py](../arxiv-daily-skill/scripts/report_renderer.py)

Feishu publishing behavior:

- [arxiv-daily-skill/scripts/publish_to_feishu.py](../arxiv-daily-skill/scripts/publish_to_feishu.py)
- [arxiv-daily-skill/scripts/feishu_local_publish.ts](../arxiv-daily-skill/scripts/feishu_local_publish.ts)

Workflow env and schedule:

- [.github/workflows/arxiv-daily.yml](../.github/workflows/arxiv-daily.yml)
