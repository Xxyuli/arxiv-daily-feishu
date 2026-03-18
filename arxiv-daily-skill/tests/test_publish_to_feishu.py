import os
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPT_DIR))

import publish_to_feishu


class PublishToFeishuTests(unittest.TestCase):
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
        self.assertFalse(
            publish_to_feishu.can_auto_publish(
                "https://example.feishu.cn/docx/QkFKdODeuoBqqhx1RCuchwaWnib"
            )
        )

    def test_check_local_auth_skips_non_wiki_anchor(self):
        result = publish_to_feishu.check_local_auth("https://example.feishu.cn/docx/QkFKdODeuoBqqhx1RCuchwaWnib")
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


if __name__ == "__main__":
    unittest.main()
