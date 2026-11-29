from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime
from pathlib import Path

from config_loader import load_runtime_env, parse_csv_setting
from deepseek_analysis import analyze_paper, build_run_overview, load_deepseek_config, load_prompt
from manifest_utils import collect_historical_arxiv_ids, find_duplicate_manifest, init_manifest, normalize_arxiv_id, save_manifest
from models import RunRequest
from pdf_assets import enrich_paper_assets
from publish_to_feishu import (
    build_publish_plan,
    can_auto_publish,
    check_local_auth,
    publish_via_local_bridge,
    save_publish_plan,
)
from query_arxiv import query_papers
from report_renderer import save_rendered_outputs
from zotero_sync import import_all_papers


DEFAULT_CATEGORIES = ["cs.CV", "cs.AI", "cs.LG", "cs.CL", "cs.RO"]
DEFAULT_KEYWORDS = ["vision language action model", "vision-language-action", "vla"]


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the arxiv-daily pipeline.")
    parser.add_argument("--feishu-doc-url")
    parser.add_argument("--topic")
    parser.add_argument("--date")
    parser.add_argument("--last-n-days", type=int)
    parser.add_argument("--max-papers", type=int)
    parser.add_argument("--output-root")
    parser.add_argument("--include-processed", action="store_true")
    parser.add_argument("--skip-zotero", action="store_true")
    parser.add_argument("--list-only", action="store_true")
    parser.add_argument("--open-auth-browser", dest="open_auth_browser", action="store_true")
    parser.add_argument("--no-open-auth-browser", dest="open_auth_browser", action="store_false")
    parser.set_defaults(open_auth_browser=None)
    return parser.parse_args(argv)


def _parse_bool(value: str | None) -> bool | None:
    if value is None:
        return None
    normalized = value.strip().lower()
    if not normalized:
        return None
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"invalid boolean value: {value}")


def build_request(args: argparse.Namespace) -> RunRequest:
    load_runtime_env()
    feishu_doc_url = (args.feishu_doc_url or os.getenv("ARXIV_DAILY_FEISHU_DOC_URL") or "").strip()
    if not feishu_doc_url:
        raise ValueError("feishu_doc_url is required via --feishu-doc-url or ARXIV_DAILY_FEISHU_DOC_URL")

    categories = parse_csv_setting(os.getenv("ARXIV_DAILY_CATEGORIES")) or DEFAULT_CATEGORIES
    default_keywords = parse_csv_setting(os.getenv("ARXIV_DAILY_DEFAULT_KEYWORDS")) or DEFAULT_KEYWORDS
    topic_raw = args.topic
    if topic_raw is None:
        topic_raw = (os.getenv("ARXIV_DAILY_DEFAULT_TOPIC") or "").strip() or None
    output_root = (
        args.output_root
        or os.getenv("ARXIV_DAILY_OUTPUT_ROOT")
        or str(Path(__file__).resolve().parents[1] / "runs")
    )
    max_papers = args.max_papers
    if max_papers is None:
        raw_max_papers = (os.getenv("ARXIV_DAILY_MAX_PAPERS") or "").strip()
        max_papers = int(raw_max_papers) if raw_max_papers else None
    auto_open_auth_browser = getattr(args, "open_auth_browser", None)
    if auto_open_auth_browser is None:
        auto_open_auth_browser = _parse_bool(os.getenv("ARXIV_DAILY_AUTO_OPEN_FEISHU_AUTH"))
    if auto_open_auth_browser is None:
        auto_open_auth_browser = True
    list_only = bool(getattr(args, "list_only", False))
    if not list_only:
        list_only = bool(_parse_bool(os.getenv("ARXIV_DAILY_LIST_ONLY")))
    return RunRequest(
        feishu_doc_url=feishu_doc_url,
        topic_raw=topic_raw,
        date=args.date,
        last_n_days=args.last_n_days,
        max_papers=max_papers,
        categories=categories,
        default_keywords=default_keywords,
        output_root=output_root,
        auto_open_auth_browser=auto_open_auth_browser,
        include_processed=bool(getattr(args, "include_processed", False)),
        skip_zotero=bool(getattr(args, "skip_zotero", False)),
        list_only=list_only,
    )


