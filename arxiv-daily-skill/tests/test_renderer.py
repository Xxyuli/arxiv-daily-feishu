import sys
import unittest
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPT_DIR))

from models import AnalysisSection, DateRange, PaperAnalysis, PaperRecord, RunManifest, RunRequest, TopicSpec
from report_renderer import render_feishu_payload, render_markdown


class RendererTests(unittest.TestCase):
    def test_payload_groups_papers_by_date(self):
        request = RunRequest(
            feishu_doc_url="https://example.feishu.cn/docx/abc",
            topic_raw="vla",
            date="2026-03-18",
            last_n_days=None,
            max_papers=None,
            categories=["cs.CV"],
            default_keywords=["vla"],
            output_root="/tmp",
            auto_open_auth_browser=True,
        )
        manifest = RunManifest(
            run_id="run-1",
            title="2026-03-18",
            request=request,
            topic=TopicSpec(raw="vla", keywords=["vla"], slug="vla"),
            date_range=DateRange(start="2026-03-17", end="2026-03-18", mode="last_n_days"),
            stats={"run_overview": "overview"},
        )
        manifest.papers = [
            PaperRecord(
                arxiv_id="2501.00001",
                title="Paper A",
                authors=["Alice"],
                abstract="Abstract A",
                categories=["cs.CV"],
                published_date="2026-03-18",
                score=0.9,
                image_type="main_figure",
                image_path="/tmp/a.png",
                result_image_type="key_result",
                result_image_path="/tmp/a-result.png",
                result_image_caption="Result Caption A",
                analysis=PaperAnalysis(
                    paper_intro="Intro A",
                    image_caption="Caption A",
                    sections=[AnalysisSection(title="Method", type="paragraph", content="Method A")],
                ),
            ),
            PaperRecord(
                arxiv_id="2501.00002",
                title="Paper B",
                authors=["Bob"],
                abstract="Abstract B",
                categories=["cs.CV"],
                published_date="2026-03-17",
                score=0.8,
                analysis=PaperAnalysis(
                    paper_intro="Intro B",
                    sections=[AnalysisSection(title="Results", type="bullet_list", items=["Item 1", "Item 2"])],
                ),
            ),
        ]

        payload = render_feishu_payload(manifest)
        self.assertEqual(payload["title"], "2026-03-18")
        headings = [block["text"]["content"] for block in payload["content"] if block["tag"] == "heading"]
        self.assertIn("2026-03-18", headings)
        self.assertIn("2026-03-17", headings)
        image_blocks = [block for block in payload["content"] if block["tag"] == "image"]
        self.assertEqual(len(image_blocks), 2)
        self.assertEqual(image_blocks[0]["source_path"], "/tmp/a.png")
        self.assertEqual(image_blocks[1]["source_path"], "/tmp/a-result.png")

    def test_list_only_payload_contains_only_paper_links(self):
        request = RunRequest(
            feishu_doc_url="https://example.feishu.cn/docx/abc",
            topic_raw="vla",
            date="2026-03-18",
            last_n_days=None,
            max_papers=None,
            categories=["cs.CV"],
            default_keywords=["vla"],
            output_root="/tmp",
            auto_open_auth_browser=True,
            list_only=True,
        )
        manifest = RunManifest(
            run_id="run-1",
            title="2026-03-18",
            request=request,
            topic=TopicSpec(raw="vla", keywords=["vla"], slug="vla"),
            date_range=DateRange(start="2026-03-18", end="2026-03-18", mode="today_visible"),
            stats={"run_overview": "overview"},
        )
        manifest.papers = [
            PaperRecord(
                arxiv_id="2501.00001",
                title="Paper A",
                authors=["Alice"],
                abstract="Abstract A",
                categories=["cs.CV"],
                published_date="2026-03-18",
                score=0.9,
                image_path="/tmp/a.png",
                analysis=PaperAnalysis(
                    paper_intro="Intro A",
                    sections=[AnalysisSection(title="Method", type="paragraph", content="Method A")],
                ),
            ),
        ]

        payload = render_feishu_payload(manifest)
        markdown = render_markdown(manifest)

        tags = [block["tag"] for block in payload["content"]]
        headings = [block["text"]["content"] for block in payload["content"] if block["tag"] == "heading"]
        self.assertEqual(tags, ["header", "divider", "heading", "bullet_list"])
        self.assertEqual(headings, ["📋 论文清单"])
        self.assertNotIn("逐篇分析", markdown)
        self.assertNotIn("Intro A", markdown)
        self.assertNotIn("/tmp/a.png", markdown)


if __name__ == "__main__":
    unittest.main()
