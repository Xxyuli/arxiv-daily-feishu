import os
import sys
import tempfile
import unittest
import subprocess
from pathlib import Path
from unittest.mock import patch


SCRIPT_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPT_DIR))

import publish_to_feishu


class PublishToFeishuTests(unittest.TestCase):
    def test_auth_preflight_retries_transient_502_without_republishing(self):
        fail = subprocess.CompletedProcess([], 1, '', '{"message":"Request failed with status code 502"}')
        ok = subprocess.CompletedProcess([], 0, '{"status":"ok"}', '')
        with patch.object(publish_to_feishu, "_run_node_bridge", side_effect=[fail, ok]) as bridge, patch.object(
            publish_to_feishu.time, "sleep"
        ) as sleep:
            result = publish_to_feishu.check_local_auth("https://example.feishu.cn/docx/example")
        self.assertEqual(result["status"], "ok")
        self.assertEqual(bridge.call_count, 2)
        self.assertEqual(bridge.call_args.args[0], "feishu_local_auth.ts")
        self.assertEqual(bridge.call_args.kwargs["timeout"], 90)
        sleep.assert_called_once_with(5)

    def test_auth_preflight_does_not_retry_permission_errors(self):
        fail = subprocess.CompletedProcess([], 1, '', '{"message":"Request failed with status code 403"}')
        with patch.object(publish_to_feishu, "_run_node_bridge", return_value=fail) as bridge, patch.object(
            publish_to_feishu.time, "sleep"
        ) as sleep:
            with self.assertRaisesRegex(RuntimeError, "403"):
                publish_to_feishu.check_local_auth("https://example.feishu.cn/docx/example")
        self.assertEqual(bridge.call_count, 1)
        sleep.assert_not_called()

    def test_auth_preflight_timeouts_have_a_retry_limit(self):
        with patch.object(publish_to_feishu, "_run_node_bridge", side_effect=subprocess.TimeoutExpired("node", 90)) as bridge, patch.object(
            publish_to_feishu.time, "sleep"
        ) as sleep:
            with self.assertRaises(subprocess.TimeoutExpired):
                publish_to_feishu.check_local_auth("https://example.feishu.cn/docx/example")
        self.assertEqual(bridge.call_count, 3)
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [5, 10])

    def tearDown(self):
        os.environ.pop("ARXIV_DAILY_FEISHU_MCP_ROOT", None)

    def test_extract_doc_token_for_docx_url(self):
        token = publish_to_feishu.extract_doc_token("https://example.feishu.cn/docx/AbCdEf123")
        self.assertEqual(token, "AbCdEf123")

    def test_extract_wiki_token_for_wiki_url(self):
        token = publish_to_feishu.extract_wiki_token("https://example.feishu.cn/wiki/L578w46ZbiDckMkc8lIccpLHnVc")
        self.assertEqual(token, "L578w46ZbiDckMkc8lIccpLHnVc")
        self.assertTrue(
            publish_to_feishu.can_auto_publish(
                "https://example.feishu.cn/wiki/L578w46ZbiDckMkc8lIccpLHnVc"
            )
        )
        self.assertTrue(
            publish_to_feishu.can_auto_publish(
                "https://example.feishu.cn/docx/QkFKdODeuoBqqhx1RCuchwaWnib"
            )
        )

    def test_check_local_auth_skips_non_feishu_anchor(self):
        result = publish_to_feishu.check_local_auth("https://example.com/not-feishu")
        self.assertEqual(result["status"], "skipped")

    def test_resolve_feishu_mcp_root_prefers_env_override(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            service_file = root / "src" / "services" / "feishuApiService.ts"
            service_file.parent.mkdir(parents=True, exist_ok=True)
            service_file.write_text("export class FeishuApiService {}", encoding="utf-8")
            os.environ["ARXIV_DAILY_FEISHU_MCP_ROOT"] = str(root)
            self.assertEqual(publish_to_feishu.resolve_feishu_mcp_root(), root)

    def test_extract_bridge_error_detail_prefers_structured_message(self):
        detail = publish_to_feishu._extract_bridge_error_detail(
            '{"message":"tenant needs edit permission","code":131006,"status":"error"}',
            "",
            1,
        )
        self.assertEqual(detail, "tenant needs edit permission | code=131006 | status=error")

    def test_build_publish_plan_marks_docx_as_append_publish(self):
        from models import DateRange, RunManifest, RunRequest, TopicSpec

        request = RunRequest(
            feishu_doc_url="https://example.feishu.cn/docx/QkFKdODeuoBqqhx1RCuchwaWnib",
            topic_raw="vla",
            date=None,
            last_n_days=None,
            max_papers=1,
            categories=["cs.CV"],
            default_keywords=["vla"],
            output_root="/tmp",
        )
        manifest = RunManifest(
            run_id="run-1",
            title="2026-03-19",
            request=request,
            topic=TopicSpec(raw="vla", keywords=["vla"], slug="vla"),
            date_range=DateRange(start="2026-03-19", end="2026-03-19", mode="today_visible"),
        )
        plan = publish_to_feishu.build_publish_plan(manifest, Path("/tmp/payload.json"))
        self.assertEqual(plan["source_doc_token"], "QkFKdODeuoBqqhx1RCuchwaWnib")
        self.assertIn("docx/docs anchor URLs", plan["notes"][0])
        self.assertIn("appends a dated section", plan["notes"][1])

    def test_build_publish_plan_marks_wiki_as_append_publish(self):
        from models import DateRange, RunManifest, RunRequest, TopicSpec

        request = RunRequest(
            feishu_doc_url="https://example.feishu.cn/wiki/QMGlwMIF8iBt8UkahUPcf4Sknbe",
            topic_raw="vla",
            date=None,
            last_n_days=None,
            max_papers=1,
            categories=["cs.CV"],
            default_keywords=["vla"],
            output_root="/tmp",
        )
        manifest = RunManifest(
            run_id="run-1",
            title="2026-05-06",
            request=request,
            topic=TopicSpec(raw="vla", keywords=["vla"], slug="vla"),
            date_range=DateRange(start="2026-05-06", end="2026-05-06", mode="today_visible"),
        )
        plan = publish_to_feishu.build_publish_plan(manifest, Path("/tmp/payload.json"))
        self.assertEqual(plan["source_wiki_token"], "QMGlwMIF8iBt8UkahUPcf4Sknbe")
        self.assertIn("wiki anchor URLs", plan["notes"][0])
        self.assertIn("appends a dated section", plan["notes"][1])


if __name__ == "__main__":
    unittest.main()
