from __future__ import annotations

import json
from collections import OrderedDict
from pathlib import Path

from models import AnalysisSection, PaperRecord, RunManifest


def build_report_title(manifest: RunManifest) -> str:
    return manifest.title


def group_papers_by_date(papers: list[PaperRecord]) -> OrderedDict[str, list[PaperRecord]]:
    grouped: OrderedDict[str, list[PaperRecord]] = OrderedDict()
    dates = sorted({paper.published_date for paper in papers}, reverse=True)
    for date in dates:
        day_papers = [paper for paper in papers if paper.published_date == date]
        day_papers.sort(key=lambda paper: (-paper.score, paper.title.lower()))
        grouped[date] = day_papers
    return grouped


def render_markdown(manifest: RunManifest) -> str:
    if manifest.request.list_only:
        return _render_list_only_markdown(manifest)

    lines = [
        f"# {build_report_title(manifest)}",
        "",
        "## 运行概览",
        "",
        manifest.stats.get("run_overview", ""),
        "",
        "## 论文清单",
        "",
    ]
    for paper in manifest.papers:
        date_prefix = f"{paper.published_date} · " if manifest.date_range.mode != "today_visible" else ""
        lines.append(f"- {date_prefix}[{paper.title}](https://arxiv.org/abs/{paper.arxiv_id})")

    lines.extend(["", "## 逐篇分析", ""])
    counter = 1
    for date, papers in group_papers_by_date(manifest.papers).items():
        lines.extend([f"### {date}", ""])
        for paper in papers:
            lines.extend([f"#### {counter}. {paper.title}", "", paper.analysis.paper_intro if paper.analysis else paper.abstract, ""])
            lines.extend(_render_markdown_images(paper))
            for section in paper.analysis.sections if paper.analysis else []:
                lines.extend(_render_markdown_section(section))
            lines.append("")
            counter += 1
    return "\n".join(lines).strip() + "\n"


def render_feishu_payload(manifest: RunManifest) -> dict:
    if manifest.request.list_only:
        return _render_list_only_feishu_payload(manifest)

    content: list[dict] = [
        {
            "tag": "header",
            "style": "title_1",
            "text": {"content": "📚 学术研究文献综述与 AI 分析报告", "link": None},
        },
        {"tag": "divider"},
        {
            "tag": "callout",
            "style": "info",
            "text": {"content": manifest.stats.get("run_overview", ""), "link": None},
        },
        {
            "tag": "heading",
            "style": "heading_2",
            "text": {"content": "📋 论文清单", "link": None},
        },
        {"tag": "bullet_list", "items": [_paper_list_item(paper) for paper in manifest.papers]},
        {"tag": "divider"},
        {
            "tag": "heading",
            "style": "heading_2",
            "text": {"content": "🔍 逐篇分析", "link": None},
        },
    ]

    counter = 1
    for date, papers in group_papers_by_date(manifest.papers).items():
        content.append(
            {
                "tag": "heading",
                "style": "heading_2",
                "text": {"content": date, "link": None},
            }
        )
        for paper in papers:
            content.extend(_render_paper_blocks(counter, paper))
            counter += 1

    return {"title": build_report_title(manifest), "content": content}


def _render_list_only_markdown(manifest: RunManifest) -> str:
    lines = [
        f"# {build_report_title(manifest)}",
        "",
        "## 论文清单",
        "",
    ]
    for paper in manifest.papers:
        lines.append(f"- [{paper.title}](https://arxiv.org/abs/{paper.arxiv_id})")
    return "\n".join(lines).strip() + "\n"


def _render_list_only_feishu_payload(manifest: RunManifest) -> dict:
    content: list[dict] = [
        {
            "tag": "header",
            "style": "title_1",
            "text": {"content": "📚 arXiv 论文清单", "link": None},
        },
        {"tag": "divider"},
        {
            "tag": "heading",
            "style": "heading_2",
            "text": {"content": "📋 论文清单", "link": None},
        },
        {"tag": "bullet_list", "items": [
            _paper_list_item(paper, include_date=manifest.date_range.mode != "today_visible")
            for paper in manifest.papers
        ]},
    ]
    return {"title": build_report_title(manifest), "content": content}


