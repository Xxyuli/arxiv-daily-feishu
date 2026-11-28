# arxiv-daily-feishu

`arxiv-daily-feishu` is the GitHub Actions deployment repo for the `arxiv-daily` workflow.

Execution now uses a private runner on the local Linux server, with a server timer
at 10:00 Hong Kong time and GitHub cron as fallback. See
[server deployment and operations](docs/server-deployment.md).

It keeps the original local Codex skill untouched and adds a cloud execution path for:

- querying the latest visible arXiv papers by topic
- publishing the daily paper list to Feishu
- optionally running the older full report path with PDF assets, DeepSeek analysis, and Zotero import

## What This Repo Changes

- This repo is for GitHub Actions deployment only.
- The original local repos and the installed local Codex skill are not the runtime target here.
- The workflow runs daily at **10:00 Beijing / Hong Kong time**.
- If there are **no new papers**, the workflow exits early and does not generate an empty report.

## Runtime Behavior

The workflow entry is:

- [.github/workflows/arxiv-daily.yml](.github/workflows/arxiv-daily.yml)

Default behavior:

- query arXiv RSS using the configured categories and keywords
- skip already processed daily papers using the persisted `automation-state` branch
- run in `list_only` mode, publishing only paper titles and arXiv links
- skip PDF downloads, image extraction, Zotero import, and DeepSeek analysis
- write lightweight run state back to `automation-state`

Feishu publishing behavior depends on the anchor URL:

- `wiki` URL: append a new dated section to the wiki node's underlying document
- `docx/docs` URL: append a new dated section to the existing document

For `wiki` and `docx/docs`, the workflow **appends after the existing content**. It does not overwrite the document.
The appended daily section uses a level-2 date heading, so you can create level-1 month headings manually and fold each day below them.

## Repository Layout

- [arxiv-daily-skill](arxiv-daily-skill)
  - main Python pipeline
- [Feishu-MCP](Feishu-MCP)
  - Feishu document bridge used by the publish step
- [codex-zotero-jianguoyun-skill-main](codex-zotero-jianguoyun-skill-main)
  - Zotero + Jianguoyun helper scripts
- [.github/workflows/arxiv-daily.yml](.github/workflows/arxiv-daily.yml)
  - GitHub Actions workflow
- [docs/github-actions-migration.md](docs/github-actions-migration.md)
  - deployment notes

## Deployment

1. Create a private GitHub repository and push this repo.
2. Add the required GitHub Actions secrets:
   - `ARXIV_DAILY_FEISHU_DOC_URL`
   - `FEISHU_APP_ID`
   - `FEISHU_APP_SECRET`
   - optional: `ARXIV_DAILY_CONTACT_EMAIL`
   - optional full-report mode: `DEEPSEEK_API_KEY`
   - optional Zotero import: `ZOTERO_API_KEY`, `ZOTERO_USER_ID`, `JIANGUOYUN_WEBDAV_URL`, `JIANGUOYUN_WEBDAV_USER`, `JIANGUOYUN_WEBDAV_PASSWORD`
3. Confirm the Feishu app has permission to write to the target resource.
   Register and start the `arxiv-server` runner described in the server deployment notes.
4. Run the workflow manually once for smoke testing.
5. After the smoke test passes, keep using the built-in daily schedule or trigger manually when needed.

## Manual Smoke Test

Use the workflow dispatch inputs:

- `max_papers = 1`
- `include_processed = false`

This is the fastest way to validate:

- dependency installation
- Feishu publishing
- `automation-state` persistence

## Daily Schedule

The workflow is already configured to run every day at **10:00 Beijing / Hong Kong time**.

Cron in UTC:

- `0 2 * * *`

If you want to change the schedule later, edit:

- [.github/workflows/arxiv-daily.yml](.github/workflows/arxiv-daily.yml)
- [ops/systemd/arxiv-dispatch.timer](ops/systemd/arxiv-dispatch.timer), then reinstall the unit and reload the user systemd manager.

## Where To Change Things

Prompt template:

- [default_prompt.md](arxiv-daily-skill/references/default_prompt.md)

`list_only` mode:

- Enabled in [.github/workflows/arxiv-daily.yml](.github/workflows/arxiv-daily.yml) with `ARXIV_DAILY_LIST_ONLY: "1"`.
- To restore the older full report path, set `ARXIV_DAILY_LIST_ONLY` to `"0"` and configure DeepSeek and Zotero secrets as needed.

Feishu report rendering and document block structure:

- [report_renderer.py](arxiv-daily-skill/scripts/report_renderer.py)

Feishu publish behavior:

- [publish_to_feishu.py](arxiv-daily-skill/scripts/publish_to_feishu.py)
- [feishu_local_publish.ts](arxiv-daily-skill/scripts/feishu_local_publish.ts)

For `docx/docs` append mode, [feishu_local_publish.ts](arxiv-daily-skill/scripts/feishu_local_publish.ts) controls the outline levels. The daily date heading is level 2, and the report's internal headings are demoted by one level during append.

Default keywords, categories, runtime env, and schedule:

- [.github/workflows/arxiv-daily.yml](.github/workflows/arxiv-daily.yml)

Zotero import bridge:

- [zotero_attach_pdf.py](codex-zotero-jianguoyun-skill-main/scripts/zotero_attach_pdf.py)

## State Persistence

Processed runs are persisted to the `automation-state` branch.

That branch stores lightweight outputs such as:

- `manifest.json`
- `report.md`
- `feishu_payload.json`
- `feishu_publish_result.json`

Large binaries are pruned before the branch is updated.

## Notes

- This repo is the cloud deployment path.
- The original local Codex skill remains available for local interactive use.
- `tenant` auth is used in GitHub Actions.
- For `wiki` and `docx/docs` anchors, publishing means append-to-document, not create-a-new-document.
