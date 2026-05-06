from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

import requests

from config_loader import load_runtime_env
from models import AnalysisSection, PaperAnalysis, PaperRecord


DEFAULT_MODEL = "deepseek-v4-pro"
DEFAULT_BASE_URL = "https://api.deepseek.com"
DEFAULT_ANALYSIS_TIMEOUT_SECONDS = 90
DEFAULT_OVERVIEW_TIMEOUT_SECONDS = 60


def build_messages(paper: PaperRecord, prompt_text: str) -> list[dict[str, str]]:
    body = paper.full_text or paper.abstract
    body = body[:24000]
    user_prompt = (
        f"{prompt_text}\n\n"
        f"论文标题：{paper.title}\n"
        f"作者：{', '.join(paper.authors)}\n"
        f"发布日期：{paper.published_date}\n"
        f"arXiv ID：{paper.arxiv_id}\n"
        f"摘要：{paper.abstract}\n\n"
        f"正文节选：\n{body}\n\n"
        "请输出严格 JSON。"
    )
    return [
        {"role": "system", "content": "你是一位严谨的学术论文分析助手，只输出 JSON。"},
        {"role": "user", "content": user_prompt},
    ]


def analyze_paper(
    paper: PaperRecord,
    api_key: str,
    base_url: str,
    model: str,
    prompt_text: str,
) -> PaperAnalysis:
    timeout_seconds = _load_timeout_seconds("DEEPSEEK_TIMEOUT_SECONDS", DEFAULT_ANALYSIS_TIMEOUT_SECONDS)
    payload = {
        "model": model,
        "temperature": 0.2,
        "messages": build_messages(paper, prompt_text),
    }
    response = requests.post(
        f"{base_url.rstrip('/')}/chat/completions",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        json=payload,
        timeout=(30, timeout_seconds),
    )
    response.raise_for_status()
    content = response.json()["choices"][0]["message"]["content"]
    try:
        parsed = _parse_analysis_json(content)
        return _coerce_analysis(parsed, paper)
    except Exception:
        return PaperAnalysis(
            paper_intro=paper.abstract,
            image_caption=paper.image_caption,
            sections=[AnalysisSection(title="AI 分析", type="paragraph", content=content.strip())],
        )


def build_run_overview(papers: list[PaperRecord], api_key: str, base_url: str, model: str) -> str:
    if not papers:
        return "🤖 运行概览：本次分析未找到符合主题与日期条件的论文。"

    timeout_seconds = _load_timeout_seconds("DEEPSEEK_OVERVIEW_TIMEOUT_SECONDS", DEFAULT_OVERVIEW_TIMEOUT_SECONDS)
    lines = []
    for paper in papers[:20]:
        lines.append(f"- {paper.title}（{paper.published_date}，相关性 {paper.score:.2f}）")
    prompt = (
        "请根据以下论文列表生成一段中文运行概览，长度 1 到 2 句。"
        "需要说明本次分析覆盖了多少篇论文、研究主题的大致方向以及输出内容由 AI 自动生成。"
        "只输出纯文本。\n\n"
        + "\n".join(lines)
    )
    payload = {
        "model": model,
        "temperature": 0.2,
        "messages": [
            {"role": "system", "content": "你是一位学术综述助手。"},
            {"role": "user", "content": prompt},
        ],
    }
    try:
        response = requests.post(
            f"{base_url.rstrip('/')}/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=(30, timeout_seconds),
        )
        response.raise_for_status()
        content = response.json()["choices"][0]["message"]["content"].strip()
        return content
    except Exception:
        return f"🤖 运行概览：本次分析共处理 {len(papers)} 篇论文，内容围绕主题检索、PDF 解析、DeepSeek 分析与飞书报告渲染自动生成。"


def load_prompt(prompt_path: Path) -> str:
    return prompt_path.read_text(encoding="utf-8")


def load_deepseek_config() -> tuple[str, str, str]:
    load_runtime_env()
    api_key = os.getenv("DEEPSEEK_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("DEEPSEEK_API_KEY is not set")
    return api_key, os.getenv("DEEPSEEK_BASE_URL", DEFAULT_BASE_URL), os.getenv("DEEPSEEK_MODEL", DEFAULT_MODEL)


def _load_timeout_seconds(env_name: str, default: int) -> int:
    raw = (os.getenv(env_name) or "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise RuntimeError(f"{env_name} must be an integer") from exc
    if value <= 0:
        raise RuntimeError(f"{env_name} must be positive")
    return value


def _parse_analysis_json(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    cleaned = re.sub(r"^```json\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"^```\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if match:
            return json.loads(match.group(0))
        raise


def _coerce_analysis(payload: dict[str, Any], paper: PaperRecord) -> PaperAnalysis:
    intro = str(payload.get("paper_intro") or payload.get("overview") or paper.abstract).strip()
    image_caption = payload.get("image_caption")
    sections: list[AnalysisSection] = []
    raw_sections = payload.get("sections") or []
    for section in raw_sections:
        title = str(section.get("title") or "AI 分析").strip()
        section_type = str(section.get("type") or "paragraph").strip()
        if section_type == "bullet_list":
            items = [str(item).strip() for item in section.get("items", []) if str(item).strip()]
            if not items:
                continue
            sections.append(AnalysisSection(title=title, type="bullet_list", items=items))
            continue
        content = str(section.get("content") or "").strip()
        if content:
            sections.append(AnalysisSection(title=title, type="paragraph", content=content))

    if not sections:
        sections.append(AnalysisSection(title="AI 分析", type="paragraph", content=intro))
    return PaperAnalysis(paper_intro=intro, image_caption=image_caption, sections=sections)
