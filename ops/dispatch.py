"""Dispatch the private workflow to this server without copying GitHub secrets."""

import json
import subprocess

REPO = "Xxyuli/arxiv-daily-feishu"
WORKFLOW = "arxiv-daily.yml"


def main():
    result = subprocess.run(
        ["/usr/bin/gh", "run", "list", "--repo", REPO, "--workflow", WORKFLOW,
         "--branch", "main", "--limit", "100", "--json", "databaseId,status"],
        check=True, capture_output=True, text=True, timeout=45,
    )
    active = [run for run in json.loads(result.stdout) if run["status"] != "completed"]
    if active:
        print(f"Workflow already active ({active[0]['databaseId']}); skipped.", flush=True)
        return
    subprocess.run(
        ["/usr/bin/gh", "workflow", "run", WORKFLOW, "--repo", REPO, "--ref", "main"],
        check=True, timeout=45,
    )
    print("Dispatched arxiv-daily to arxiv-server.", flush=True)


if __name__ == "__main__":
    main()
