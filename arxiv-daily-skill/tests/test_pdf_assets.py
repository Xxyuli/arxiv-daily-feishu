import sys
import unittest
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPT_DIR))

from pdf_assets import choose_best_images


class PdfAssetsTests(unittest.TestCase):
    def test_choose_best_images_prefers_architecture_as_main_and_results_as_support(self):
        candidates = [
            {
                "path": "/tmp/main.png",
                "page": 2,
                "order": 1,
                "caption": "Figure 1: Overall framework of the proposed vision-language-action model",
                "area": 150000,
                "page_text": "Our framework and architecture are shown in Figure 1.",
                "type": "main_figure",
                "score": 10.0,
            },
            {
                "path": "/tmp/result.png",
                "page": 5,
                "order": 2,
                "caption": "Figure 4: Quantitative results and benchmark comparison on CALVIN",
                "area": 90000,
                "page_text": "Results and ablation are shown in Figure 4.",
                "type": "key_result",
                "score": 8.0,
            },
        ]
        main_figure, result_figure = choose_best_images(candidates)
        self.assertEqual(main_figure["path"], "/tmp/main.png")
        self.assertEqual(result_figure["path"], "/tmp/result.png")

    def test_choose_best_images_falls_back_to_result_when_no_method_figure_exists(self):
        candidates = [
            {
                "path": "/tmp/result.png",
                "page": 4,
                "order": 1,
                "caption": "Figure 3: Ablation results and performance comparison",
                "area": 95000,
                "page_text": "Results are shown in Figure 3.",
                "type": "key_result",
                "score": 7.0,
            }
        ]
        main_figure, result_figure = choose_best_images(candidates)
        self.assertIsNone(main_figure)
        self.assertIsNone(result_figure)

    def test_choose_best_images_skips_low_confidence_main_figure(self):
        candidates = [
            {
                "path": "/tmp/noisy.png",
                "page": 2,
                "order": 1,
                "caption": "Figure 1: Example task setup and qualitative demonstration",
                "area": 140000,
                "page_text": "This example shows the setup.",
                "type": "main_figure",
                "score": 5.0,
            }
        ]
        main_figure, result_figure = choose_best_images(candidates)
        self.assertIsNone(main_figure)
        self.assertIsNone(result_figure)
