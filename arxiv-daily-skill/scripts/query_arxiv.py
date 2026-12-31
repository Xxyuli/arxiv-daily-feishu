from __future__ import annotations

import os
import re
import time
from collections import OrderedDict
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from http.client import IncompleteRead, RemoteDisconnected
from io import BytesIO

import feedparser
import requests
from requests import Response, Session

from models import DateRange, PaperRecord, RunRequest, TopicSpec


ARXIV_API_URL = "https://export.arxiv.org/api/query"
ARXIV_RSS_URL_TEMPLATE = "https://export.arxiv.org/rss/{category}"
ARXIV_MIN_INTERVAL_SECONDS = 5.0
ARXIV_MAX_ATTEMPTS = 4
ARXIV_TIMEOUT_SECONDS = 60
PAGE_SIZE = 100


def normalize_topic(topic_raw: str | None, default_keywords: list[str]) -> TopicSpec:
    raw = (topic_raw or "").strip() or None
    if raw is None:
        keywords = list(OrderedDict.fromkeys(default_keywords))
        slug_source = "-".join(keywords)
        return TopicSpec(raw=None, keywords=keywords, slug=_slugify(slug_source))

    if "," in raw:
        parts = [part.strip() for part in raw.split(",") if part.strip()]
        keywords = list(OrderedDict.fromkeys(parts))
    else:
        keywords = [raw]

    return TopicSpec(raw=raw, keywords=keywords, slug=_slugify(raw))


def resolve_date_range(date: str | None, last_n_days: int | None, now: datetime) -> DateRange:
    if date and last_n_days:
        raise ValueError("date and last_n_days are mutually exclusive")
    if date:
        parsed = datetime.strptime(date, "%Y-%m-%d").date()
        return DateRange(start=parsed.isoformat(), end=parsed.isoformat(), mode="single_day")
    if last_n_days:
        if last_n_days <= 0:
            raise ValueError("last_n_days must be positive")
        end = now.date()
        start = end - timedelta(days=last_n_days - 1)
        return DateRange(start=start.isoformat(), end=end.isoformat(), mode="last_n_days")
    today = now.date().isoformat()
    return DateRange(start=today, end=today, mode="today_visible")


def fetch_today_visible_candidates(categories: list[str]) -> list[dict]:
    candidates: list[dict] = []
    with requests.Session() as session:
        for index, category in enumerate(dict.fromkeys(categories)):
            if index:
                time.sleep(ARXIV_MIN_INTERVAL_SECONDS)
            entries = _fetch_rss_entries(session, category)
            print(f"arXiv RSS {category}: {len(entries)} entries", flush=True)
            candidates.extend({"category": category, "entry": entry} for entry in entries)
    return candidates


def _fetch_rss_entries(session: Session, category: str) -> list[dict]:
    url = ARXIV_RSS_URL_TEMPLATE.format(category=category)
    headers = _build_request_headers("application/rss+xml, application/xml")
    for attempt in range(1, ARXIV_MAX_ATTEMPTS + 1):
        delay = ARXIV_MIN_INTERVAL_SECONDS * attempt
        try:
            response = session.get(url, headers=headers, timeout=ARXIV_TIMEOUT_SECONDS)
        except (requests.RequestException, RemoteDisconnected, IncompleteRead) as exc:
            reason = type(exc).__name__
        else:
            if response.status_code == 429 or 500 <= response.status_code < 600:
                reason = f"HTTP {response.status_code}"
                delay = _compute_retry_delay(response, attempt)
            else:
                response.raise_for_status()
                # feedparser can return partial entries even when the XML is truncated.
                feed = feedparser.parse(BytesIO(response.content))
                if feed.get("version", "").startswith("rss") and feed.feed and not feed.bozo:
                    return feed.entries
                reason = "invalid or incomplete RSS"

        if attempt == ARXIV_MAX_ATTEMPTS:
            raise RuntimeError(f"arXiv RSS {category} failed after {attempt} attempts: {reason}")
        print(f"arXiv RSS {category} attempt {attempt} failed ({reason}), retrying in {delay:g}s", flush=True)
        time.sleep(delay)