def save_rendered_outputs(manifest: RunManifest, output_dir: Path) -> dict[str, str]:
    output_dir.mkdir(parents=True, exist_ok=True)
    markdown_path = output_dir / "report.md"
    payload_path = output_dir / "feishu_payload.json"
    markdown_path.write_text(render_markdown(manifest), encoding="utf-8")
    payload_path.write_text(json.dumps(render_feishu_payload(manifest), ensure_ascii=False, indent=2), encoding="utf-8")
    return {"report_markdown": str(markdown_path), "feishu_payload": str(payload_path)}


def _paper_list_item(paper: PaperRecord, *, include_date: bool = False) -> dict:
    return {
        "tag": "list_item",
        "children": [
            {
                "tag": "text",
                "text": {
                    "content": f"{paper.published_date} · {paper.title}" if include_date else paper.title,
                    "link": {"url": f"https://arxiv.org/abs/{paper.arxiv_id}"},
                },
            }
        ],
    }


def _render_paper_blocks(counter: int, paper: PaperRecord) -> list[dict]:
    blocks: list[dict] = [
        {
            "tag": "heading",
            "style": "heading_3",
            "text": {"content": f"{counter}. {paper.title}", "link": None},
        },
        {
            "tag": "text",
            "text": {
                "content": f"【总体介绍】\n{paper.analysis.paper_intro if paper.analysis else paper.abstract}",
                "link": None,
            },
        },
    ]
    blocks.extend(_render_image_blocks(paper))
    for section in paper.analysis.sections if paper.analysis else []:
        blocks.append(
            {
                "tag": "heading",
                "style": "heading_4",
                "text": {"content": section.title, "link": None},
            }
        )
        if section.type == "bullet_list":
            blocks.append(
                {
                    "tag": "bullet_list",
                    "items": [
                        {
                            "tag": "list_item",
                            "children": [{"tag": "text", "text": {"content": item, "link": None}}],
                        }
                        for item in section.items
                    ],
                }
            )
        else:
            blocks.append({"tag": "text", "text": {"content": section.content or "", "link": None}})
    blocks.append({"tag": "divider"})
    return blocks


def _render_markdown_section(section: AnalysisSection) -> list[str]:
    lines = [f"##### {section.title}", ""]
    if section.type == "bullet_list":
        for item in section.items:
            lines.append(f"- {item}")
    else:
        lines.append(section.content or "")
    lines.append("")
    return lines


def _render_markdown_images(paper: PaperRecord) -> list[str]:
    lines: list[str] = []
    if paper.image_path:
        lines.extend([f"![{paper.title}]({paper.image_path})", ""])
        caption = paper.analysis.image_caption if paper.analysis and paper.analysis.image_caption else paper.image_caption
        if caption:
            lines.extend([caption, ""])
    if paper.result_image_path:
        lines.extend([f"![{paper.title} results]({paper.result_image_path})", ""])
        if paper.result_image_caption:
            lines.extend([paper.result_image_caption, ""])
    return lines


def _render_image_blocks(paper: PaperRecord) -> list[dict]:
    blocks: list[dict] = []
    if paper.image_path:
        blocks.append(
            {
                "tag": "image",
                "source_path": paper.image_path,
                "width": 600,
                "height": 350,
                "align": "center",
                "caption": {
                    "content": (paper.analysis.image_caption if paper.analysis and paper.analysis.image_caption else paper.image_caption) or "",
                    "link": None,
                },
            }
        )
    if paper.result_image_path:
        blocks.append(
            {
                "tag": "image",
                "source_path": paper.result_image_path,
                "width": 600,
                "height": 350,
                "align": "center",
                "caption": {
                    "content": paper.result_image_caption or "",
                    "link": None,
                },
            }
        )
    return blocks
