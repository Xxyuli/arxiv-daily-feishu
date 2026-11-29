import sys
import unittest
import os
import requests
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest import mock


SCRIPT_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPT_DIR))

import config_loader
from run_arxiv_daily import build_request
from models import DateRange
from query_arxiv import (
    ARXIV_MIN_INTERVAL_SECONDS,
    _build_category_query,
    _extract_announce_type,
    _extract_published_date,
    _request_feed_page,
    _sleep_for_rate_limit,
    fetch_today_visible_candidates,
    fetch_candidates,
    normalize_topic,
    query_papers,
    resolve_date_range,
    score_candidate,
)


class NormalizeTopicTests(unittest.TestCase):
    def test_defaults_are_used_when_topic_missing(self):
        topic = normalize_topic(None, ["vision language action model", "vla"])
        self.assertEqual(topic.keywords, ["vision language action model", "vla"])
        self.assertEqual(topic.slug, "vision-language-action-model-vla")

    def test_comma_separated_topic_keeps_phrases(self):
        topic = normalize_topic("vla, embodied ai", ["unused"])
        self.assertEqual(topic.keywords, ["vla", "embodied ai"])
        self.assertEqual(topic.slug, "vla-embodied-ai")

    def test_free_text_topic_keeps_exact_phrase_only(self):
        topic = normalize_topic("vision language model", ["unused"])
        self.assertEqual(topic.keywords, ["vision language model"])


class ResolveDateRangeTests(unittest.TestCase):
    def test_today_visible_mode_is_default(self):
        date_range = resolve_date_range(None, None, datetime(2026, 3, 18, 9, 0, 0))
        self.assertEqual(date_range.mode, "today_visible")
        self.assertEqual(date_range.start, "2026-03-18")
        self.assertEqual(date_range.end, "2026-03-18")

    def test_last_n_days_is_inclusive(self):
        date_range = resolve_date_range(None, 3, datetime(2026, 3, 18, 9, 0, 0))
        self.assertEqual(date_range.mode, "last_n_days")
        self.assertEqual(date_range.start, "2026-03-16")
        self.assertEqual(date_range.end, "2026-03-18")

    def test_conflicting_date_inputs_raise(self):
        with self.assertRaises(ValueError):
            resolve_date_range("2026-03-18", 2, datetime(2026, 3, 18, 9, 0, 0))


class BuildRequestTests(unittest.TestCase):
    def setUp(self):
        self.original_loaded = config_loader._LOADED
        self.original_paths = list(config_loader._LOADED_PATHS)

    def tearDown(self):
        config_loader._LOADED = self.original_loaded
        config_loader._LOADED_PATHS = self.original_paths
        for key in [
            "ARXIV_DAILY_FEISHU_DOC_URL",
            "ARXIV_DAILY_DEFAULT_KEYWORDS",
            "ARXIV_DAILY_CATEGORIES",
        ]:
            import os

            os.environ.pop(key, None)

    def test_build_request_uses_env_defaults(self):
        import os
        from argparse import Namespace

        os.environ["ARXIV_DAILY_FEISHU_DOC_URL"] = "https://example.feishu.cn/docx/abc"
        os.environ["ARXIV_DAILY_DEFAULT_KEYWORDS"] = "vla,vision language action model"
        os.environ["ARXIV_DAILY_CATEGORIES"] = "cs.CV,cs.AI"
        config_loader._LOADED = True
        config_loader._LOADED_PATHS = []

        request = build_request(
            Namespace(
                feishu_doc_url=None,
                topic=None,
                date=None,
                last_n_days=None,
                max_papers=None,
                output_root=None,
            )
        )
        self.assertEqual(request.feishu_doc_url, "https://example.feishu.cn/docx/abc")
        self.assertEqual(request.default_keywords, ["vla", "vision language action model"])
        self.assertEqual(request.categories, ["cs.CV", "cs.AI"])

    def test_build_request_uses_max_papers_arg(self):
        import os
        from argparse import Namespace

        os.environ["ARXIV_DAILY_FEISHU_DOC_URL"] = "https://example.feishu.cn/docx/abc"
        config_loader._LOADED = True
        config_loader._LOADED_PATHS = []

        request = build_request(
            Namespace(
                feishu_doc_url=None,
                topic=None,
                date=None,
                last_n_days=None,
                max_papers=1,
                output_root=None,
            )
        )
        self.assertEqual(request.max_papers, 1)