def fetch_candidates(categories: list[str], date_range: DateRange) -> list[dict]:
    start_boundary = datetime.strptime(date_range.start, "%Y-%m-%d").date()
    end_boundary = datetime.strptime(date_range.end, "%Y-%m-%d").date()
    candidates: list[dict] = []
    session = requests.Session()
    last_request_at: float | None = None
    category_query = _build_category_query(categories)
    date_query = f"submittedDate:[{start_boundary:%Y%m%d}0000 TO {end_boundary:%Y%m%d}2359]"
    seen_ids: set[str] = set()

    start = 0
    while True:
        params = {
            "search_query": f"({category_query}) AND {date_query}",
            "sortBy": "submittedDate",
            "sortOrder": "descending",
            "start": start,
            "max_results": PAGE_SIZE,
        }
        response, last_request_at = _request_feed_page(session, params, last_request_at)
        feed = feedparser.parse(response.text)
        if feed.version != "atom10" or feed.get("bozo"):
            raise RuntimeError("arXiv history response is not a valid Atom feed")
        total = int(feed.feed["opensearch_totalresults"])
        if int(feed.feed["opensearch_startindex"]) != start:
            raise RuntimeError("arXiv history returned the wrong page; refusing an incomplete backfill")
        entries = list(feed.entries)
        if not entries:
            if start < total:
                raise RuntimeError("arXiv history ended before all results were received")
            break

        for entry in entries:
            arxiv_id = _extract_arxiv_id(entry)
            if arxiv_id in seen_ids:
                raise RuntimeError("arXiv history repeated a paper across pages; retry the query")
            seen_ids.add(arxiv_id)
            published = _extract_published_date(entry)
            if not (start_boundary <= published <= end_boundary):
                continue
            candidates.append(
                {
                    "category": "combined",
                    "entry": entry,
                }
            )

        start += len(entries)
        print(f"arXiv history {date_range.start}..{date_range.end}: {start}/{total} records fetched", flush=True)
        if start >= total:
            break

    return candidates


def _request_feed_page(
    session: Session,
    params: dict[str, str | int],
    last_request_at: float | None,
    *,
    sleep_fn=time.sleep,
    time_fn=time.monotonic,
    max_attempts: int = ARXIV_MAX_ATTEMPTS,
) -> tuple[Response, float]:
    headers = _build_request_headers()
    current_last_request_at = last_request_at

    for attempt in range(1, max_attempts + 1):
        _sleep_for_rate_limit(current_last_request_at, sleep_fn=sleep_fn, time_fn=time_fn)
        response: Response | None = None
        try:
            response = session.get(
                ARXIV_API_URL,
                params=params,
                headers=headers,
                timeout=ARXIV_TIMEOUT_SECONDS,
            )
            current_last_request_at = time_fn()
            if response.status_code == 429 or 500 <= response.status_code < 600:
                if attempt == max_attempts:
                    response.raise_for_status()
                sleep_fn(_compute_retry_delay(response, attempt))
                continue
            response.raise_for_status()
            return response, current_last_request_at
        except requests.RequestException:
            current_last_request_at = time_fn()
            if attempt == max_attempts:
                raise
            if response is not None and response.status_code == 429:
                sleep_fn(_compute_retry_delay(response, attempt))
            else:
                sleep_fn(ARXIV_MIN_INTERVAL_SECONDS * attempt)

    raise RuntimeError("arXiv request retries exhausted")


def _build_request_headers(accept: str = "application/atom+xml") -> dict[str, str]:
    contact_email = (os.getenv("ARXIV_DAILY_CONTACT_EMAIL") or "").strip()
    user_agent = "arxiv-daily/1.0"
    if contact_email:
        user_agent = f"{user_agent} ({contact_email})"
    return {
        "User-Agent": user_agent,
        "Accept": accept,
    }


def _build_category_query(categories: list[str]) -> str:
    unique_categories = list(OrderedDict.fromkeys(categories))
    return " OR ".join(f"cat:{category}" for category in unique_categories)


def _sleep_for_rate_limit(
    last_request_at: float | None,
    *,
    sleep_fn=time.sleep,
    time_fn=time.monotonic,
) -> None:
    if last_request_at is None:
        return
    remaining = ARXIV_MIN_INTERVAL_SECONDS - (time_fn() - last_request_at)
    if remaining > 0:
        sleep_fn(remaining)


def _compute_retry_delay(response: Response, attempt: int) -> float:
    retry_after = response.headers.get("Retry-After")
    if retry_after:
        try:
            return max(float(retry_after), ARXIV_MIN_INTERVAL_SECONDS)
        except ValueError:
            pass
    if response.status_code == 429:
        return 15.0 * attempt
    return ARXIV_MIN_INTERVAL_SECONDS * attempt


