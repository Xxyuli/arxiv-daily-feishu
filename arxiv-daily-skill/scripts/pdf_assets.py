from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import requests

from models import PaperRecord

MIN_MAIN_FIGURE_SCORE = 5.5
MIN_RESULT_FIGURE_SCORE = 5.0


def download_pdf(arxiv_id: str, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = out_dir / f"{arxiv_id}.pdf"
    if pdf_path.exists():
        return pdf_path
    clean_id = re.sub(r"v\d+$", "", arxiv_id)
    response = requests.get(f"https://arxiv.org/pdf/{clean_id}.pdf", timeout=120)
    response.raise_for_status()
    pdf_path.write_bytes(response.content)
    return pdf_path


def extract_full_text(pdf_path: Path, max_pages: int = 10) -> str:
    fitz = _load_fitz()
    with fitz.open(pdf_path) as document:
        chunks: list[str] = []
        for page_index in range(min(max_pages, document.page_count)):
            chunks.append(document[page_index].get_text())
    return "\n".join(chunks).strip()


def extract_image_candidates(pdf_path: Path, out_dir: Path, max_pages: int = 8) -> list[dict[str, Any]]:
    fitz = _load_fitz()
    out_dir.mkdir(parents=True, exist_ok=True)
    candidates: list[dict[str, Any]] = []
    with fitz.open(pdf_path) as document:
        for page_index in range(min(max_pages, document.page_count)):
            page = document[page_index]
            page_text = page.get_text()
            page_images = page.get_images(full=True)
            seen_xrefs: set[int] = set()
            text_blocks = _extract_text_blocks(page)

            for image_index, image_info in enumerate(page_images[:6]):
                xref = image_info[0]
                if xref in seen_xrefs:
                    continue
                seen_xrefs.add(xref)
                image_rect = _extract_image_rect(page, xref)
                if image_rect is None:
                    continue
                area = max((image_rect.x1 - image_rect.x0) * (image_rect.y1 - image_rect.y0), 1.0)
                if area < 12000:
                    continue
                extracted = document.extract_image(xref)
                image_bytes = extracted["image"]
                extension = extracted.get("ext", "png")
                image_path = out_dir / f"{pdf_path.stem}_p{page_index + 1}_{image_index + 1}.{extension}"
                image_path.write_bytes(image_bytes)
                caption = _find_nearest_caption(text_blocks, image_rect)
                candidate = {
                    "path": str(image_path),
                    "page": page_index + 1,
                    "order": image_index + 1,
                    "caption": caption,
                    "bbox": [image_rect.x0, image_rect.y0, image_rect.x1, image_rect.y1],
                    "area": area,
                    "page_text": page_text,
                }
                candidate["type"], candidate["score"] = _score_candidate(candidate)
                candidates.append(
                    candidate
                )
    return candidates


def choose_best_images(candidates: list[dict[str, Any]]) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    if not candidates:
        return None, None
    main_candidates = [
        item
        for item in candidates
        if item["type"] == "main_figure" and item["score"] >= MIN_MAIN_FIGURE_SCORE
    ]
    result_candidates = [
        item
        for item in candidates
        if item["type"] == "key_result" and item["score"] >= MIN_RESULT_FIGURE_SCORE
    ]

    main_figure = _pick_best(main_candidates)
    if main_figure is None:
        return None, None
    result_figure = _pick_best(
        [
            item
            for item in result_candidates
            if item["path"] != main_figure["path"]
        ]
    )
    return main_figure, result_figure


def enrich_paper_assets(paper: PaperRecord, work_dir: Path) -> PaperRecord:
    paper_dir = work_dir / paper.arxiv_id.replace("/", "_")
    pdf_path = download_pdf(paper.arxiv_id, paper_dir)
    paper.pdf_path = str(pdf_path)
    paper.status["pdf"] = "ok"

    try:
        paper.full_text = extract_full_text(pdf_path)
        candidates = extract_image_candidates(pdf_path, paper_dir / "images")
        main_figure, result_figure = choose_best_images(candidates)
        if main_figure:
            paper.image_type = main_figure["type"]
            paper.image_path = main_figure["path"]
            paper.image_caption = main_figure["caption"]
        else:
            paper.image_type = "none"
        if result_figure:
            paper.result_image_type = result_figure["type"]
            paper.result_image_path = result_figure["path"]
            paper.result_image_caption = result_figure["caption"]
        else:
            paper.result_image_type = "none"
        if main_figure:
            paper.status["assets"] = "ok"
        else:
            paper.image_type = "none"
            paper.result_image_type = "none"
            paper.result_image_path = None
            paper.result_image_caption = None
            paper.status["assets"] = "no_image"
    except Exception as exc:
        paper.status["assets"] = "failed"
        paper.errors.append(f"asset extraction failed: {exc}")

    return paper


def _extract_caption(page_text: str) -> str | None:
    patterns = [
        r"(Figure\s+\d+[:.\-]\s*[^\n]{1,200})",
        r"(Fig\.\s*\d+[:.\-]\s*[^\n]{1,200})",
        r"(Table\s+\d+[:.\-]\s*[^\n]{1,200})",
    ]
    for pattern in patterns:
        match = re.search(pattern, page_text, re.IGNORECASE)
        if match:
            return " ".join(match.group(1).split())
    return None


def _score_candidate(candidate: dict[str, Any]) -> tuple[str, float]:
    caption_text = _normalize_text(candidate.get("caption") or "")
    page_text = _normalize_text(candidate.get("page_text") or "")
    page_number = int(candidate.get("page") or 0)
    order = int(candidate.get("order") or 0)
    area = float(candidate.get("area") or 1.0)

    main_keywords = (
        "architecture",
        "framework",
        "pipeline",
        "overview",
        "method",
        "approach",
        "system",
        "design",
        "module",
        "network",
        "workflow",
        "algorithm",
        "controller",
        "inference",
    )
    result_keywords = (
        "result",
        "results",
        "comparison",
        "ablation",
        "benchmark",
        "performance",
        "accuracy",
        "success rate",
        "evaluation",
    )
    penalty_keywords = (
        "qualitative",
        "visualization",
        "failure case",
        "example",
        "examples",
        "dataset",
        "setup",
        "scene",
        "demonstration",
    )

    main_score = _keyword_score(caption_text, main_keywords, 3.0) + _keyword_score(page_text, main_keywords, 0.05)
    result_score = _keyword_score(caption_text, result_keywords, 3.0) + _keyword_score(page_text, result_keywords, 0.05)

    if re.search(r"\b(fig(?:ure)?\.?\s*1)\b", caption_text):
        main_score += 2.0
    if re.search(r"\b(fig(?:ure)?\.?\s*[12])\b", caption_text):
        main_score += 1.0
    if "table" in caption_text:
        result_score += 2.0
    if "figure" in caption_text or "fig." in caption_text:
        main_score += 0.5

    if page_number <= 3:
        main_score += 1.0
    elif page_number <= 5:
        main_score += 0.5
    if page_number >= 4:
        result_score += 0.5

    if order == 1:
        main_score += 0.3
    if area > 120000:
        main_score += 0.8
        result_score += 0.6
    elif area > 60000:
        main_score += 0.4
        result_score += 0.3

    penalty = _keyword_score(caption_text, penalty_keywords, 2.0)
    if penalty:
        main_score -= penalty * 1.5
        result_score -= penalty

    if _is_noisy_caption(caption_text):
        main_score -= 6.0
        result_score -= 4.0

    if not caption_text:
        return "fallback", 0.0
    if result_score >= main_score and result_score >= 4.0:
        return "key_result", round(result_score, 4)
    if main_score >= 4.5:
        return "main_figure", round(main_score, 4)
    return "fallback", round(max(main_score, result_score, 0.0), 4)


def _keyword_score(text: str, keywords: tuple[str, ...], weight: float) -> float:
    return sum(weight for keyword in keywords if keyword in text)


def _pick_best(candidates: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not candidates:
        return None
    return sorted(
        candidates,
        key=lambda item: (
            item["score"],
            -item["page"],
            -item["area"],
            -item["order"],
        ),
        reverse=True,
    )[0]


def _extract_text_blocks(page) -> list[dict[str, Any]]:
    raw = page.get_text("dict")
    blocks: list[dict[str, Any]] = []
    for block in raw.get("blocks", []):
        if block.get("type") != 0:
            continue
        lines = []
        for line in block.get("lines", []):
            for span in line.get("spans", []):
                text = (span.get("text") or "").strip()
                if text:
                    lines.append(text)
        content = " ".join(lines).strip()
        if not content:
            continue
        blocks.append({"text": content, "bbox": block.get("bbox")})
    return blocks


def _extract_image_rect(page, xref):
    rects = page.get_image_rects(xref)
    if not rects:
        return None
    return rects[0]


def _find_nearest_caption(text_blocks: list[dict[str, Any]], image_rect) -> str | None:
    best: tuple[float, str] | None = None
    for block in text_blocks:
        text = block.get("text") or ""
        bbox = block.get("bbox")
        if not bbox:
            continue
        if not _looks_like_caption(text):
            continue
        distance = _caption_distance(image_rect, bbox)
        if distance > 220:
            continue
        if best is None or distance < best[0]:
            best = (distance, " ".join(text.split()))
    return best[1] if best else None


def _looks_like_caption(text: str) -> bool:
    normalized = " ".join(text.split())
    if len(normalized) > 220:
        return False
    if len(normalized.split()) > 32:
        return False
    return bool(re.search(r"^\s*(fig(?:ure)?\.?\s*\d+[a-z]?|table\s*\d+[a-z]?)", normalized, flags=re.IGNORECASE))


def _caption_distance(image_rect, bbox: list[float]) -> float:
    block_top = bbox[1]
    block_bottom = bbox[3]
    if block_top >= image_rect.y1:
        return block_top - image_rect.y1
    if block_bottom <= image_rect.y0:
        return image_rect.y0 - block_bottom
    return 0.0


def _normalize_text(text: str) -> str:
    normalized = (
        text.lower()
        .replace("-", " ")
        .replace("ﬁ", "fi")
        .replace("ﬂ", "fl")
    )
    return re.sub(r"\s+", " ", normalized).strip()


def _is_noisy_caption(caption_text: str) -> bool:
    if not caption_text:
        return True
    if caption_text.count("fig.") + caption_text.count("figure") >= 2:
        return True
    if any(token in caption_text for token in (" fig. 1a", " fig. 1b", " fig. 1c", " fig. 2a", " fig. 2b")):
        return True
    if caption_text.count(";") >= 2:
        return True
    return False


def _load_fitz():
    try:
        import fitz  # type: ignore
    except ImportError as exc:
        raise RuntimeError("PyMuPDF is required for PDF asset extraction") from exc
    return fitz