class ArxivRequestTests(unittest.TestCase):
    @staticmethod
    def atom_page(start, total, ids):
        entries = ''.join(
            f'<entry><id>http://arxiv.org/abs/{paper_id}</id><published>2026-11-21T12:00:00Z</published></entry>'
            for paper_id in ids
        )
        return f'''<feed xmlns="http://www.w3.org/2005/Atom" xmlns:opensearch="http://a9.com/-/spec/opensearch/1.1/">
          <opensearch:totalResults>{total}</opensearch:totalResults>
          <opensearch:startIndex>{start}</opensearch:startIndex>{entries}</feed>'''

    def test_history_paginates_until_reported_total_with_date_filter(self):
        responses = [
            (SimpleNamespace(text=self.atom_page(0, 3, ["2611.00001", "2611.00002"])), 0),
            (SimpleNamespace(text=self.atom_page(2, 3, ["2611.00003"])), 0),
        ]
        dates = DateRange(start="2026-11-20", end="2026-11-29", mode="last_n_days")
        with mock.patch("query_arxiv._request_feed_page", side_effect=responses) as request:
            papers = fetch_candidates(["cs.CV"], dates)
        self.assertEqual(len(papers), 3)
        self.assertEqual(request.call_count, 2)
        self.assertEqual(request.call_args.args[1]["start"], 2)
        self.assertIn("submittedDate:[202611200000 TO 202611292359]", request.call_args.args[1]["search_query"])

    def test_history_rejects_incomplete_or_wrong_pages(self):
        dates = DateRange(start="2026-11-20", end="2026-11-29", mode="last_n_days")
        for text in [self.atom_page(0, 2, []), self.atom_page(100, 2, ["2611.00001"]), '<html>502</html>']:
            with self.subTest(response=text), mock.patch(
                "query_arxiv._request_feed_page", return_value=(SimpleNamespace(text=text), 0)
            ):
                with self.assertRaises(RuntimeError):
                    fetch_candidates(["cs.CV"], dates)

    def test_history_rejects_duplicate_ids_across_pages(self):
        dates = DateRange(start="2026-11-20", end="2026-11-29", mode="last_n_days")
        responses = [(SimpleNamespace(text=self.atom_page(start, 2, ["2611.00001"])), 0) for start in (0, 1)]
        with mock.patch("query_arxiv._request_feed_page", side_effect=responses):
            with self.assertRaisesRegex(RuntimeError, "repeated"):
                fetch_candidates(["cs.CV"], dates)

    def test_fetch_today_visible_candidates_reads_each_category_feed(self):
        feeds = {
            "https://export.arxiv.org/rss/cs.CV": SimpleNamespace(entries=[SimpleNamespace(title="cv")]),
            "https://export.arxiv.org/rss/cs.AI": SimpleNamespace(entries=[SimpleNamespace(title="ai")]),
        }
        with mock.patch("query_arxiv.feedparser.parse", side_effect=lambda url: feeds[url]):
            candidates = fetch_today_visible_candidates(["cs.CV", "cs.AI", "cs.CV"])
        self.assertEqual(len(candidates), 2)
        self.assertEqual([candidate["category"] for candidate in candidates], ["cs.CV", "cs.AI"])

    def test_build_category_query_joins_unique_categories(self):
        query = _build_category_query(["cs.CV", "cs.AI", "cs.CV"])
        self.assertEqual(query, "cat:cs.CV OR cat:cs.AI")

    def test_request_feed_page_retries_after_429(self):
        session = mock.Mock()
        rate_limited = mock.Mock(status_code=429, headers={"Retry-After": "0"})
        rate_limited.raise_for_status.side_effect = Exception("429")
        success = mock.Mock(status_code=200, headers={}, text="<feed></feed>")
        success.raise_for_status.return_value = None
        session.get.side_effect = [rate_limited, success]
        sleeps: list[float] = []
        now = [10.0]

        def fake_sleep(seconds: float) -> None:
            sleeps.append(seconds)
            now[0] += seconds

        def fake_time() -> float:
            return now[0]

        response, last_request_at = _request_feed_page(
            session,
            {"search_query": "cat:cs.CV"},
            None,
            sleep_fn=fake_sleep,
            time_fn=fake_time,
            max_attempts=2,
        )

        self.assertIs(response, success)
        self.assertEqual(session.get.call_count, 2)
        self.assertTrue(sleeps)
        self.assertGreaterEqual(sleeps[0], ARXIV_MIN_INTERVAL_SECONDS)
        self.assertEqual(last_request_at, now[0])

    def test_sleep_for_rate_limit_waits_for_remaining_interval(self):
        sleeps: list[float] = []

        _sleep_for_rate_limit(
            10.0,
            sleep_fn=sleeps.append,
            time_fn=lambda: 11.25,
        )

        self.assertEqual(len(sleeps), 1)
        self.assertAlmostEqual(sleeps[0], ARXIV_MIN_INTERVAL_SECONDS - 1.25)

    def test_score_candidate_requires_phrase_match_not_loose_tokens(self):
        topic = normalize_topic(None, ["vision language action model", "vision-language-action", "vla"])
        entry = {
            "entry": SimpleNamespace(
                title="A Better Foundation Model for Robotics",
                summary="This model improves language alignment in robotics.",
            )
        }
        self.assertEqual(score_candidate(entry, topic), 0.0)

    def test_score_candidate_matches_normalized_phrase(self):
        topic = normalize_topic(None, ["vision language action model", "vision-language-action", "vla"])
        entry = {
            "entry": SimpleNamespace(
                title="Efficient Vision-Language Models for Robotics",
                summary="A compact VLA stack for manipulation.",
            )
        }
        self.assertGreater(score_candidate(entry, topic), 0.0)

    def test_score_candidate_does_not_match_vla_inside_longer_word(self):
        topic = normalize_topic(None, ["vla"])
        entry = {
            "entry": SimpleNamespace(
                title="Semi-Autonomous Formalization of the Vlasov-Maxwell-Landau Equilibrium",
                summary="No acronym match should be counted here.",
            )
        }
        self.assertEqual(score_candidate(entry, topic), 0.0)

    def test_query_papers_uses_today_visible_fetcher_by_default(self):
        request = SimpleNamespace(
            topic_raw=None,
            default_keywords=["vision language action model"],
            date=None,
            last_n_days=None,
            categories=["cs.CV"],
            max_papers=None,
        )
        entry = SimpleNamespace(
            id="http://arxiv.org/abs/2603.12345v1",
            title="A Vision-Language-Action Model Paper",
            summary="Vision-language-action results.",
            published="2026-03-18T00:00:00Z",
            authors=[],
            tags=[],
        )
        with mock.patch("query_arxiv.fetch_today_visible_candidates", return_value=[{"entry": entry, "category": "cs.CV"}]) as mocked_today, mock.patch(
            "query_arxiv.fetch_candidates"
        ) as mocked_historical:
            topic, date_range, papers = query_papers(request)
        mocked_today.assert_called_once_with(["cs.CV"])
        mocked_historical.assert_not_called()
        self.assertEqual(date_range.mode, "today_visible")
        self.assertEqual(len(papers), 1)

    def test_query_papers_keeps_replace_announcements_in_today_visible_mode(self):
        request = SimpleNamespace(
            topic_raw=None,
            default_keywords=["vision language action model", "vision-language-action", "vla"],
            date=None,
            last_n_days=None,
            categories=["cs.CV"],
            max_papers=None,
        )
        entry = SimpleNamespace(
            id="http://arxiv.org/abs/2603.12345v2",
            title="A Vision-Language-Action Model Paper",
            summary="Announce Type: replace  Abstract: Updated VLA experiments.",
            published="2026-03-18T00:00:00Z",
            authors=[],
            tags=[],
        )
        with mock.patch("query_arxiv.fetch_today_visible_candidates", return_value=[{"entry": entry, "category": "cs.CV"}]):
            _, date_range, papers = query_papers(request)
        self.assertEqual(date_range.mode, "today_visible")
        self.assertEqual(len(papers), 1)
        self.assertEqual(papers[0].arxiv_id, "2603.12345v2")

    def test_history_rate_limit_cannot_silently_fall_back_to_current_rss(self):
        request = SimpleNamespace(
            topic_raw=None,
            default_keywords=["vision language action model", "vision-language-action", "vla"],
            date=None,
            last_n_days=5,
            categories=["cs.CV"],
            max_papers=None,
        )
        error = requests.HTTPError("429 Client Error")
        error.response = SimpleNamespace(status_code=429)

        with mock.patch("query_arxiv.fetch_candidates", side_effect=error), mock.patch(
            "query_arxiv.fetch_today_visible_candidates"
        ) as mocked_fallback:
            with self.assertRaises(requests.HTTPError):
                query_papers(request)
        mocked_fallback.assert_not_called()

    def test_extract_published_date_supports_rss_format(self):
        entry = SimpleNamespace(published="Wed, 18 Mar 2026 12:34:56 GMT")
        self.assertEqual(_extract_published_date(entry).isoformat(), "2026-03-18")

    def test_extract_announce_type_from_summary(self):
        entry = SimpleNamespace(summary="arXiv:2603.12345v1 Announce Type: replace-cross  Abstract: ...")
        self.assertEqual(_extract_announce_type(entry), "replace-cross")


if __name__ == "__main__":
    unittest.main()
