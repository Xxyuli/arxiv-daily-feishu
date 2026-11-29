"""Read-only comparison of a saved paper list against its Feishu document."""
import json
import os
import re
from pathlib import Path

from publish_to_feishu import _run_node_bridge


def main():
    run_id = os.environ["INSPECT_RUN_ID"]
    if not re.fullmatch(r"\d{8}_\d{6}", run_id):
        raise ValueError("Invalid run ID")
    root = Path(os.environ["ARXIV_DAILY_OUTPUT_ROOT"]).resolve() / run_id
    manifest = json.loads((root / "manifest.json").read_text())
    result_path = root / "feishu_inspect_result.json"
    result = _run_node_bridge("feishu_local_publish.ts", [
        "--payload", str(root / "feishu_payload.json"),
        "--source-doc-url", os.environ["ARXIV_DAILY_FEISHU_DOC_URL"],
        "--title", manifest["title"], "--result-path", str(result_path),
        "--list-only", "1", "--inspect-only", "1",
    ], timeout=180)
    if result.returncode:
        raise RuntimeError("Feishu read-only inspection failed: " + result.stderr)
    audit = json.loads(result_path.read_text())
    print(json.dumps({k: v for k, v in audit.items() if k != "missing_ids"}))


if __name__ == "__main__":
    main()
