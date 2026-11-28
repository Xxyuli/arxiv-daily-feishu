import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import dispatch


class DispatchTests(unittest.TestCase):
    def test_does_not_overlap_an_active_workflow(self):
        for status in ("queued", "in_progress", "waiting", "pending"):
            with self.subTest(status=status), patch.object(dispatch.subprocess, "run") as run:
                run.return_value.stdout = json.dumps([{"databaseId": 42, "status": status}])
                dispatch.main()
                self.assertEqual(run.call_count, 1)

    def test_completed_workflow_allows_daily_dispatch(self):
        with patch.object(dispatch.subprocess, "run") as run:
            run.return_value.stdout = json.dumps([{"databaseId": 42, "status": "completed"}])
            dispatch.main()
            self.assertEqual(run.call_count, 2)
            self.assertIn("arxiv-daily.yml", run.call_args.args[0])
            self.assertEqual(run.call_args.args[0][-2:], ["--ref", "main"])

    def test_failed_status_check_does_not_dispatch(self):
        with patch.object(dispatch.subprocess, "run", side_effect=subprocess.TimeoutExpired("gh", 45)) as run:
            with self.assertRaises(subprocess.TimeoutExpired):
                dispatch.main()
            self.assertEqual(run.call_count, 1)
