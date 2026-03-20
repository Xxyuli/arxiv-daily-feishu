import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock


SCRIPT_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPT_DIR))

from models import DateRange, PaperRecord, TopicSpec
from zotero_sync import (
    _resolve_attach_script,
    _sanitize_authors,
    _zotero_pause_seconds,
    build_run_collection_name,
    import_all_papers,
)


class ZoteroSyncTests(unittest.TestCase):
    def test_default_daily_collection_name_uses_date_only(self):
        date_range = DateRange(start="2026-03-18", end="2026-03-18", mode="today")
        topic = TopicSpec(raw=None, keywords=["vla"], slug="vla")
        self.assertEqual(build_run_collection_name(date_range, topic), "2026-03-18")

    def test_last_n_days_collection_name_includes_range_and_topic(self):
        date_range = DateRange(start="2026-03-16", end="2026-03-18", mode="last_n_days")
        topic = TopicSpec(raw="embodied ai", keywords=["embodied ai"], slug="embodied-ai")
        self.assertEqual(
            build_run_collection_name(date_range, topic),
            "2026-03-16_to_2026-03-18__embodied-ai",
        )

    def test_resolve_attach_script_prefers_env_override(self):
        original = os.environ.get("ARXIV_DAILY_ZOTERO_ATTACH_SCRIPT")
        try:
            with tempfile.TemporaryDirectory() as temp_dir:
                script_path = Path(temp_dir) / "zotero_attach_pdf.py"
                script_path.write_text("#!/usr/bin/env python3\n", encoding="utf-8")
                os.environ["ARXIV_DAILY_ZOTERO_ATTACH_SCRIPT"] = str(script_path)
                self.assertEqual(_resolve_attach_script(), script_path.resolve())
        finally:
            if original is None:
                os.environ.pop("ARXIV_DAILY_ZOTERO_ATTACH_SCRIPT", None)
            else:
                os.environ["ARXIV_DAILY_ZOTERO_ATTACH_SCRIPT"] = original

    def test_import_all_papers_continues_after_single_failure(self):
        papers = [
            PaperRecord("2603.1v1", "Paper 1", [], "abstract", ["cs.RO"], "2026-03-18", 1.0),
            PaperRecord("2603.2v1", "Paper 2", [], "abstract", ["cs.RO"], "2026-03-18", 1.0),
        ]
        stdout = io.StringIO()
        with mock.patch("zotero_sync.ensure_root_collection", return_value="ROOT"), mock.patch(
            "zotero_sync.ensure_run_collection", return_value="RUN"
        ), mock.patch(
            "zotero_sync.import_paper",
            side_effect=[{"item_key": "ITEM1", "attachment_key": "ATT1"}, RuntimeError("429")],
        ), mock.patch("zotero_sync.time.sleep", return_value=None), redirect_stdout(stdout):
            result = import_all_papers(
                papers,
                DateRange(start="2026-03-18", end="2026-03-18", mode="today_visible"),
                TopicSpec(raw=None, keywords=["vla"], slug="vla"),
            )
        self.assertEqual(result["imported"], 1)
        self.assertEqual(result["failed"], 1)
        self.assertEqual(papers[0].status["zotero"], "ok")
        self.assertEqual(papers[1].status["zotero"], "failed")
        self.assertIn("Target Zotero collection: 2026-03-18 (RUN)", stdout.getvalue())

    def test_zotero_pause_seconds_defaults_to_one_second(self):
        original = os.environ.get("ARXIV_DAILY_ZOTERO_PAUSE_SECONDS")
        try:
            os.environ.pop("ARXIV_DAILY_ZOTERO_PAUSE_SECONDS", None)
            self.assertEqual(_zotero_pause_seconds(), 1.0)
        finally:
            if original is None:
                os.environ.pop("ARXIV_DAILY_ZOTERO_PAUSE_SECONDS", None)
            else:
                os.environ["ARXIV_DAILY_ZOTERO_PAUSE_SECONDS"] = original

    def test_sanitize_authors_removes_affiliation_suffix_and_overlong_tail(self):
        self.assertEqual(
            _sanitize_authors(
                [
                    "Utkarsh Grover (University of South Florida, Tampa……",
                    "Alice Example, Robotics Lab, Example University",
                    "Normal Name",
                ]
            ),
            ["Utkarsh Grover", "Alice Example", "Normal Name"],
        )


if __name__ == "__main__":
    unittest.main()
