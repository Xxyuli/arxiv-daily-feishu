from __future__ import annotations

import json
import os
import re
import subprocess
import time
from pathlib import Path
from typing import Any

import requests

from config_loader import load_runtime_env
from models import DateRange, PaperRecord, TopicSpec


def ensure_root_collection(name: str | None = None) -> str:
    load_runtime_env()
    name = (name or os.getenv("ARXIV_DAILY_ZOTERO_ROOT_COLLECTION") or "arxiv-daily").strip()
    base_url, headers = _zotero_context()
    existing = _find_collection(base_url, headers, name)
    if existing:
        return existing
    return _create_collection(base_url, headers, name, None)


def build_run_collection_name(date_range: DateRange, topic: TopicSpec) -> str:
    if date_range.mode == "last_n_days":
        return f"{date_range.start}_to_{date_range.end}__{topic.slug}"
    if topic.raw:
        return f"{date_range.end}__{topic.slug}"
    return date_range.end


def ensure_run_collection(root_key: str, run_name: str) -> str:
    base_url, headers = _zotero_context()
    existing = _find_child_collection(base_url, headers, root_key, run_name)
    if existing:
        return existing
    return _create_collection(base_url, headers, run_name, root_key)


def import_paper(paper: PaperRecord, collection_key: str) -> dict[str, Any]:
    script_path = _resolve_attach_script()
    command = [
        "python3",
        str(script_path),
        "--arxiv",
        paper.arxiv_id,
        "--collection",
        collection_key,
        "--title",
        paper.title,
        "--abstract",
        paper.abstract,
        "--published-date",
        paper.published_date,
        "--authors-json",
        json.dumps(_sanitize_authors(paper.authors), ensure_ascii=False),
    ]
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip() or "zotero import failed")
    payload = json.loads(result.stdout)
    webdav_imported = payload.get("webdav_imported") or {}
    return {
        "item_key": payload.get("parent_item"),
        "attachment_key": webdav_imported.get("attachment_key"),
        "raw": payload,
    }


def import_all_papers(papers: list[PaperRecord], date_range: DateRange, topic: TopicSpec) -> dict[str, Any]:
    root_key = ensure_root_collection()
    run_name = build_run_collection_name(date_range, topic)
    run_key = ensure_run_collection(root_key, run_name)
    print(f"Target Zotero collection: {run_name} ({run_key})", flush=True)
    imported = 0
    failed = 0
    for index, paper in enumerate(papers, start=1):
        try:
            print(f"[zotero {index}/{len(papers)}] {paper.arxiv_id}", flush=True)
            result = import_paper(paper, run_key)
            paper.zotero_item_key = result["item_key"]
            paper.zotero_attachment_key = result["attachment_key"]
            paper.status["zotero"] = "ok"
            imported += 1
        except Exception as exc:
            paper.status["zotero"] = "failed"
            paper.errors.append(str(exc))
            failed += 1
        time.sleep(_zotero_pause_seconds())
    return {
        "root_collection_key": root_key,
        "run_collection_key": run_key,
        "run_collection_name": run_name,
        "imported": imported,
        "failed": failed,
    }


def _sanitize_authors(author_names: list[str]) -> list[str]:
    cleaned: list[str] = []
    for raw_name in author_names:
        name = _sanitize_author_name(raw_name)
        if name:
            cleaned.append(name)
    return cleaned


def _sanitize_author_name(raw_name: str) -> str:
    name = re.sub(r"\s+", " ", str(raw_name or "").strip())
    if not name:
        return ""

    # RSS occasionally includes affiliation or notes in parentheses; Zotero rejects very long creator fields.
    name = re.sub(r"\s*[\(\（].*?[\)\）]\s*$", "", name).strip(" ,;")
    for open_bracket in ("(", "（"):
        if open_bracket in name:
            name = name.split(open_bracket, 1)[0].strip(" ,;")
    if ", " in name and len(name) > 40:
        name = name.split(", ", 1)[0].strip(" ,;")
    if len(name) > 120:
        for separator in ("...", "……", " - ", " — ", ", "):
            if separator in name:
                name = name.split(separator, 1)[0].strip(" ,;")
                break
    if len(name) > 120:
        name = name[:120].rstrip(" ,;")
    return name


