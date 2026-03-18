from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from models import DateRange, RunManifest, RunRequest, TopicSpec


PROCESSED_RUN_STATUSES = {"completed"}


def init_manifest(request: RunRequest, topic: TopicSpec, date_range: DateRange, run_id: str) -> RunManifest:
    return RunManifest(
        run_id=run_id,
        title=date_range.compact_title(),
        request=request,
        topic=topic,
        date_range=date_range,
        stats={
            "total_papers": 0,
            "grouped_dates": 0,
            "images_found": 0,
            "analysis_failed": 0,
        },
        feishu={
            "source_doc_url": request.feishu_doc_url,
            "target_doc_id": None,
            "target_title": date_range.compact_title(),
            "publish_ready": False,
        },
        zotero={
            "root_collection": "arxiv-daily",
            "run_collection": None,
        },
    )


def update_paper_status(manifest: RunManifest, arxiv_id: str, step: str, payload: dict[str, Any]) -> None:
    for paper in manifest.papers:
        if paper.arxiv_id != arxiv_id:
            continue
        paper.status[step] = payload.get("status", "updated")
        if "error" in payload and payload["error"]:
            paper.errors.append(str(payload["error"]))
        if "fields" in payload:
            for key, value in payload["fields"].items():
                setattr(paper, key, value)
        break


def save_manifest(manifest: RunManifest, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")


def load_manifest(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def find_duplicate_manifest(output_root: Path, current_run_id: str, arxiv_ids: list[str]) -> dict[str, Any] | None:
    current_signature = normalize_arxiv_id_list(arxiv_ids)
    if not current_signature:
        return None

    runs_dir = output_root
    if not runs_dir.exists():
        return None

    for manifest_path in sorted(runs_dir.glob("*/manifest.json"), reverse=True):
        if manifest_path.parent.name == current_run_id:
            continue
        try:
            manifest = load_manifest(manifest_path)
        except Exception:
            continue
        if manifest.get("status") not in PROCESSED_RUN_STATUSES:
            continue
        historical_signature = normalize_arxiv_id_list(
            [paper.get("arxiv_id", "") for paper in manifest.get("papers", [])]
        )
        if historical_signature and historical_signature == current_signature:
            return {
                "manifest_path": str(manifest_path),
                "run_id": manifest.get("run_id"),
                "title": manifest.get("title"),
                "status": manifest.get("status"),
            }
    return None


def collect_historical_arxiv_ids(output_root: Path) -> set[str]:
    historical_ids: set[str] = set()
    if not output_root.exists():
        return historical_ids

    for manifest_path in sorted(output_root.glob("*/manifest.json"), reverse=True):
        try:
            manifest = load_manifest(manifest_path)
        except Exception:
            continue
        if manifest.get("status") not in PROCESSED_RUN_STATUSES:
            continue
        for paper in manifest.get("papers", []):
            normalized = normalize_arxiv_id(paper.get("arxiv_id", ""))
            if normalized:
                historical_ids.add(normalized)
    return historical_ids


def normalize_arxiv_id_list(arxiv_ids: list[str]) -> list[str]:
    normalized = sorted({normalize_arxiv_id(arxiv_id) for arxiv_id in arxiv_ids if arxiv_id})
    return [item for item in normalized if item]


def normalize_arxiv_id(arxiv_id: str) -> str:
    return re.sub(r"v\d+$", "", arxiv_id.strip())
