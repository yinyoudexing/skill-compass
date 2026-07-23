"""真实 Skill 目录元数据的质量契约。"""

from __future__ import annotations

import json
import unittest
from collections import Counter
from pathlib import Path


PROJECT = Path(__file__).resolve().parents[1]
CATALOG_PATH = PROJECT / "scripts" / "summaries.zh.json"
FIXED_CATEGORIES = {"开发与代码", "架构与运维", "数据与 AI", "飞书办公", "内容与设计", "工作流与系统"}
REQUIRED_STRUCTURED = {
    "code-reviewer", "debugging-wizard", "spec-miner", "project-onboarding", "fullstack-guardian",
    "python-pro", "javascript-pro", "typescript-pro", "playwright", "test-master", "api-designer",
    "architecture-designer", "database-optimizer", "devops-engineer", "security-reviewer", "mcp-developer",
    "monitoring-expert", "pandas-pro", "prompt-engineer", "rag-architect", "spark-engineer", "lark-doc",
    "lark-minutes", "lark-im", "lark-calendar", "lark-task", "lark-workflow-meeting-summary", "pdf",
    "archify", "code-documenter", "skill-compass", "skill-help", "feature-forge", "the-fool", "brainstorming",
    "writing-plans", "systematic-debugging", "test-driven-development",
}


class CatalogMetadataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
        cls.structured = {name: value for name, value in cls.catalog.items() if isinstance(value, dict)}

    def test_catalog_has_complete_structured_metadata_and_legacy_strings(self) -> None:
        self.assertGreaterEqual(len(self.catalog), 100)
        self.assertGreaterEqual(len(self.structured), 30)
        self.assertTrue(any(isinstance(value, str) for value in self.catalog.values()))

        coverage = Counter(value.get("category") for value in self.structured.values())
        for category in FIXED_CATEGORIES:
            self.assertGreaterEqual(coverage[category], 2, category)

        for name, metadata in self.structured.items():
            with self.subTest(name=name):
                self.assertIsInstance(metadata.get("summaryZh"), str)
                self.assertTrue(metadata["summaryZh"].strip())
                self.assertIn(metadata.get("category"), FIXED_CATEGORIES)
                for field in ("aliases", "useCases", "examples"):
                    self.assertIsInstance(metadata.get(field), list)
                    self.assertTrue(metadata[field])
                    self.assertTrue(all(isinstance(item, str) and item.strip() for item in metadata[field]))
                self.assertTrue(all(example.startswith("请用 ") for example in metadata["examples"]))
                for field in ("notFor", "related", "tags"):
                    self.assertIsInstance(metadata.get(field), list)
                    self.assertTrue(all(isinstance(item, str) and item.strip() for item in metadata[field]))
                self.assertGreaterEqual(len(metadata["notFor"]), 1)
                self.assertGreaterEqual(len(metadata["related"]), 1)
                self.assertGreaterEqual(len(metadata["tags"]), 2)
                self.assertIsInstance(metadata.get("featured"), bool)
                self.assertTrue(all(target in self.catalog for target in metadata["related"]))

    def test_featured_catalog_entries_are_actionable(self) -> None:
        featured = {name: value for name, value in self.structured.items() if value["featured"]}
        self.assertGreaterEqual(len(featured), 12)
        for name, metadata in featured.items():
            with self.subTest(name=name):
                self.assertGreaterEqual(len(metadata["aliases"]), 2)
                self.assertGreaterEqual(len(metadata["useCases"]), 2)
                self.assertGreaterEqual(len(metadata["examples"]), 2)
                self.assertGreaterEqual(len(metadata["related"]), 1)
                self.assertGreaterEqual(len(metadata["tags"]), 2)
                self.assertGreaterEqual(len(metadata["notFor"]), 1)
                self.assertTrue(all(example.startswith("请用 ") for example in metadata["examples"]))

    def test_high_frequency_skills_use_manual_metadata(self) -> None:
        self.assertTrue(REQUIRED_STRUCTURED.issubset(self.structured))

    def test_public_product_metadata_uses_skill_compass_as_the_primary_name(self) -> None:
        metadata = self.structured["skill-compass"]

        self.assertIn("Skill Compass", metadata["summaryZh"])
        self.assertTrue(any("skill-compass" in example for example in metadata["examples"]))
        self.assertIn("skill-help", metadata["aliases"])


if __name__ == "__main__":
    unittest.main()
