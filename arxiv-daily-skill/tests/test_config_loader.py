import os
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPT_DIR))

import config_loader


class ConfigLoaderTests(unittest.TestCase):
    def setUp(self):
        self.original_loaded = config_loader._LOADED
        self.original_paths = list(config_loader._LOADED_PATHS)

    def tearDown(self):
        config_loader._LOADED = self.original_loaded
        config_loader._LOADED_PATHS = self.original_paths
        for key in [
            "ARXIV_DAILY_FEISHU_DOC_URL",
            "DEEPSEEK_API_KEY",
            "ARXIV_DAILY_DEFAULT_KEYWORDS",
        ]:
            os.environ.pop(key, None)

    def test_load_runtime_env_reads_export_style_env_file(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            env_path = Path(temp_dir) / ".env.local"
            env_path.write_text(
                "export ARXIV_DAILY_FEISHU_DOC_URL=https://example.feishu.cn/docx/abc\n"
                "DEEPSEEK_API_KEY=test-key\n",
                encoding="utf-8",
            )
            config_loader._LOADED = False
            config_loader._LOADED_PATHS = []
            loaded = config_loader.load_runtime_env([env_path])
            self.assertEqual(loaded, [env_path])
            self.assertEqual(os.environ["ARXIV_DAILY_FEISHU_DOC_URL"], "https://example.feishu.cn/docx/abc")
            self.assertEqual(os.environ["DEEPSEEK_API_KEY"], "test-key")


if __name__ == "__main__":
    unittest.main()
