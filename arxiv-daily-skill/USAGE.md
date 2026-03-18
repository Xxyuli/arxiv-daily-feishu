# arxiv-daily Usage

## Configuration

The skill loads configuration in this order:

1. `~/.codex/skills/arxiv-daily/.env.local`
2. `~/.codex/skills/arxiv-daily/.env`
3. `~/.zotero_env`

Recommended practice:

- Put all real secrets in `.env.local`
- Keep `.env.example` as a template only

Minimum required settings:

```bash
ARXIV_DAILY_FEISHU_DOC_URL=
DEEPSEEK_API_KEY=
ZOTERO_API_KEY=
ZOTERO_USER_ID=
JIANGUOYUN_WEBDAV_URL=
JIANGUOYUN_WEBDAV_USER=
JIANGUOYUN_WEBDAV_PASSWORD=
```

Useful optional settings:

```bash
ARXIV_DAILY_DEFAULT_TOPIC=
ARXIV_DAILY_DEFAULT_KEYWORDS=vision language action model,vision-language-action,vla
ARXIV_DAILY_CATEGORIES=cs.CV,cs.AI,cs.LG,cs.CL,cs.RO
ARXIV_DAILY_MAX_PAPERS=
ARXIV_DAILY_OUTPUT_ROOT=
ARXIV_DAILY_ZOTERO_ROOT_COLLECTION=arxiv-daily
ARXIV_DAILY_CONTACT_EMAIL=
ARXIV_DAILY_ZOTERO_ATTACH_SCRIPT=
ARXIV_DAILY_ZOTERO_PAUSE_SECONDS=1
ARXIV_DAILY_FEISHU_MCP_ROOT=
ARXIV_DAILY_SKIP_FEISHU_PUBLISH=
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-chat
DEEPSEEK_TIMEOUT_SECONDS=90
DEEPSEEK_OVERVIEW_TIMEOUT_SECONDS=60
```

## First Run

Lightweight test:

```bash
python3 /Users/xiaoyu/.codex/skills/arxiv-daily/scripts/run_arxiv_daily.py \
  --last-n-days 7 \
  --max-papers 1
```

If Feishu auth has expired, `run_arxiv_daily.py` now opens the browser authorization page by default and exits early.
You can disable that for a specific run with:

```bash
python3 /Users/xiaoyu/.codex/skills/arxiv-daily/scripts/run_arxiv_daily.py \
  --last-n-days 7 \
  --max-papers 1 \
  --no-open-auth-browser
```

Check Feishu auth only:

```bash
python3 /Users/xiaoyu/.codex/skills/arxiv-daily/scripts/check_feishu_auth.py
```

If auth has expired, open the browser authorization page:

```bash
python3 /Users/xiaoyu/.codex/skills/arxiv-daily/scripts/check_feishu_auth.py --open-browser
```

Single day:

```bash
python3 /Users/xiaoyu/.codex/skills/arxiv-daily/scripts/run_arxiv_daily.py \
  --date 2026-03-18
```

Default no-date behavior:

- read the latest papers from the configured category RSS feeds
- filter by strict keyword phrase matching
- keep both first-time announcements and updated versions of older papers
- exclude arXiv IDs already processed in earlier runs
- skip the run entirely if nothing new remains

Custom topic:

```bash
python3 /Users/xiaoyu/.codex/skills/arxiv-daily/scripts/run_arxiv_daily.py \
  --topic "vla, vision-language-action" \
  --last-n-days 3

Rerun today's visible set without historical dedupe and without Zotero writes:

```bash
python3 /Users/xiaoyu/.codex/skills/arxiv-daily/scripts/run_arxiv_daily.py \
  --include-processed \
  --skip-zotero
```
```

## Outputs

Each run creates:

- `runs/<run_id>/manifest.json`
- `runs/<run_id>/report.md`
- `runs/<run_id>/feishu_payload.json`
- `runs/<run_id>/publish_plan.json`
- `runs/<run_id>/feishu_publish_result.json` when auto publish succeeds

When the anchor URL is a wiki URL and `Feishu-MCP` is available locally, the run now auto-publishes the report to Feishu and records the result in `manifest.json`.
If no papers match the current date/topic query, the command exits successfully without creating a run directory or publishing an empty report.

## How To Adjust

### AI model

Change these in `.env.local`:

```bash
DEEPSEEK_BASE_URL=
DEEPSEEK_MODEL=
```

If the API remains OpenAI-compatible, no code change is needed.

### Prompt

Edit:

- `~/.codex/skills/arxiv-daily/references/default_prompt.md`

That file controls:

- required JSON schema
- section titles and detail level
- style and evidence requirements

### Feishu document format

Edit:

- `~/.codex/skills/arxiv-daily/scripts/report_renderer.py`
- `~/.codex/skills/arxiv-daily/references/feishu_template.json`

`report_renderer.py` controls:

- grouping by date
- heading levels
- image insertion
- list rendering
- block ordering

### Feishu publishing

Optional settings in `.env.local`:

```bash
ARXIV_DAILY_FEISHU_MCP_ROOT=/Users/xiaoyu/PhD/Codex-Workspace/Feishu-MCP
ARXIV_DAILY_SKIP_FEISHU_PUBLISH=
ARXIV_DAILY_AUTO_OPEN_FEISHU_AUTH=
```

Notes:

- auto publish currently supports wiki anchor URLs
- the source wiki node is treated as the parent node for newly created reports
- `user` auth in local `Feishu-MCP` is recommended
- `run_arxiv_daily.py` now checks Feishu auth before the pipeline starts
- by default, expired auth opens the browser authorization page automatically
- set `ARXIV_DAILY_AUTO_OPEN_FEISHU_AUTH=0` or pass `--no-open-auth-browser` if you only want a text prompt
- if you only want local artifacts and no Feishu write, set `ARXIV_DAILY_SKIP_FEISHU_PUBLISH=1`

### GitHub Actions

For the GitHub Actions deployment in this repo:

- use `tenant` auth, not local `user` auth
- set `ARXIV_DAILY_AUTO_OPEN_FEISHU_AUTH=0`
- set `ARXIV_DAILY_FEISHU_MCP_ROOT` to the checked-out `Feishu-MCP` path
- set `ARXIV_DAILY_ZOTERO_ATTACH_SCRIPT` to the checked-out `zotero_attach_pdf.py`
- persist `ARXIV_DAILY_OUTPUT_ROOT` through the `automation-state` branch

### Query scope

Adjust these in `.env.local`:

```bash
ARXIV_DAILY_DEFAULT_TOPIC=
ARXIV_DAILY_DEFAULT_KEYWORDS=
ARXIV_DAILY_CATEGORIES=
ARXIV_DAILY_MAX_PAPERS=
ARXIV_DAILY_CONTACT_EMAIL=
```

`ARXIV_DAILY_CONTACT_EMAIL` is optional, but recommended for arXiv API etiquette and rate-limit handling.

### Zotero location

Adjust:

```bash
ARXIV_DAILY_ZOTERO_ROOT_COLLECTION=
ARXIV_DAILY_ZOTERO_ATTACH_SCRIPT=
```

The skill will create run-specific sub-collections under that root.
If the Zotero helper repo is not in the default workspace location, point `ARXIV_DAILY_ZOTERO_ATTACH_SCRIPT` to `zotero_attach_pdf.py`.

## Notes

- `max_papers` is mainly for testing; leaving it empty means full processing
- images are optional; text analysis should still be generated when extraction fails
- Feishu publishing depends on the configured anchor wiki URL, local `Feishu-MCP`, and valid `user` or `tenant` auth
