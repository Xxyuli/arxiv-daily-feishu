# arxiv-daily-feishu

GitHub Actions deployment repo for the `arxiv-daily` workflow.

This repo packages the existing local pipeline into a cloud-run layout without breaking the current local Codex skill workflow.

## Repository Layout

- `arxiv-daily-skill/`
  - main Python pipeline
- `Feishu-MCP/`
  - Feishu document bridge used by the publish step
- `codex-zotero-jianguoyun-skill-main/`
  - Zotero + Jianguoyun helper scripts
- `.github/workflows/arxiv-daily.yml`
  - manual GitHub Actions entrypoint for the cloud migration
- `docs/github-actions-migration.md`
  - setup, secrets, and rollout notes

## What This Repo Is For

- run `arxiv-daily` from GitHub Actions
- publish reports to Feishu with tenant auth
- keep daily dedupe state in a dedicated `automation-state` branch
- preserve the existing local workflow for manual runs and debugging

## First Rollout

1. Push this repository.
2. Add the required GitHub Actions secrets listed in [docs/github-actions-migration.md](docs/github-actions-migration.md).
3. Run the `arxiv-daily` workflow manually with:
   - `max_papers = 1`
   - `skip_zotero = true`
4. Confirm:
   - the Feishu document is created successfully
   - the `automation-state` branch is created and updated
5. Re-run without `skip_zotero`.
6. Only then enable a schedule.

## Notes

- The workflow is manual-only on first commit.
- The cloud path uses Feishu `tenant` auth, not local `user` auth.
- The local Codex skill remains the source for interactive use.
