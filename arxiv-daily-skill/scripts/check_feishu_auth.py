from __future__ import annotations

import argparse
import json
import sys

from config_loader import load_runtime_env
from publish_to_feishu import check_local_auth


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Check or trigger Feishu auth for arxiv-daily.")
    parser.add_argument("--feishu-doc-url")
    parser.add_argument("--open-browser", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    load_runtime_env()
    args = parse_args(argv)

    import os

    feishu_doc_url = (args.feishu_doc_url or os.getenv("ARXIV_DAILY_FEISHU_DOC_URL") or "").strip()
    if not feishu_doc_url:
        print("feishu_doc_url is required via --feishu-doc-url or ARXIV_DAILY_FEISHU_DOC_URL", file=sys.stderr)
        return 2

    result = check_local_auth(feishu_doc_url, open_browser=args.open_browser)
    print(json.dumps(result, ensure_ascii=False))
    if result.get("status") == "auth_required":
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
