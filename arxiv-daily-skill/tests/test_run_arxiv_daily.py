import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


SCRIPT_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPT_DIR))

from models import AnalysisSection, DateRange, PaperAnalysis, PaperRecord, RunRequest, TopicSpec
import run_arxiv_daily


class RunArxivDailyTests(unittest.TestCase):
    def test_history_backfill_excludes_partial_overlap_and_marks_date_range(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            request = RunRequest(
                feishu_doc_url="https://example.feishu.cn/docx/example", topic_raw=None,
                date=None, last_n_days=10, max_papers=None, categories=["cs.CV"],
                default_keywords=["vla"], output_root=temp_dir, list_only=True,
            )
            papers = [PaperRecord(
                arxiv_id=paper_id, title="Paper", authors=[], abstract="VLA", categories=["cs.CV"],
                published_date="2026-11-21", score=1.0,
            ) for paper_id in ["2611.00001v2", "2611.00002v1"]]
            old = Path(temp_dir) / "previous" / "manifest.json"
            old.parent.mkdir()
            old.write_text(json.dumps({"status":"completed", "papers":[{"arxiv_id":"2611.00001v1"}]}))
            topic = TopicSpec(raw=None, keywords=["vla"], slug="vla")
            dates = DateRange(mode="last_n_days", start="2026-11-20", end="2026-11-29")
            with patch.object(run_arxiv_daily, "query_papers", return_value=(topic, dates, papers)), patch.object(
                run_arxiv_daily, "can_auto_publish", return_value=False
            ), patch.object(run_arxiv_daily, "publish_via_local_bridge", return_value={"ok":True}) as publish:
                run_dir = run_arxiv_daily.execute_run(request)
                manifest = json.loads((run_dir / "manifest.json").read_text())
                self.assertEqual([p["arxiv_id"] for p in manifest["papers"]], ["2611.00002v1"])
                self.assertEqual(manifest["stats"]["already_processed"], 1)
                self.assertEqual(manifest["title"], "历史补抓 2026-11-20 至 2026-11-29")
                payload = json.loads((run_dir / "feishu_payload.json").read_text())
                self.assertEqual(payload["content"][-1]["items"][0]["children"][0]["text"]["content"], "2026-11-21 · Paper")
                self.assertIsNone(run_arxiv_daily.execute_run(request))
                self.assertEqual(publish.call_count, 1)

    def test_failed_feishu_write_is_not_completed_or_deduplicated(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            request = RunRequest(
                feishu_doc_url="https://example.feishu.cn/docx/example",
                topic_raw=None, date=None, last_n_days=None, max_papers=None,
                categories=["cs.CV"], default_keywords=["vla"],
                output_root=temp_dir, list_only=True,
            )
            paper = PaperRecord(
                arxiv_id="2501.00001v1", title="Paper", authors=[], abstract="VLA",
                categories=["cs.CV"], published_date="2026-03-18", score=1.0,
            )
            topic = TopicSpec(raw=None, keywords=["vla"], slug="vla")
            dates = DateRange(mode="today_visible", start="2026-03-18", end="2026-03-18")
            with patch.object(run_arxiv_daily, "query_papers", return_value=(topic, dates, [paper])), patch.object(
                run_arxiv_daily, "can_auto_publish", return_value=False
            ), patch.object(run_arxiv_daily, "publish_via_local_bridge", side_effect=RuntimeError("write denied")):
                with self.assertRaisesRegex(RuntimeError, "Feishu publishing failed"):
                    run_arxiv_daily.execute_run(request)
            path = next(Path(temp_dir).glob("*/manifest.json"))
            manifest = json.loads(path.read_text())
            self.assertEqual(manifest["status"], "publish_failed")
            self.assertEqual(manifest["papers"][0]["status"]["feishu"], "failed")
            self.assertIn("write denied", manifest["errors"])
            self.assertEqual(run_arxiv_daily.collect_historical_arxiv_ids(Path(temp_dir)), set())
            self.assertIsNone(run_arxiv_daily.find_duplicate_manifest(Path(temp_dir), "next_run", [paper.arxiv_id]))

    def test_execute_run_returns_none_without_creating_records_when_no_papers(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            request = RunRequest(
                feishu_doc_url="https://example.feishu.cn/wiki/L578w46ZbiDckMkc8lIccpLHnVc",
                topic_raw=None,
                date="2026-03-18",
                last_n_days=None,
                max_papers=None,
                categories=["cs.CV"],
                default_keywords=["vla"],
                output_root=temp_dir,
                auto_open_auth_browser=True,
                include_processed=False,
                skip_zotero=False,
            )
            with patch.object(
                run_arxiv_daily,
                "query_papers",
                return_value=(SimpleNamespace(), SimpleNamespace(mode="last_n_days"), []),
            ), patch.object(
                run_arxiv_daily, "check_local_auth"
            ) as mocked_auth:
                run_dir = run_arxiv_daily.execute_run(request)
                self.assertIsNone(run_dir)
                self.assertFalse(any(Path(temp_dir).iterdir()))
                mocked_auth.assert_not_called()

    def test_execute_run_filters_historical_ids_in_default_today_visible_mode(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            request = RunRequest(
                feishu_doc_url="https://example.feishu.cn/wiki/L578w46ZbiDckMkc8lIccpLHnVc",
                topic_raw=None,
                date=None,
                last_n_days=None,
                max_papers=None,
                categories=["cs.CV"],
                default_keywords=["vla"],
                output_root=temp_dir,
                auto_open_auth_browser=True,
                include_processed=False,
                skip_zotero=False,
            )
            papers = [
                SimpleNamespace(arxiv_id="2501.00001v2"),
                SimpleNamespace(arxiv_id="2501.00002v1"),
            ]
            date_range = SimpleNamespace(mode="today_visible")
            topic = SimpleNamespace()
            with patch.object(run_arxiv_daily, "query_papers", return_value=(topic, date_range, papers)), patch.object(
                run_arxiv_daily, "collect_historical_arxiv_ids", return_value={"2501.00001", "2501.00002"}
            ):
                run_dir = run_arxiv_daily.execute_run(request)
                self.assertIsNone(run_dir)
                self.assertFalse(any(Path(temp_dir).iterdir()))

    def test_execute_run_aborts_when_feishu_auth_required(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            request = RunRequest(
                feishu_doc_url="https://example.feishu.cn/wiki/L578w46ZbiDckMkc8lIccpLHnVc",
                topic_raw=None,
                date=None,
                last_n_days=1,
                max_papers=1,
                categories=["cs.CV"],
                default_keywords=["vla"],
                output_root=temp_dir,
                auto_open_auth_browser=False,
                include_processed=False,
                skip_zotero=False,
            )
            papers = [SimpleNamespace(arxiv_id="2501.00001v1")]
            date_range = SimpleNamespace(mode="last_n_days")
            topic = SimpleNamespace()
            with patch.object(run_arxiv_daily, "query_papers", return_value=(topic, date_range, papers)), patch.object(
                run_arxiv_daily, "can_auto_publish", return_value=True
            ), patch.object(run_arxiv_daily, "check_local_auth", return_value={"status": "auth_required"}):
                with self.assertRaises(RuntimeError) as ctx:
                    run_arxiv_daily.execute_run(request)
                self.assertIn("check_feishu_auth.py --open-browser", str(ctx.exception))

    def test_execute_run_opens_browser_when_auth_required_and_enabled(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            request = RunRequest(
                feishu_doc_url="https://example.feishu.cn/wiki/L578w46ZbiDckMkc8lIccpLHnVc",
                topic_raw=None,
                date=None,
                last_n_days=1,
                max_papers=1,
                categories=["cs.CV"],
                default_keywords=["vla"],
                output_root=temp_dir,
                auto_open_auth_browser=True,
                include_processed=False,
                skip_zotero=False,
            )
            papers = [SimpleNamespace(arxiv_id="2501.00001v1")]
            date_range = SimpleNamespace(mode="last_n_days")
            topic = SimpleNamespace()
            with patch.object(run_arxiv_daily, "query_papers", return_value=(topic, date_range, papers)), patch.object(
                run_arxiv_daily, "can_auto_publish", return_value=True
            ), patch.object(
                run_arxiv_daily, "check_local_auth", return_value={"status": "auth_required", "opened_browser": True}
            ) as mocked_check:
                with self.assertRaises(RuntimeError) as ctx:
                    run_arxiv_daily.execute_run(request)
                mocked_check.assert_called_once_with(request.feishu_doc_url, open_browser=True)
                self.assertIn("browser authorization page has been opened", str(ctx.exception))

    def test_execute_run_persists_manifest_after_each_analysis(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            request = RunRequest(
                feishu_doc_url="https://example.feishu.cn/wiki/L578w46ZbiDckMkc8lIccpLHnVc",
                topic_raw=None,
                date=None,
                last_n_days=None,
                max_papers=None,
                categories=["cs.CV"],
                default_keywords=["vla"],
                output_root=temp_dir,
                auto_open_auth_browser=True,
                include_processed=False,
                skip_zotero=False,
            )
            papers = [
                PaperRecord(
                    arxiv_id="2501.00001v1",
                    title="Paper 1",
                    authors=[],
                    abstract="VLA abstract",
                    categories=["cs.CV"],
                    published_date="2026-03-18",
                    score=1.0,
                ),
                PaperRecord(
                    arxiv_id="2501.00002v1",
                    title="Paper 2",
                    authors=[],
                    abstract="VLA abstract",
                    categories=["cs.CV"],
                    published_date="2026-03-18",
                    score=1.0,
                ),
            ]
            topic = SimpleNamespace(raw=None, keywords=["vla"], slug="vla")
            date_range = SimpleNamespace(mode="today_visible", start="2026-03-18", end="2026-03-18", compact_title=lambda: "20260318")
            analysis = PaperAnalysis(paper_intro="intro", sections=[AnalysisSection(title="AI 分析", type="paragraph", content="ok")])

            with patch.object(run_arxiv_daily, "query_papers", return_value=(topic, date_range, papers)), patch.object(
                run_arxiv_daily, "collect_historical_arxiv_ids", return_value=set()
            ), patch.object(
                run_arxiv_daily, "can_auto_publish", return_value=False
            ), patch.object(
                run_arxiv_daily, "enrich_paper_assets", return_value=None
            ), patch.object(
                run_arxiv_daily, "import_all_papers", return_value={}
            ), patch.object(
                run_arxiv_daily, "load_deepseek_config", return_value=("key", "https://api.deepseek.com", "deepseek-chat")
            ), patch.object(
                run_arxiv_daily, "load_prompt", return_value="prompt"
            ), patch.object(
                run_arxiv_daily, "analyze_paper", return_value=analysis
            ), patch.object(
                run_arxiv_daily, "build_run_overview", return_value="overview"
            ), patch.object(
                run_arxiv_daily, "save_rendered_outputs", return_value={"feishu_payload": str(Path(temp_dir) / "payload.json")}
            ), patch.object(
                run_arxiv_daily, "build_publish_plan", return_value={}
            ), patch.object(
                run_arxiv_daily, "save_publish_plan", return_value=None
            ), patch.object(
                run_arxiv_daily, "publish_via_local_bridge", return_value={"status": "skipped"}
            ), patch.object(run_arxiv_daily, "save_manifest") as mocked_save_manifest:
                run_arxiv_daily.execute_run(request)

            self.assertGreaterEqual(mocked_save_manifest.call_count, 6)

    def test_execute_run_can_include_processed_and_skip_zotero(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            request = RunRequest(
                feishu_doc_url="https://example.feishu.cn/wiki/L578w46ZbiDckMkc8lIccpLHnVc",
                topic_raw=None,
                date=None,
                last_n_days=None,
                max_papers=None,
                categories=["cs.CV"],
                default_keywords=["vla"],
                output_root=temp_dir,
                auto_open_auth_browser=True,
                include_processed=True,
                skip_zotero=True,
            )
            papers = [
                PaperRecord(
                    arxiv_id="2501.00001v1",
                    title="Paper 1",
                    authors=[],
                    abstract="VLA abstract",
                    categories=["cs.CV"],
                    published_date="2026-03-18",
                    score=1.0,
                ),
            ]
            topic = TopicSpec(raw=None, keywords=["vla"], slug="vla")
            date_range = DateRange(mode="today_visible", start="2026-03-18", end="2026-03-18")
            analysis = PaperAnalysis(paper_intro="intro", sections=[AnalysisSection(title="AI 分析", type="paragraph", content="ok")])

            with patch.object(run_arxiv_daily, "query_papers", return_value=(topic, date_range, papers)), patch.object(
                run_arxiv_daily, "collect_historical_arxiv_ids"
            ) as mocked_historical, patch.object(
                run_arxiv_daily, "find_duplicate_manifest"
            ) as mocked_duplicate, patch.object(
                run_arxiv_daily, "can_auto_publish", return_value=False
            ), patch.object(
                run_arxiv_daily, "enrich_paper_assets", return_value=None
            ), patch.object(
                run_arxiv_daily, "import_all_papers"
            ) as mocked_import, patch.object(
                run_arxiv_daily, "load_deepseek_config", return_value=("key", "https://api.deepseek.com", "deepseek-chat")
            ), patch.object(
                run_arxiv_daily, "load_prompt", return_value="prompt"
            ), patch.object(
                run_arxiv_daily, "analyze_paper", return_value=analysis
            ), patch.object(
                run_arxiv_daily, "build_run_overview", return_value="overview"
            ), patch.object(
                run_arxiv_daily, "save_rendered_outputs", return_value={"feishu_payload": str(Path(temp_dir) / "payload.json")}
            ), patch.object(
                run_arxiv_daily, "build_publish_plan", return_value={}
            ), patch.object(
                run_arxiv_daily, "save_publish_plan", return_value=None
            ), patch.object(
                run_arxiv_daily, "publish_via_local_bridge", return_value={"status": "skipped"}
            ):
                run_dir = run_arxiv_daily.execute_run(request)

            self.assertIsNotNone(run_dir)
            mocked_historical.assert_not_called()
            mocked_duplicate.assert_not_called()
            mocked_import.assert_not_called()

    def test_execute_run_list_only_skips_assets_zotero_and_deepseek(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            request = RunRequest(
                feishu_doc_url="https://example.feishu.cn/wiki/L578w46ZbiDckMkc8lIccpLHnVc",
                topic_raw=None,
                date=None,
                last_n_days=None,
                max_papers=None,
                categories=["cs.CV"],
                default_keywords=["vla"],
                output_root=temp_dir,
                auto_open_auth_browser=True,
                include_processed=True,
                skip_zotero=False,
                list_only=True,
            )
            papers = [
                PaperRecord(
                    arxiv_id="2501.00001v1",
                    title="Paper 1",
                    authors=[],
                    abstract="VLA abstract",
                    categories=["cs.CV"],
                    published_date="2026-03-18",
                    score=1.0,
                ),
            ]
            topic = TopicSpec(raw=None, keywords=["vla"], slug="vla")
            date_range = DateRange(mode="today_visible", start="2026-03-18", end="2026-03-18")

            with patch.object(run_arxiv_daily, "query_papers", return_value=(topic, date_range, papers)), patch.object(
                run_arxiv_daily, "can_auto_publish", return_value=False
            ), patch.object(
                run_arxiv_daily, "enrich_paper_assets"
            ) as mocked_assets, patch.object(
                run_arxiv_daily, "import_all_papers"
            ) as mocked_import, patch.object(
                run_arxiv_daily, "load_deepseek_config"
            ) as mocked_deepseek, patch.object(
                run_arxiv_daily, "analyze_paper"
            ) as mocked_analyze, patch.object(
                run_arxiv_daily, "build_run_overview"
            ) as mocked_overview, patch.object(
                run_arxiv_daily, "save_rendered_outputs", return_value={"feishu_payload": str(Path(temp_dir) / "payload.json")}
            ), patch.object(
                run_arxiv_daily, "build_publish_plan", return_value={}
            ), patch.object(
                run_arxiv_daily, "save_publish_plan", return_value=None
            ), patch.object(
                run_arxiv_daily, "publish_via_local_bridge", return_value={"status": "skipped"}
            ):
                run_dir = run_arxiv_daily.execute_run(request)

            self.assertIsNotNone(run_dir)
            self.assertEqual(papers[0].status["pdf"], "skipped")
            self.assertEqual(papers[0].status["assets"], "skipped")
            self.assertEqual(papers[0].status["zotero"], "skipped")
            self.assertEqual(papers[0].status["analysis"], "skipped")
            mocked_assets.assert_not_called()
            mocked_import.assert_not_called()
            mocked_deepseek.assert_not_called()
            mocked_analyze.assert_not_called()
            mocked_overview.assert_not_called()


if __name__ == "__main__":
    unittest.main()
