from __future__ import annotations

import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path


PROJECT = Path(__file__).resolve().parents[1]
MODULE_PATH = PROJECT / "scripts" / "store.py"
SPEC = importlib.util.spec_from_file_location("skill_help_store_under_test", MODULE_PATH)
assert SPEC and SPEC.loader
STORE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(STORE)


class RawResponse:
    def __init__(self, payload: str | bytes):
        self.payload = payload.encode("utf-8") if isinstance(payload, str) else payload

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self, limit: int | None = None) -> bytes:
        return self.payload if limit is None else self.payload[:limit]


def flight_page(skills: list[dict[str, object]]) -> str:
    flight = "0:{\"skills\":" + json.dumps(skills, separators=(",", ":")) + ",\"totalSkills\":99}"
    return f"<!doctype html><script>self.__next_f.push({json.dumps([1, flight])})</script>"


def current_flight_page(skills: list[dict[str, object]]) -> str:
    flight = "4a:[\"$\",\"$L51\",null,{\"initialSkills\":" + json.dumps(skills, separators=(",", ":")) + ",\"totalSkills\":99}]"
    return f"<!doctype html><script>self.__next_f.push({json.dumps([1, flight])})</script>"


class StoreTests(unittest.TestCase):
    def test_ranked_page_extracts_public_flight_data_and_filters_invalid_records(self) -> None:
        html = flight_page(
            [
                {
                    "source": "vercel-labs/skills",
                    "skillId": "find-skills",
                    "name": "find-skills",
                    "installs": 2500000,
                    "weeklyInstalls": [1, 2, 3],
                    "isOfficial": True,
                },
                {"source": "open.feishu.cn", "skillId": "lark-doc", "name": "lark-doc", "installs": 500},
                {"source": "../escape", "skillId": "bad", "name": "bad", "installs": 9},
            ]
        )

        results = STORE.parse_ranked_page(html, limit=10)

        self.assertEqual([item["id"] for item in results], ["vercel-labs/skills/find-skills", "open.feishu.cn/lark-doc"])
        self.assertEqual(results[0]["weeklyInstalls"], [1, 2, 3])
        self.assertTrue(results[0]["isOfficial"])
        self.assertTrue(results[0]["installable"])
        self.assertFalse(results[1]["installable"])

    def test_current_ranked_page_uses_initial_skills_flight_key(self) -> None:
        html = current_flight_page(
            [{"source": "vercel-labs/skills", "skillId": "find-skills", "name": "find-skills", "installs": 2500000}]
        )

        results = STORE.parse_ranked_page(html, limit=3)

        self.assertEqual([item["name"] for item in results], ["find-skills"])

    def test_trust_labels_use_explicit_official_and_fixed_install_thresholds(self) -> None:
        official = STORE.trust_metadata(True, 1, "owner/repo", "demo")
        popular = STORE.trust_metadata(False, 10000, "owner/repo", "demo")
        community = STORE.trust_metadata(False, 9999, "owner/repo", "demo")
        review = STORE.trust_metadata(False, 99, "owner/repo", "demo")
        incomplete = STORE.trust_metadata(False, 50000, "unknown.example", "demo")

        self.assertEqual(official["trustLabel"], "官方")
        self.assertEqual(popular["trustLabel"], "热门社区")
        self.assertEqual(community["trustLabel"], "社区来源")
        self.assertEqual(review["trustLabel"], "需审查")
        self.assertEqual(incomplete["trustLabel"], "需审查")

    def test_home_uses_fresh_cache_without_network(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            cache = Path(temp) / "store-v1.json"
            cache.write_text(
                json.dumps(
                    {
                        "version": 1,
                        "fetchedAt": 900.0,
                        "views": {"popular": [STORE.normalize_store_skill({"source": "owner/repo", "skillId": "cached", "name": "cached", "installs": 10})], "trending": [], "hot": []},
                        "categories": {},
                        "details": {},
                    }
                ),
                encoding="utf-8",
            )
            calls: list[str] = []
            catalog = STORE.StoreCatalog(cache_path=cache, opener=lambda *_args, **_kwargs: calls.append("network"), now=lambda: 1000.0)

            result = catalog.home()

        self.assertEqual(result["cache"]["status"], "fresh")
        self.assertEqual(result["views"]["popular"][0]["name"], "cached")
        self.assertEqual(calls, [])

    def test_stale_and_historical_cache_return_immediately_then_refresh_atomically(self) -> None:
        for age, expected in ((2000.0, "stale"), (8 * 24 * 60 * 60, "historical")):
            with self.subTest(expected=expected), tempfile.TemporaryDirectory() as temp:
                cache = Path(temp) / "store-v1.json"
                cache.write_text(
                    json.dumps(
                        {
                            "version": 1,
                            "fetchedAt": 1_000_000.0 - age,
                            "views": {"popular": [STORE.normalize_store_skill({"source": "owner/repo", "skillId": "old", "name": "old", "installs": 10})], "trending": [], "hot": []},
                            "categories": {},
                            "details": {},
                        }
                    ),
                    encoding="utf-8",
                )
                queued: list[object] = []

                def opener(request, timeout):
                    self.assertEqual(timeout, 8)
                    return RawResponse(flight_page([{"source": "owner/repo", "skillId": "new", "name": "new", "installs": 20000}]))

                catalog = STORE.StoreCatalog(
                    cache_path=cache,
                    opener=opener,
                    now=lambda: 1_000_000.0,
                    background_runner=queued.append,
                )

                result = catalog.home()
                self.assertEqual(result["cache"]["status"], expected)
                self.assertEqual(result["views"]["popular"][0]["name"], "old")
                self.assertEqual(len(queued), 1)
                queued[0]()
                refreshed = json.loads(cache.read_text(encoding="utf-8"))
                self.assertEqual(refreshed["views"]["popular"][0]["name"], "new")

    def test_corrupt_cache_is_ignored_and_upstream_failure_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            cache = Path(temp) / "store-v1.json"
            cache.write_text("{broken", encoding="utf-8")

            def failing(*_args, **_kwargs):
                raise OSError("offline")

            catalog = STORE.StoreCatalog(cache_path=cache, opener=failing, now=lambda: 1000.0)
            with self.assertRaisesRegex(STORE.StoreUnavailable, "商店暂时不可用"):
                catalog.home()

    def test_category_queries_are_fixed_and_cached(self) -> None:
        calls: list[str] = []

        def searcher(query, limit):
            calls.append(query)
            return [{"id": "owner/repo/react", "name": "react", "source": "owner/repo", "installs": 20000, "url": "https://skills.sh/owner/repo/react"}]

        with tempfile.TemporaryDirectory() as temp:
            catalog = STORE.StoreCatalog(cache_path=Path(temp) / "store.json", searcher=searcher, now=lambda: 1000.0)
            first = catalog.list(category="frontend", limit=12)
            second = catalog.list(category="frontend", limit=12)

        self.assertEqual(first["category"], "frontend")
        self.assertEqual(first["skills"][0]["trustLabel"], "热门社区")
        self.assertEqual(second["skills"], first["skills"])
        self.assertEqual(calls, [STORE.STORE_CATEGORIES[0]["query"]])

    def test_detail_parser_prefers_visible_summary_and_has_meta_fallback(self) -> None:
        visible = "<html><head><meta name=\"description\" content=\"Meta text\"></head><body><h2>Summary</h2><p>Visible summary.</p><ul><li>First use case</li></ul><h2>SKILL.md</h2></body></html>"
        meta_only = "<html><head><meta name=\"description\" content=\"Meta fallback\"></head></html>"

        self.assertEqual(STORE.parse_skill_detail_page(visible)["description"], "Visible summary. First use case")
        self.assertEqual(STORE.parse_skill_detail_page(meta_only)["description"], "Meta fallback")


if __name__ == "__main__":
    unittest.main()
