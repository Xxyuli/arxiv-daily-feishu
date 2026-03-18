import json
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPT_DIR))

from manifest_utils import collect_historical_arxiv_ids, find_duplicate_manifest, normalize_arxiv_id, normalize_arxiv_id_list


class ManifestUtilsTests(unittest.TestCase):
    def test_normalize_arxiv_id_drops_version(self):
        self.assertEqual(normalize_arxiv_id("2501.12345v2"), "2501.12345")

    def test_find_duplicate_manifest_matches_exact_normalized_set(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            runs_dir = Path(temp_dir)
            old_run_dir = runs_dir / "20260318_090000"
            old_run_dir.mkdir(parents=True)
            (old_run_dir / "manifest.json").write_text(
                json.dumps(
                    {
                        "run_id": "20260318_090000",
                        "title": "20260318",
                        "status": "completed",
                        "papers": [
                            {"arxiv_id": "2501.00001v1"},
                            {"arxiv_id": "2501.00002v3"},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            duplicate = find_duplicate_manifest(
                runs_dir,
                "20260319_090000",
                ["2501.00002v1", "2501.00001v5"],
            )
            self.assertIsNotNone(duplicate)
            assert duplicate is not None
            self.assertEqual(duplicate["run_id"], "20260318_090000")

    def test_find_duplicate_manifest_ignores_incomplete_runs(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            runs_dir = Path(temp_dir)
            old_run_dir = runs_dir / "20260318_090000"
            old_run_dir.mkdir(parents=True)
            (old_run_dir / "manifest.json").write_text(
                json.dumps(
                    {
                        "run_id": "20260318_090000",
                        "title": "20260318",
                        "status": "assets_ready",
                        "papers": [
                            {"arxiv_id": "2501.00001v1"},
                            {"arxiv_id": "2501.00002v3"},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            duplicate = find_duplicate_manifest(
                runs_dir,
                "20260319_090000",
                ["2501.00002v1", "2501.00001v5"],
            )
            self.assertIsNone(duplicate)

    def test_find_duplicate_manifest_ignores_partial_overlap(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            runs_dir = Path(temp_dir)
            old_run_dir = runs_dir / "20260318_090000"
            old_run_dir.mkdir(parents=True)
            (old_run_dir / "manifest.json").write_text(
                json.dumps(
                    {
                        "run_id": "20260318_090000",
                        "title": "20260318",
                        "status": "completed",
                        "papers": [
                            {"arxiv_id": "2501.00001v1"},
                            {"arxiv_id": "2501.00002v3"},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            duplicate = find_duplicate_manifest(
                runs_dir,
                "20260319_090000",
                ["2501.00002v1", "2501.00003v1"],
            )
            self.assertIsNone(duplicate)

    def test_normalize_arxiv_id_list_deduplicates_versions(self):
        self.assertEqual(
            normalize_arxiv_id_list(["2501.00002v1", "2501.00002v2", "2501.00001v1"]),
            ["2501.00001", "2501.00002"],
        )

    def test_collect_historical_arxiv_ids_aggregates_normalized_ids(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            runs_dir = Path(temp_dir)
            for run_name, arxiv_ids in {
                "20260318_090000": ["2501.00001v1", "2501.00002v2"],
                "20260319_090000": ["2501.00002v3", "2501.00003v1"],
            }.items():
                run_dir = runs_dir / run_name
                run_dir.mkdir(parents=True)
                (run_dir / "manifest.json").write_text(
                    json.dumps(
                        {
                            "status": "completed",
                            "papers": [{"arxiv_id": arxiv_id} for arxiv_id in arxiv_ids],
                        }
                    ),
                    encoding="utf-8",
                )

            historical_ids = collect_historical_arxiv_ids(runs_dir)

            self.assertEqual(historical_ids, {"2501.00001", "2501.00002", "2501.00003"})

    def test_collect_historical_arxiv_ids_ignores_unprocessed_runs(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            runs_dir = Path(temp_dir)
            queried_run = runs_dir / "20260318_185927"
            queried_run.mkdir(parents=True)
            (queried_run / "manifest.json").write_text(
                json.dumps(
                    {
                        "status": "queried",
                        "papers": [{"arxiv_id": "2603.15557v1"}],
                    }
                ),
                encoding="utf-8",
            )

            historical_ids = collect_historical_arxiv_ids(runs_dir)

            self.assertEqual(historical_ids, set())

    def test_collect_historical_arxiv_ids_ignores_assets_ready_runs(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            runs_dir = Path(temp_dir)
            partial_run = runs_dir / "20260318_191812"
            partial_run.mkdir(parents=True)
            (partial_run / "manifest.json").write_text(
                json.dumps(
                    {
                        "status": "assets_ready",
                        "papers": [{"arxiv_id": "2603.16653v1"}],
                    }
                ),
                encoding="utf-8",
            )

            historical_ids = collect_historical_arxiv_ids(runs_dir)

            self.assertEqual(historical_ids, set())


if __name__ == "__main__":
    unittest.main()
