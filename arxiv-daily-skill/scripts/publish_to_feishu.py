from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

from models import RunManifest


def extract_doc_token(url: str) -> str | None:
    match = re.search(r"/docx/([A-Za-z0-9_-]+)", url)
    if match:
        return match.group(1)
    match = re.search(r"/docs/([A-Za-z0-9_-]+)", url)
    if match:
        return match.group(1)
    return None


def extract_wiki_token(url: str) -> str | None:
    match = re.search(r"/wiki/([A-Za-z0-9_-]+)", url)
    if match:
        return match.group(1)
    return None


def candidate_feishu_mcp_roots() -> list[Path]:
    env_root = os.getenv("ARXIV_DAILY_FEISHU_MCP_ROOT", "").strip()
    candidates: list[Path] = []
    if env_root:
        candidates.append(Path(env_root).expanduser())
    candidates.extend(
        [
            Path.cwd() / "Feishu-MCP",
            Path.cwd().parent / "Feishu-MCP",
            Path("/Users/xiaoyu/PhD/Codex-Workspace/Feishu-MCP"),
        ]
    )
    return candidates


def resolve_feishu_mcp_root() -> Path | None:
    for candidate in candidate_feishu_mcp_roots():
        if candidate.exists() and (candidate / "src" / "services" / "feishuApiService.ts").exists():
            return candidate
    return None


def can_auto_publish(url: str) -> bool:
    return extract_wiki_token(url) is not None or extract_doc_token(url) is not None


def _run_node_bridge(script_name: str, args: list[str], *, timeout: float | None = None) -> subprocess.CompletedProcess[str]:
    node_binary = shutil.which("node")
    if node_binary is None:
        raise RuntimeError("node is required for Feishu publishing")

    feishu_root = resolve_feishu_mcp_root()
    if feishu_root is None:
        raise RuntimeError("Feishu-MCP root not found")

    bridge_path = Path(__file__).with_name(script_name)
    cmd = [node_binary, "--import", "tsx", str(bridge_path), "--feishu-root", str(feishu_root), *args]
    env = os.environ.copy()
    env.setdefault("NODE_ENV", "cli")
    return subprocess.run(
        cmd,
        cwd=feishu_root,
        env=env,
        text=True,
        capture_output=True,
        check=False,
        timeout=timeout,
    )


def check_local_auth(source_doc_url: str, open_browser: bool = False) -> dict:
    for attempt in range(3):
        try:
            return _check_local_auth_once(source_doc_url, open_browser)
        except (RuntimeError, subprocess.TimeoutExpired) as exc:
            transient = isinstance(exc, subprocess.TimeoutExpired) or re.search(
                r"status code (?:429|5\d\d)\b|ECONNRESET|ETIMEDOUT|ECONNABORTED|EAI_AGAIN|socket hang up",
                str(exc), re.IGNORECASE,
            )
            if not transient or attempt == 2:
                raise
            delay = 5 * (2 ** attempt)
            print(f"Feishu access check transient failure; retrying in {delay}s ({attempt + 1}/2).", flush=True)
            time.sleep(delay)
    raise RuntimeError("Feishu access check retries exhausted")


def _check_local_auth_once(source_doc_url: str, open_browser: bool = False) -> dict:
    if not can_auto_publish(source_doc_url):
        return {"status": "skipped", "reason": "auth preflight currently supports wiki/docx anchor URLs only"}

    bridge_args = ["--source-doc-url", source_doc_url]
    if open_browser:
        bridge_args.extend(["--open-browser", "1"])
    completed = _run_node_bridge("feishu_local_auth.ts", bridge_args, timeout=90)

    stdout = (completed.stdout or "").strip()
    stderr = (completed.stderr or "").strip()
    raw = stdout or stderr
    try:
        result = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError(stderr or stdout or f"auth bridge failed: {exc}") from exc

    if completed.returncode != 0:
        message = result.get("message") or result.get("reason") or stderr or stdout or "Feishu auth check failed"
        raise RuntimeError(message)

    return result


def build_publish_plan(manifest: RunManifest, payload_path: Path) -> dict:
    notes = [
        "Use Feishu MCP to locate the parent folder from source_doc_url.",
        "Create a new sibling document with target_title.",
        "Upload images for blocks containing source_path before binding image blocks.",
    ]
    if extract_wiki_token(manifest.request.feishu_doc_url):
        notes = [
            "Auto-publish is supported for wiki anchor URLs through the local Feishu-MCP bridge.",
            "The bridge appends a dated section to the wiki node's underlying document.",
            "Images from source_path will be uploaded and bound automatically.",
        ]
    elif extract_doc_token(manifest.request.feishu_doc_url):
        notes = [
            "Auto-publish is supported for docx/docs anchor URLs through the local Feishu-MCP bridge.",
            "The bridge appends a dated section to the existing document.",
            "Images from source_path will be uploaded and bound automatically.",
        ]
    return {
        "source_doc_url": manifest.request.feishu_doc_url,
        "source_doc_token": extract_doc_token(manifest.request.feishu_doc_url),
        "source_wiki_token": extract_wiki_token(manifest.request.feishu_doc_url),
        "target_title": manifest.title,
        "payload_path": str(payload_path),
        "notes": notes,
    }


def save_publish_plan(plan: dict, path: Path) -> None:
    path.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")


def _extract_bridge_error_detail(stderr: str, stdout: str, returncode: int) -> str:
    for raw in (stderr, stdout):
        candidate = raw.strip()
        if not candidate:
            continue
        for line in reversed(candidate.splitlines()):
            line = line.strip()
            if not line:
                continue
            try:
                payload = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(payload, dict):
                message = payload.get("message") or payload.get("err")
                code = payload.get("code")
                status = payload.get("status")
                parts = [str(message)] if message else []
                if code is not None:
                    parts.append(f"code={code}")
                if status is not None:
                    parts.append(f"status={status}")
                if parts:
                    return " | ".join(parts)
                return json.dumps(payload, ensure_ascii=False)
        return candidate
    return f"bridge exited with code {returncode}"


def publish_via_local_bridge(manifest: RunManifest, payload_path: Path, output_dir: Path) -> dict:
    if os.getenv("ARXIV_DAILY_SKIP_FEISHU_PUBLISH", "").strip().lower() in {"1", "true", "yes"}:
        return {"status": "skipped", "reason": "ARXIV_DAILY_SKIP_FEISHU_PUBLISH is enabled"}

    if not can_auto_publish(manifest.request.feishu_doc_url):
        return {"status": "skipped", "reason": "auto publish currently supports wiki/docx anchor URLs only"}

    result_path = output_dir / "feishu_publish_result.json"
    completed = _run_node_bridge(
        "feishu_local_publish.ts",
        [
        "--payload",
        str(payload_path),
        "--source-doc-url",
        manifest.request.feishu_doc_url,
        "--title",
        manifest.title,
        "--result-path",
        str(result_path),
        "--list-only",
        "1" if manifest.request.list_only else "0",
        ],
    )

    if completed.returncode != 0:
        stderr = (completed.stderr or "").strip()
        stdout = (completed.stdout or "").strip()
        detail = _extract_bridge_error_detail(stderr, stdout, completed.returncode)
        raise RuntimeError(f"Feishu publish failed: {detail}")

    if not result_path.exists():
        raise RuntimeError("Feishu publish finished without a result file")

    result = json.loads(result_path.read_text(encoding="utf-8"))
    result["bridge_stdout"] = (completed.stdout or "").strip()
    return result