def score_candidate(entry: dict, topic: TopicSpec) -> float:
    paper_entry = entry["entry"]
    title = _normalize_text(getattr(paper_entry, "title", ""))
    abstract = _normalize_text(getattr(paper_entry, "summary", ""))
    score = 0.0

    normalized_keywords = list(OrderedDict.fromkeys(_normalize_text(keyword) for keyword in topic.keywords))
    for phrase in normalized_keywords:
        if not phrase:
            continue
        if _phrase_matches(title, phrase):
            score += 3.0
        if _phrase_matches(abstract, phrase):
            score += 1.5
    return round(score, 4)


def query_papers(request: RunRequest) -> tuple[TopicSpec, DateRange, list[PaperRecord]]:
    now = datetime.now()
    topic = normalize_topic(request.topic_raw, request.default_keywords)
    date_range = resolve_date_range(request.date, request.last_n_days, now)
    if date_range.mode == "today_visible":
        candidates = fetch_today_visible_candidates(request.categories)
    else:
        # A current RSS feed cannot prove coverage of a historical date range.
        candidates = fetch_candidates(request.categories, date_range)

    dedup: dict[str, PaperRecord] = {}
    for candidate in candidates:
        entry = candidate["entry"]
        arxiv_id = _extract_arxiv_id(entry)
        score = score_candidate(candidate, topic)
        if score <= 0:
            continue
        authors = [author.name for author in getattr(entry, "authors", [])] if hasattr(entry, "authors") else []
        categories = [tag.term for tag in getattr(entry, "tags", [])] if hasattr(entry, "tags") else []
        paper = PaperRecord(
            arxiv_id=arxiv_id,
            title=" ".join((getattr(entry, "title", "") or "").split()),
            authors=authors,
            abstract=" ".join((getattr(entry, "summary", "") or "").split()),
            categories=categories,
            published_date=_extract_published_date(entry).isoformat(),
            score=score,
        )
        current = dedup.get(arxiv_id)
        if current is None or paper.score > current.score:
            dedup[arxiv_id] = paper

    papers = sorted(dedup.values(), key=lambda paper: (-paper.score, paper.published_date, paper.title.lower()))
    if request.max_papers is not None:
        papers = papers[: request.max_papers]
    return topic, date_range, papers


def _extract_published_date(entry: dict) -> datetime.date:
    for attr_name in ("published_parsed", "updated_parsed"):
        value = getattr(entry, attr_name, None)
        if value is not None:
            return datetime(*value[:6]).date()
    value = getattr(entry, "published", "") or getattr(entry, "updated", "")
    if not value:
        raise ValueError("entry is missing published/updated date")
    try:
        return datetime.strptime(value[:10], "%Y-%m-%d").date()
    except ValueError:
        return parsedate_to_datetime(value).date()


def _extract_arxiv_id(entry: dict) -> str:
    source = getattr(entry, "id", "")
    match = re.search(r"(\d{4}\.\d{4,5}(?:v\d+)?)", source)
    if match:
        return match.group(1)
    return source.rsplit("/", 1)[-1]


def _slugify(text: str) -> str:
    text = _normalize_text(text).replace(" ", "-")
    text = re.sub(r"[^a-z0-9\-]+", "-", text)
    text = re.sub(r"-{2,}", "-", text).strip("-")
    return text or "default-topic"


def _normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower().replace("-", " ")).strip()


def _extract_announce_type(entry: dict) -> str | None:
    summary = getattr(entry, "summary", "") or ""
    match = re.search(r"Announce Type:\s*([A-Za-z-]+)", summary, flags=re.IGNORECASE)
    if not match:
        return None
    return match.group(1).lower()


def _is_new_announcement(entry: dict) -> bool:
    announce_type = _extract_announce_type(entry)
    if announce_type is None:
        return True
    return announce_type in {"new", "new-cross"}


def _phrase_matches(text: str, phrase: str) -> bool:
    pattern = _build_phrase_pattern(phrase)
    return re.search(pattern, text) is not None


def _build_phrase_pattern(phrase: str) -> str:
    normalized = _normalize_text(phrase)
    tokens = normalized.split()
    if not tokens:
        return r"$."
    escaped_tokens = [re.escape(token) for token in tokens]
    last_token = escaped_tokens[-1]
    if tokens[-1].isalpha() and len(tokens[-1]) > 3 and not tokens[-1].endswith("s"):
        last_token = f"{last_token}s?"
    escaped_tokens[-1] = last_token
    return r"\b" + r"\s+".join(escaped_tokens) + r"\b"