def _zotero_context() -> tuple[str, dict[str, str]]:
    load_runtime_env()
    user_id = os.getenv("ZOTERO_USER_ID", "").strip()
    api_key = os.getenv("ZOTERO_API_KEY", "").strip()
    if not user_id or not api_key:
        raise RuntimeError("ZOTERO_USER_ID and ZOTERO_API_KEY are required")
    return f"https://api.zotero.org/users/{user_id}", {"Zotero-API-Key": api_key, "Content-Type": "application/json"}


def _resolve_attach_script() -> Path:
    load_runtime_env()
    explicit_path = (os.getenv("ARXIV_DAILY_ZOTERO_ATTACH_SCRIPT") or "").strip()
    candidates = []
    if explicit_path:
        candidates.append(Path(explicit_path).expanduser())

    candidates.extend(
        [
            Path(__file__).resolve().parents[2]
            / "codex-zotero-jianguoyun-skill-main"
            / "scripts"
            / "zotero_attach_pdf.py",
            Path.cwd() / "codex-zotero-jianguoyun-skill-main" / "scripts" / "zotero_attach_pdf.py",
            Path.cwd() / "arxiv-daily" / "codex-zotero-jianguoyun-skill-main" / "scripts" / "zotero_attach_pdf.py",
        ]
    )

    for candidate in candidates:
        resolved = candidate.resolve()
        if resolved.exists():
            return resolved

    searched = "\n".join(f"- {candidate}" for candidate in candidates)
    raise RuntimeError(
        "Unable to locate zotero_attach_pdf.py. Set ARXIV_DAILY_ZOTERO_ATTACH_SCRIPT or place the Zotero skill repo in one "
        f"of these locations:\n{searched}"
    )


def _zotero_pause_seconds() -> float:
    raw = (os.getenv("ARXIV_DAILY_ZOTERO_PAUSE_SECONDS") or "").strip()
    if not raw:
        return 1.0
    try:
        value = float(raw)
    except ValueError as exc:
        raise RuntimeError("ARXIV_DAILY_ZOTERO_PAUSE_SECONDS must be numeric") from exc
    return max(0.0, value)


def _find_collection(base_url: str, headers: dict[str, str], name: str) -> str | None:
    response = requests.get(f"{base_url}/collections", headers=headers, params={"limit": 200}, timeout=30)
    response.raise_for_status()
    for row in response.json():
        if row.get("data", {}).get("name") == name:
            return row.get("key")
    return None


def _find_child_collection(base_url: str, headers: dict[str, str], parent_key: str, name: str) -> str | None:
    response = requests.get(
        f"{base_url}/collections/{parent_key}/collections",
        headers=headers,
        params={"limit": 200},
        timeout=30,
    )
    response.raise_for_status()
    for row in response.json():
        if row.get("data", {}).get("name") == name:
            return row.get("key")
    return None


def _create_collection(base_url: str, headers: dict[str, str], name: str, parent_key: str | None) -> str:
    payload: dict[str, Any] = {"name": name}
    if parent_key:
        payload["parentCollection"] = parent_key
    response = requests.post(f"{base_url}/collections", headers=headers, json=[payload], timeout=30)
    response.raise_for_status()
    body = response.json()
    if isinstance(body, dict):
        successful = body.get("successful") or {}
        record = successful.get("0")
        if record and record.get("key"):
            return record["key"]
    if isinstance(body, list) and body and body[0].get("key"):
        return body[0]["key"]
    raise RuntimeError(f"Unexpected Zotero collection create response: {body}")
