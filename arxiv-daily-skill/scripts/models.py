from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class RunRequest:
    feishu_doc_url: str
    topic_raw: str | None
    date: str | None
    last_n_days: int | None
    max_papers: int | None
    categories: list[str]
    default_keywords: list[str]
    output_root: str
    auto_open_auth_browser: bool = True
    include_processed: bool = False
    skip_zotero: bool = False
    list_only: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TopicSpec:
    raw: str | None
    keywords: list[str]
    slug: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DateRange:
    start: str
    end: str
    mode: str

    def compact_title(self) -> str:
        return self.end

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AnalysisSection:
    title: str
    type: str
    content: str | None = None
    items: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PaperAnalysis:
    paper_intro: str
    image_caption: str | None = None
    sections: list[AnalysisSection] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "paper_intro": self.paper_intro,
            "image_caption": self.image_caption,
            "sections": [section.to_dict() for section in self.sections],
        }


@dataclass
class PaperRecord:
    arxiv_id: str
    title: str
    authors: list[str]
    abstract: str
    categories: list[str]
    published_date: str
    score: float
    pdf_path: str | None = None
    full_text: str | None = None
    image_type: str = "none"
    image_path: str | None = None
    image_caption: str | None = None
    result_image_type: str = "none"
    result_image_path: str | None = None
    result_image_caption: str | None = None
    zotero_item_key: str | None = None
    zotero_attachment_key: str | None = None
    analysis: PaperAnalysis | None = None
    status: dict[str, Any] = field(
        default_factory=lambda: {
            "pdf": "pending",
            "assets": "pending",
            "zotero": "pending",
            "analysis": "pending",
            "feishu": "pending",
        }
    )
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        if self.analysis is not None:
            data["analysis"] = self.analysis.to_dict()
        return data


@dataclass
class RunManifest:
    run_id: str
    title: str
    request: RunRequest
    topic: TopicSpec
    date_range: DateRange
    papers: list[PaperRecord] = field(default_factory=list)
    stats: dict[str, Any] = field(default_factory=dict)
    feishu: dict[str, Any] = field(default_factory=dict)
    zotero: dict[str, Any] = field(default_factory=dict)
    outputs: dict[str, Any] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    status: str = "initialized"

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "title": self.title,
            "request": self.request.to_dict(),
            "topic": self.topic.to_dict(),
            "date_range": self.date_range.to_dict(),
            "papers": [paper.to_dict() for paper in self.papers],
            "stats": self.stats,
            "feishu": self.feishu,
            "zotero": self.zotero,
            "outputs": self.outputs,
            "errors": self.errors,
            "status": self.status,
        }
