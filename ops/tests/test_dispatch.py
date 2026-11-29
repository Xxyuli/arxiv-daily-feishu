import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from datetime import datetime, timedelta, timezone

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import dispatch


class DispatchTests(unittest.TestCase):
    def test_recovery_only_retries_if_publishing_step_was_skipped(self):
        for conclusion, expected in [("skipped", 3), ("failure", 2), ("success", 2)]:
            latest = {"databaseId":42, "status":"completed", "conclusion":"failure",
                      "createdAt":datetime.now(timezone.utc).isoformat()}
            responses = [
                SimpleNamespace(stdout=json.dumps([latest])),
                SimpleNamespace(stdout=json.dumps({"jobs":[{"steps":[{"name":"Run arxiv-daily", "conclusion":conclusion}]}]})),
                SimpleNamespace(),
            ]
            with self.subTest(conclusion=conclusion), patch.object(dispatch.subprocess, "run", side_effect=responses) as run:
                dispatch.main(retry_before_publish=True)
                self.assertEqual(run.call_count, expected)

    def test_recovery_skips_successes_previous_days_and_no_runs(self):
        for runs in [[], [{"databaseId":42,"status":"completed","conclusion":"success"}],
                     [{"databaseId":42,"status":"completed","conclusion":"failure",
                       "createdAt":(datetime.now(timezone.utc)-timedelta(days=2)).isoformat()}]]:
            with self.subTest(runs=runs), patch.object(dispatch.subprocess, "run") as run:
                run.return_value.stdout = json.dumps(runs)
                dispatch.main(retry_before_publish=True)
                self.assertEqual(run.call_count, 1)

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