def execute_run(request: RunRequest) -> Path | None:
    prompt_path = Path(__file__).resolve().parents[1] / "references" / "default_prompt.md"
    print("Querying arXiv candidates...", flush=True)
    topic, date_range, papers = query_papers(request)
    candidate_count = len(papers)
    if not request.include_processed:
        historical_ids = collect_historical_arxiv_ids(Path(request.output_root))
        papers = [paper for paper in papers if normalize_arxiv_id(paper.arxiv_id) not in historical_ids]
        print(f"History check: {candidate_count} matched, {candidate_count - len(papers)} already processed, {len(papers)} new.", flush=True)
    if not papers:
        return None
    print(f"Matched {len(papers)} paper(s).", flush=True)

    if (
        can_auto_publish(request.feishu_doc_url)
        and os.getenv("ARXIV_DAILY_SKIP_FEISHU_PUBLISH", "").strip().lower() not in {"1", "true", "yes"}
    ):
        auth_status = check_local_auth(
            request.feishu_doc_url,
            open_browser=request.auto_open_auth_browser,
        )
        if auth_status.get("status") == "auth_required":
            if request.auto_open_auth_browser:
                raise RuntimeError(
                    "Feishu authorization is required before running arxiv-daily. "
                    "The browser authorization page has been opened. Complete authorization, then rerun."
                )
            raise RuntimeError(
                "Feishu authorization is required before running arxiv-daily. "
                "Run `python3 /Users/xiaoyu/.codex/skills/arxiv-daily/scripts/check_feishu_auth.py --open-browser`, "
                "complete browser authorization, then rerun."
            )

    run_id = datetime.now().strftime("%Y%m%d_%H%M%S")
    run_dir = Path(request.output_root) / run_id
    work_dir = run_dir / "papers"
    manifest = init_manifest(request, topic, date_range, run_id)
    if date_range.mode != "today_visible":
        manifest.title = f"历史补抓 {date_range.start} 至 {date_range.end}"
        manifest.feishu["target_title"] = manifest.title
    manifest.papers = papers
    manifest.stats["matched_before_dedup"] = candidate_count
    manifest.stats["already_processed"] = candidate_count - len(papers)
    manifest.stats["total_papers"] = len(papers)
    manifest.stats["grouped_dates"] = len({paper.published_date for paper in papers})
    manifest.status = "queried"
    save_manifest(manifest, run_dir / "manifest.json")

    if not request.include_processed:
        duplicate = find_duplicate_manifest(
            Path(request.output_root),
            run_id,
            [paper.arxiv_id for paper in manifest.papers],
        )
        if duplicate is not None:
            manifest.status = "cancelled_duplicate_list"
            manifest.errors.append(
                "Current paper list matches a previous run. Execution cancelled to avoid duplicate processing."
            )
            manifest.stats["duplicate_against"] = duplicate
            save_manifest(manifest, run_dir / "manifest.json")
            return run_dir

    if request.list_only:
        print("List-only mode: skipping PDF downloads, Zotero import, and DeepSeek analysis.", flush=True)
        for paper in manifest.papers:
            paper.status["pdf"] = "skipped"
            paper.status["assets"] = "skipped"
            paper.status["zotero"] = "skipped"
            paper.status["analysis"] = "skipped"
        manifest.zotero["skipped"] = True
        manifest.stats["images_found"] = 0
        manifest.stats["analysis_failed"] = 0
        manifest.stats["run_overview"] = f"本次共收录 {len(manifest.papers)} 篇论文。"
        manifest.status = "list_only_ready"
        save_manifest(manifest, run_dir / "manifest.json")
    else:
        print("Downloading PDFs and extracting assets...", flush=True)
        for index, paper in enumerate(manifest.papers, start=1):
            try:
                print(f"[assets {index}/{len(manifest.papers)}] {paper.arxiv_id}", flush=True)
                enrich_paper_assets(paper, work_dir)
            except Exception as exc:
                paper.status["pdf"] = "failed"
                paper.status["assets"] = "failed"
                paper.errors.append(str(exc))
        manifest.stats["images_found"] = sum(
            1 for paper in manifest.papers if paper.image_path or paper.result_image_path
        )
        manifest.status = "assets_ready"
        save_manifest(manifest, run_dir / "manifest.json")

        if manifest.papers and not request.skip_zotero:
            try:
                print("Importing papers into Zotero...", flush=True)
                zotero_result = import_all_papers(manifest.papers, date_range, topic)
                manifest.zotero.update(zotero_result)
            except Exception as exc:
                manifest.errors.append(f"zotero import failed: {exc}")
                for paper in manifest.papers:
                    if paper.status["zotero"] == "pending":
                        paper.status["zotero"] = "failed"
                        paper.errors.append(str(exc))
        elif request.skip_zotero:
            manifest.zotero["skipped"] = True
            for paper in manifest.papers:
                if paper.status["zotero"] == "pending":
                    paper.status["zotero"] = "skipped"
        manifest.status = "zotero_processed"
        save_manifest(manifest, run_dir / "manifest.json")

        try:
            api_key, base_url, model = load_deepseek_config()
            prompt_text = load_prompt(prompt_path)
            manifest.status = "analysis_processing"
            save_manifest(manifest, run_dir / "manifest.json")
            print("Running DeepSeek analysis...", flush=True)
            for index, paper in enumerate(manifest.papers, start=1):
                try:
                    print(f"[analysis {index}/{len(manifest.papers)}] {paper.arxiv_id}", flush=True)
                    paper.analysis = analyze_paper(paper, api_key, base_url, model, prompt_text)
                    paper.status["analysis"] = "ok"
                except Exception as exc:
                    paper.status["analysis"] = "failed"
                    paper.errors.append(str(exc))
                    paper.analysis = None
                save_manifest(manifest, run_dir / "manifest.json")
            manifest.stats["analysis_failed"] = sum(1 for paper in manifest.papers if paper.status["analysis"] != "ok")
            print("Building run overview...", flush=True)
            manifest.stats["run_overview"] = build_run_overview(manifest.papers, api_key, base_url, model)
        except Exception as exc:
            manifest.errors.append(f"deepseek setup failed: {exc}")
            manifest.stats["run_overview"] = "🤖 运行概览：本次运行生成了论文清单和本地素材，但 DeepSeek 分析阶段未完成。"
        manifest.status = "analysis_processed"
        save_manifest(manifest, run_dir / "manifest.json")

    print("Rendering local report artifacts...", flush=True)
    outputs = save_rendered_outputs(manifest, run_dir)
    manifest.outputs.update(outputs)
    publish_plan = build_publish_plan(manifest, Path(outputs["feishu_payload"]))
    publish_plan_path = run_dir / "publish_plan.json"
    save_publish_plan(publish_plan, publish_plan_path)
    manifest.outputs["publish_plan"] = str(publish_plan_path)
    manifest.feishu["publish_ready"] = True
    try:
        print("Publishing report to Feishu...", flush=True)
        publish_result = publish_via_local_bridge(manifest, Path(outputs["feishu_payload"]), run_dir)
        manifest.feishu.update(publish_result)
        if publish_result.get("status") == "skipped":
            for paper in manifest.papers:
                if paper.status["feishu"] == "pending":
                    paper.status["feishu"] = "skipped"
        else:
            for paper in manifest.papers:
                paper.status["feishu"] = "ok"
    except Exception as exc:
        manifest.errors.append(str(exc))
        manifest.feishu["publish_error"] = str(exc)
        for paper in manifest.papers:
            if paper.status["feishu"] == "pending":
                paper.status["feishu"] = "failed"
        manifest.status = "publish_failed"
        save_manifest(manifest, run_dir / "manifest.json")
        raise RuntimeError(f"Feishu publishing failed; saved retryable state in {run_dir}") from exc
    manifest.status = "completed"
    save_manifest(manifest, run_dir / "manifest.json")
    print(f"Run completed: {run_dir}", flush=True)
    return run_dir


def main(argv: list[str] | None = None) -> int:
    try:
        args = parse_args(argv)
        request = build_request(args)
        run_dir = execute_run(request)
        if run_dir is None:
            print("No matching papers found. Skipped Zotero import and Feishu publishing.")
            return 0
        print(run_dir)
        return 0
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
