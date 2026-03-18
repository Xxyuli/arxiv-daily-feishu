---
name: arxiv-daily
description: Use when fetching arXiv papers by topic and date, importing all matched papers into Zotero with Jianguoyun WebDAV, analyzing them with DeepSeek, and publishing a grouped daily report to Feishu.
---

# arXiv Daily Skill

Use this skill when the user wants to:

- fetch arXiv papers for a topic
- fetch papers for a specific day or the last N days
- default to the latest visible relevant papers today when date inputs are omitted
- import all matched papers into Zotero under the root collection `arxiv-daily`
- create a new Feishu report in the same folder as a provided Feishu document URL

## Inputs

- `feishu_doc_url` required unless `ARXIV_DAILY_FEISHU_DOC_URL` is set in a local env file
- `topic` optional
- `date` optional, format `YYYY-MM-DD`
- `last_n_days` optional integer
- `max_papers` optional integer, useful for lightweight tests
- `include_processed` optional flag, useful when rerendering or validating an already processed daily set
- `skip_zotero` optional flag, useful when rerendering results without creating duplicate Zotero entries

Rules:

- `date` and `last_n_days` are mutually exclusive
- if neither is provided, use a recent visibility window ending today, then exclude papers already processed in earlier runs
- if `topic` is omitted, use:
  - `vision language action model`
  - `vision-language-action`
  - `vla`
- if `max_papers` is omitted, process all matched papers

## Local Configuration

This skill loads runtime settings from these files in order:

- `~/.codex/skills/arxiv-daily/.env.local`
- `~/.codex/skills/arxiv-daily/.env`
- `~/.zotero_env`

Use `.env.local` for machine-specific values. Supported keys include:

- `ARXIV_DAILY_FEISHU_DOC_URL`
- `ARXIV_DAILY_DEFAULT_TOPIC`
- `ARXIV_DAILY_DEFAULT_KEYWORDS`
- `ARXIV_DAILY_CATEGORIES`
- `ARXIV_DAILY_MAX_PAPERS`
- `ARXIV_DAILY_OUTPUT_ROOT`
- `ARXIV_DAILY_ZOTERO_ROOT_COLLECTION`
- `ARXIV_DAILY_ZOTERO_ATTACH_SCRIPT`
- `ARXIV_DAILY_FEISHU_MCP_ROOT`
- `ARXIV_DAILY_SKIP_FEISHU_PUBLISH`
- `ARXIV_DAILY_AUTO_OPEN_FEISHU_AUTH`
- `DEEPSEEK_API_KEY`
- `DEEPSEEK_BASE_URL`
- `DEEPSEEK_MODEL`
- `ZOTERO_API_KEY`
- `ZOTERO_USER_ID`
- `JIANGUOYUN_WEBDAV_URL`
- `JIANGUOYUN_WEBDAV_USER`
- `JIANGUOYUN_WEBDAV_PASSWORD`

## Default Categories

- `cs.CV`
- `cs.AI`
- `cs.LG`
- `cs.CL`
- `cs.RO`

## Execution Order

1. Run `python3 scripts/run_arxiv_daily.py ...` inside this skill directory.
2. If Feishu publishing is enabled and the anchor URL is a wiki URL, check Feishu auth before the pipeline starts.
3. If auth has expired, open the browser authorization page automatically by default, then exit early.
4. Fetch and rank papers from arXiv first. In the default no-date mode, read the latest category RSS feeds, apply strict keyword phrase filtering on titles and abstracts, keep both first-time announcements and updated versions of older papers, and exclude papers already processed in prior runs. If no papers remain, exit without creating local run artifacts or publishing an empty report.
5. Download, analyze, and import matching papers into Zotero.
6. Render local outputs including `manifest.json`, `report.md`, and `feishu_payload.json`.
7. Auto-publish the grouped report to Feishu through the local `Feishu-MCP` bridge when auth is valid.

## Publishing Rules

- document title must be `YYYY-MM-DD`
- include an AI-generated run overview
- include a full paper list with links
- group detailed analysis by date
- each paper must include text even if no image was extracted
- images are optional and should prefer main figure, then key experimental result
- auto publish currently supports wiki anchor URLs
- the source wiki node is used as the parent node for newly created reports

## Failure Handling

- do not stop the whole run because one paper fails
- if no papers remain after the current date/topic query and default-mode history filtering, exit early without creating a run record or Feishu document
- if image extraction fails, continue with text only
- if DeepSeek fails for one paper, record a placeholder note
- if Feishu auth is missing or expired, fail fast before the heavy pipeline work starts
- if Zotero succeeds but Feishu publishing is skipped or fails, preserve manifest and payload for rerun
