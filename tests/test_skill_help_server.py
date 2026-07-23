"""面向 Skill Help 扩展元数据与静态资源能力的契约测试。"""

from __future__ import annotations

import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


PROJECT = Path(__file__).resolve().parents[1]
SERVER_PATH = PROJECT / "scripts" / "skill-help-server.py"
SPEC = importlib.util.spec_from_file_location("skill_help_server_under_test", SERVER_PATH)
assert SPEC and SPEC.loader
SERVER = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = SERVER
SPEC.loader.exec_module(SERVER)

FIXED_CATEGORIES = {"开发与代码", "架构与运维", "数据与 AI", "飞书办公", "内容与设计", "工作流与系统"}


def tearDownModule() -> None:
    """Avoid retaining the dynamically loaded server between test discovery runs."""
    sys.modules.pop(SPEC.name, None)


def write_skill(root: Path, directory: str, *, name: str, description: str) -> Path:
    skill_dir = root / directory
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(
        f"---\nname: {name}\ndescription: {description}\n---\n# {name}\n",
        encoding="utf-8",
    )
    return skill_dir


class SkillHelpServerContractTests(unittest.TestCase):
    def scan_in(self, roots: list[Path], summaries: Path) -> list[dict[str, object]]:
        with patch.object(SERVER, "DEFAULT_ROOTS", roots), patch.object(SERVER, "SUMMARIES_PATH", summaries):
            return [SERVER.skill_to_dict(skill) for skill in SERVER.scan_skills()]

    def invoke_handler(
        self,
        method: str,
        path: str,
        *,
        request_headers: dict[str, str] | None = None,
        body: bytes = b"",
    ) -> tuple[int, dict[str, str], bytes]:
        handler = object.__new__(SERVER.Handler)
        handler.path = path
        handler.headers = dict(request_headers or {})
        if body:
            handler.headers.setdefault("Content-Length", str(len(body)))
        handler.rfile = io.BytesIO(body)
        handler.client_address = ("127.0.0.1", 50000)
        statuses: list[int] = []
        headers: dict[str, str] = {}
        handler.send_response = statuses.append
        handler.send_header = lambda key, value: headers.__setitem__(key, value)
        handler.end_headers = lambda: None
        handler.wfile = io.BytesIO()
        getattr(SERVER.Handler, f"do_{method}")(handler)
        return statuses[-1], headers, handler.wfile.getvalue()

    def test_frontmatter_supports_yaml_description_forms_and_rejects_unclosed_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            folded = base / "folded.md"
            folded.write_text(
                "---\nname: folded\ndescription: >\n  Use when reviewing APIs:\n  ensure versioning.\n---\n",
                encoding="utf-8",
            )
            literal = base / "literal.md"
            literal.write_text(
                "---\nname: literal\ndescription: |\n  Use when reviewing APIs:\n  preserve line breaks.\n---\n",
                encoding="utf-8",
            )
            quoted = base / "quoted.md"
            quoted.write_text('---\nname: quoted\ndescription: "Use when API: contracts need review"\n---\n', encoding="utf-8")
            unclosed = base / "unclosed.md"
            unclosed.write_text("---\nname: unclosed\ndescription: unfinished\n", encoding="utf-8")

            self.assertEqual(SERVER.read_frontmatter(folded)["description"], "Use when reviewing APIs: ensure versioning.")
            self.assertEqual(SERVER.read_frontmatter(literal)["description"], "Use when reviewing APIs:\npreserve line breaks.")
            self.assertEqual(SERVER.read_frontmatter(quoted)["description"], "Use when API: contracts need review")
            self.assertEqual(SERVER.read_frontmatter(unclosed), {})

            for indicator, expected in ((">-", "first second"), (">+", "first second"), ("|-", "first\nsecond"), ("|+", "first\nsecond")):
                variant = base / f"variant-{indicator.replace('|', 'literal').replace('>', 'folded')}.md"
                variant.write_text(f"---\ndescription: {indicator}\n  first\n  second\n---\n", encoding="utf-8")
                self.assertEqual(SERVER.read_frontmatter(variant)["description"], expected)

    def test_root_and_bin_environment_variables_follow_cli_colon_semantics(self) -> None:
        with patch.dict(os.environ, {"SKILL_HELP_ROOTS": "/tmp/one:/tmp/two", "SKILL_HELP_BIN_DIRS": "/tmp/bin-one:/tmp/bin-two"}, clear=False):
            roots = SERVER.paths_from_environment("SKILL_HELP_ROOTS", [Path("/default/root")])
            bin_dirs = SERVER.paths_from_environment("SKILL_HELP_BIN_DIRS", [Path("/default/bin")])
            all_roots = SERVER.configured_skill_roots(include_all=True)

        self.assertEqual(roots, [Path("/tmp/one"), Path("/tmp/two")])
        self.assertEqual(bin_dirs, [Path("/tmp/bin-one"), Path("/tmp/bin-two")])
        self.assertEqual(all_roots, [Path("/tmp/one"), Path("/tmp/two")])

    def test_skill_compass_environment_variables_take_precedence_with_legacy_fallback(self) -> None:
        with patch.dict(
            os.environ,
            {
                "SKILL_COMPASS_ROOTS": "/new/one:/new/two",
                "SKILL_HELP_ROOTS": "/legacy/root",
                "SKILL_COMPASS_BIN_DIRS": "/new/bin",
                "SKILL_HELP_BIN_DIRS": "/legacy/bin",
            },
            clear=True,
        ):
            roots = SERVER.compatible_paths_from_environment(
                "SKILL_COMPASS_ROOTS",
                "SKILL_HELP_ROOTS",
                [Path("/default/root")],
            )
            bin_dirs = SERVER.compatible_paths_from_environment(
                "SKILL_COMPASS_BIN_DIRS",
                "SKILL_HELP_BIN_DIRS",
                [Path("/default/bin")],
            )

        self.assertEqual(roots, [Path("/new/one"), Path("/new/two")])
        self.assertEqual(bin_dirs, [Path("/new/bin")])

        with patch.dict(os.environ, {"SKILL_HELP_ROOTS": "/legacy/one:/legacy/two"}, clear=True):
            roots = SERVER.compatible_paths_from_environment(
                "SKILL_COMPASS_ROOTS",
                "SKILL_HELP_ROOTS",
                [Path("/default/root")],
            )

        self.assertEqual(roots, [Path("/legacy/one"), Path("/legacy/two")])

    def test_personal_metadata_overrides_merge_without_discarding_builtin_fields(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            builtin = base / "summaries.zh.json"
            local = base / "summaries.local.zh.json"
            builtin.write_text(
                json.dumps(
                    {
                        "api-designer": {
                            "summaryZh": "设计 API",
                            "category": "架构与运维",
                            "aliases": ["接口设计"],
                            "tags": ["OpenAPI"],
                        },
                        "legacy": "内置旧格式",
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            local.write_text(
                json.dumps(
                    {
                        "api-designer": {
                            "summaryZh": "我的 API 设计备注",
                            "aliases": ["订单接口"],
                        },
                        "legacy": {"summaryZh": "本地覆盖旧格式", "featured": True},
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            with patch.object(SERVER, "SUMMARIES_PATH", builtin), patch.object(SERVER, "LOCAL_SUMMARIES_PATH", local):
                summaries = SERVER.load_summaries()

        self.assertEqual(summaries["api-designer"]["summaryZh"], "我的 API 设计备注")
        self.assertEqual(summaries["api-designer"]["category"], "架构与运维")
        self.assertEqual(summaries["api-designer"]["aliases"], ["订单接口"])
        self.assertEqual(summaries["api-designer"]["tags"], ["OpenAPI"])
        self.assertEqual(summaries["legacy"], {"summaryZh": "本地覆盖旧格式", "featured": True})

    def test_legacy_string_and_structured_metadata_are_both_supported(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            root = base / "skills"
            write_skill(root, "legacy", name="legacy", description="Use when maintaining an old service")
            write_skill(root, "structured", name="structured", description="Use when designing an API")
            summaries = base / "summaries.json"
            summaries.write_text(
                json.dumps(
                    {
                        "legacy": "旧版中文摘要仍可用",
                        "structured": {
                            "summaryZh": "设计接口与资源模型",
                            "category": "架构与运维",
                            "aliases": ["api 设计"],
                            "useCases": ["设计 REST API"],
                            "notFor": ["编写前端组件"],
                            "examples": ["请用 structured 设计订单 API"],
                            "related": ["api-designer"],
                            "tags": ["REST", "OpenAPI"],
                        },
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            skills = {item["name"]: item for item in self.scan_in([root], summaries)}

        self.assertEqual(skills["legacy"]["summaryZh"], "旧版中文摘要仍可用")
        self.assertEqual(skills["structured"]["summaryZh"], "设计接口与资源模型")
        self.assertEqual(skills["structured"]["category"], "架构与运维")
        self.assertEqual(skills["structured"]["aliases"], ["api 设计"])
        self.assertEqual(skills["structured"]["useCases"], ["设计 REST API"])
        self.assertEqual(skills["structured"]["notFor"], ["编写前端组件"])
        self.assertEqual(skills["structured"]["examples"], ["请用 structured 设计订单 API"])
        self.assertEqual(skills["structured"]["related"], ["api-designer"])
        self.assertEqual(skills["structured"]["tags"], ["REST", "OpenAPI"])
        self.assertEqual(skills["structured"]["metadataStatus"], "provided")

    def test_missing_metadata_is_derived_using_one_of_six_fixed_categories(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            root = base / "skills"
            write_skill(root, "new-skill", name="new-skill", description="Use when reviewing Python tests")
            summaries = base / "summaries.json"
            summaries.write_text("{}", encoding="utf-8")
            skill = self.scan_in([root], summaries)[0]

        self.assertTrue({"category", "metadataStatus", "useCases"}.issubset(skill))
        self.assertIn(skill["category"], FIXED_CATEGORIES)
        self.assertEqual(skill["metadataStatus"], "derived")
        self.assertTrue(skill["useCases"])

    def test_structured_metadata_overrides_only_the_fields_it_provides(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            root = base / "skills"
            write_skill(root, "partial", name="partial", description="Use when reviewing Python tests")
            summaries = base / "summaries.json"
            summaries.write_text(
                json.dumps({"partial": {"summaryZh": "人工维护的测试审查摘要", "aliases": ["测试巡检"]}}, ensure_ascii=False),
                encoding="utf-8",
            )
            skill = self.scan_in([root], summaries)[0]

        self.assertEqual(skill["summaryZh"], "人工维护的测试审查摘要")
        self.assertEqual(skill["aliases"], ["测试巡检"])
        self.assertEqual(skill["category"], "开发与代码")
        self.assertEqual(skill["useCases"], [SERVER.fallback_summary("partial", "Use when reviewing Python tests")])
        self.assertEqual(skill["examples"], ["请用 partial 帮助我处理相关工作"])
        self.assertEqual(skill["metadataStatus"], "provided")

    def test_empty_or_invalid_structured_metadata_remains_derived(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            root = base / "skills"
            write_skill(root, "empty", name="empty", description="Use when reviewing Python tests")
            write_skill(root, "invalid", name="invalid", description="Use when reviewing Python tests")
            summaries = base / "summaries.json"
            summaries.write_text(
                json.dumps(
                    {
                        "empty": {},
                        "invalid": {"summaryZh": "", "category": "不在固定分类", "aliases": [42], "useCases": "not a list"},
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            skills = {skill["name"]: skill for skill in self.scan_in([root], summaries)}

        self.assertEqual(skills["empty"]["metadataStatus"], "derived")
        self.assertEqual(skills["invalid"]["metadataStatus"], "derived")
        self.assertTrue(skills["invalid"]["useCases"])

    def test_scanned_skill_keeps_legacy_fields_and_adds_discovery_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            root = base / "skills"
            write_skill(root, "demo", name="demo", description="Use when demonstrating metadata")
            summaries = base / "summaries.json"
            summaries.write_text("{}", encoding="utf-8")
            skill = self.scan_in([root], summaries)[0]

        legacy = {"name", "description", "summaryZh", "root", "path", "commands", "trigger", "updatedAt"}
        added = {"id", "category", "aliases", "useCases", "notFor", "examples", "related", "tags", "metadataStatus"}
        self.assertTrue(legacy.issubset(skill))
        self.assertTrue(added.issubset(skill))

    def test_same_skill_name_in_different_roots_has_distinct_stable_ids(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            first, second = base / "one", base / "two"
            write_skill(first, "shared", name="shared", description="Use when first")
            write_skill(second, "shared", name="shared", description="Use when second")
            summaries = base / "summaries.json"
            summaries.write_text("{}", encoding="utf-8")
            first_scan = self.scan_in([first, second], summaries)
            second_scan = self.scan_in([first, second], summaries)

        self.assertEqual([skill["name"] for skill in first_scan], ["shared", "shared"])
        self.assertTrue(all("id" in skill for skill in first_scan))
        first_ids = {skill["path"]: skill["id"] for skill in first_scan}
        second_ids = {skill["path"]: skill["id"] for skill in second_scan}
        self.assertEqual(first_ids, second_ids)
        self.assertNotEqual(first_scan[0]["id"], first_scan[1]["id"])

    def test_same_name_within_one_root_has_deterministic_directory_suffixes(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            root = base / "skills"
            write_skill(root, "zeta", name="duplicate", description="Use when second")
            write_skill(root, "alpha", name="duplicate", description="Use when first")
            summaries = base / "summaries.json"
            summaries.write_text("{}", encoding="utf-8")
            first_scan = self.scan_in([root], summaries)
            second_scan = self.scan_in([root], summaries)

        self.assertEqual([item["path"].rsplit("/", 1)[-1] for item in first_scan], ["alpha", "zeta"])
        self.assertEqual([item["id"] for item in first_scan], [item["id"] for item in second_scan])
        self.assertEqual(len({item["id"] for item in first_scan}), 2)
        self.assertTrue(all(item["id"].endswith(f":{item['path'].rsplit('/', 1)[-1]}") for item in first_scan))

    def test_signature_changes_when_metadata_or_static_resource_changes(self) -> None:
        self.assertTrue(hasattr(SERVER, "STATIC_DIR"), "signature must include static resources")
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            root, static = base / "skills", base / "static"
            write_skill(root, "demo", name="demo", description="Use when demonstrating signatures")
            summaries = base / "summaries.json"
            summaries.write_text(json.dumps({"demo": "短"}), encoding="utf-8")
            static.mkdir()
            resource = static / "search.mjs"
            resource.write_text("export const version = 1;", encoding="utf-8")

            with patch.object(SERVER, "DEFAULT_ROOTS", [root]), patch.object(SERVER, "SUMMARIES_PATH", summaries), patch.object(SERVER, "STATIC_DIR", static):
                before = SERVER.signature()
                summaries.write_text(json.dumps({"demo": "内容更长的第二版 metadata"}), encoding="utf-8")
                os.utime(summaries, ns=(1_700_000_000_123_456_000, 1_700_000_000_123_456_000))
                after_metadata = SERVER.signature()
                resource.write_text("export const version = 2; export const longerContent = 'static resource changed';", encoding="utf-8")
                os.utime(resource, ns=(1_700_000_000_987_654_000, 1_700_000_000_987_654_000))
                after_static = SERVER.signature()

        self.assertNotEqual(before, after_metadata)
        self.assertNotEqual(after_metadata, after_static)

    def test_signature_reuses_cached_unchanged_file_content(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            root, static = base / "skills", base / "static"
            write_skill(root, "demo", name="demo", description="Use when demonstrating signatures")
            summaries = base / "summaries.json"
            summaries.write_text(json.dumps({"demo": "短"}), encoding="utf-8")
            static.mkdir()
            (static / "search.mjs").write_text("export const version = 1;", encoding="utf-8")
            original_read_bytes = Path.read_bytes
            reads = 0

            def count_reads(path: Path) -> bytes:
                nonlocal reads
                reads += 1
                return original_read_bytes(path)

            with patch.object(SERVER, "DEFAULT_ROOTS", [root]), patch.object(SERVER, "SUMMARIES_PATH", summaries), patch.object(SERVER, "STATIC_DIR", static), patch.object(Path, "read_bytes", new=count_reads):
                first = SERVER.signature()
                reads_after_first = reads
                second = SERVER.signature()

        self.assertEqual(first, second)
        self.assertGreater(reads_after_first, 0)
        self.assertEqual(reads, reads_after_first)

    def test_cached_file_retries_when_content_changes_during_read(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "race.txt"
            path.write_bytes(b"old")
            os.utime(path, ns=(1_700_000_000_000_000_000, 1_700_000_000_000_000_000))
            original_read_bytes = Path.read_bytes
            replaced = False

            def replace_after_old_read(candidate: Path) -> bytes:
                nonlocal replaced
                content = original_read_bytes(candidate)
                if candidate == path and not replaced:
                    replaced = True
                    path.write_bytes(b"new")
                    os.utime(path, ns=(1_700_000_000_001_000_000, 1_700_000_000_001_000_000))
                return content

            with patch.object(Path, "read_bytes", new=replace_after_old_read):
                _, cached = SERVER.cached_file(path)
                _, repeated = SERVER.cached_file(path)

        self.assertEqual(cached.content, b"new")
        self.assertEqual(repeated.content, b"new")

    def test_large_wrappers_are_not_read_and_file_cache_keeps_one_version_per_path(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            bin_dir = base / "bin"
            bin_dir.mkdir()
            wrapper = bin_dir / "large-wrapper"
            wrapper.write_bytes(b"x" * 131_073)
            wrapper.chmod(0o755)
            original_read_bytes = Path.read_bytes
            read_paths: list[Path] = []

            def record_reads(path: Path) -> bytes:
                read_paths.append(path)
                return original_read_bytes(path)

            with patch.object(SERVER, "BIN_DIRS", [bin_dir]), patch.object(Path, "read_bytes", new=record_reads):
                SERVER.build_wrapper_index()

            tracked = base / "tracked.txt"
            tracked.write_bytes(b"one")
            os.utime(tracked, ns=(1_700_000_000_000_000_000, 1_700_000_000_000_000_000))
            SERVER.cached_file(tracked)
            tracked.write_bytes(b"two")
            os.utime(tracked, ns=(1_700_000_000_002_000_000, 1_700_000_000_002_000_000))
            SERVER.cached_file(tracked)
            with SERVER._FILE_CACHE_LOCK:
                cached_keys = [key for key in SERVER._FILE_CACHE if key == str(tracked)]

        self.assertNotIn(wrapper, read_paths)
        self.assertEqual(len(cached_keys), 1)

    def test_static_asset_resolution_rejects_traversal_and_sets_javascript_mime_type(self) -> None:
        self.assertTrue(hasattr(SERVER, "resolve_static_asset"), "static assets need a safe resolver")
        with tempfile.TemporaryDirectory() as temp:
            static = Path(temp) / "static"
            static.mkdir()
            asset = static / "search.mjs"
            asset.write_text("export const search = () => [];", encoding="utf-8")
            outside = Path(temp) / "outside.mjs"
            outside.write_text("export const secret = true;", encoding="utf-8")
            with patch.object(SERVER, "STATIC_DIR", static):
                self.assertIsNone(SERVER.resolve_static_asset("/static/../summaries.zh.json"))
                self.assertIsNone(SERVER.resolve_static_asset("/static/%2e%2e/summaries.zh.json"))
                self.assertIsNone(SERVER.resolve_static_asset("/static//etc/passwd"))
                try:
                    (static / "escape.mjs").symlink_to(outside)
                except OSError as error:
                    self.skipTest(f"symbolic links are unavailable on this platform: {error}")
                self.assertIsNone(SERVER.resolve_static_asset("/static/escape.mjs"))
                resolved = SERVER.resolve_static_asset("/static/search.mjs")

        self.assertIsNotNone(resolved)
        path, mime_type = resolved
        self.assertEqual(path.name, "search.mjs")
        self.assertEqual(mime_type, "application/javascript; charset=utf-8")

    def test_http_errors_methods_and_html_csp_are_browser_safe(self) -> None:
        status, headers, body = self.invoke_handler("GET", "/unknown")
        self.assertEqual(status, 404)
        self.assertEqual(headers["Content-Type"], "application/json; charset=utf-8")
        self.assertEqual(json.loads(body), {"error": "not_found"})
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(headers["Cache-Control"], "no-store")

        static_status, static_headers, static_body = self.invoke_handler("GET", "/static/missing.mjs")
        self.assertEqual(static_status, 404)
        self.assertEqual(static_headers["Content-Type"], "application/json; charset=utf-8")
        self.assertEqual(json.loads(static_body), {"error": "not_found"})

        root_status, root_headers, _ = self.invoke_handler("GET", "/")
        self.assertEqual(root_status, 200)
        self.assertEqual(
            root_headers["Content-Security-Policy"],
            "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; base-uri 'none'; object-src 'none'; frame-ancestors 'none'",
        )

        head_status, head_headers, head_body = self.invoke_handler("HEAD", "/health")
        self.assertEqual(head_status, 200)
        self.assertEqual(head_headers["Content-Type"], "application/json; charset=utf-8")
        self.assertEqual(head_body, b"")

        post_status, post_headers, post_body = self.invoke_handler("POST", "/api/skills")
        self.assertEqual(post_status, 405)
        self.assertEqual(post_headers["Content-Type"], "application/json; charset=utf-8")
        self.assertEqual(json.loads(post_body), {"error": "method_not_allowed"})
        self.assertEqual(post_headers.get("Allow"), "GET, HEAD")

        for method in ("PUT", "DELETE", "PATCH", "OPTIONS"):
            status, method_headers, method_body = self.invoke_handler(method, "/api/skills")
            self.assertEqual(status, 405)
            self.assertEqual(method_headers["Content-Type"], "application/json; charset=utf-8")
            self.assertEqual(method_headers["X-Content-Type-Options"], "nosniff")
            self.assertEqual(method_headers["Cache-Control"], "no-store")
            self.assertEqual(method_headers["Allow"], "GET, HEAD")
            self.assertEqual(json.loads(method_body), {"error": "method_not_allowed"})

    def test_static_html_does_not_embed_api_data_and_api_uses_browser_safe_json_content_type(self) -> None:
        dangerous = '<img src=x onerror="window.__pwned=1">'
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            root = base / "skills"
            write_skill(root, "danger", name=dangerous, description=dangerous)
            summaries = base / "summaries.json"
            summaries.write_text(json.dumps({dangerous: dangerous}), encoding="utf-8")
            with patch.object(SERVER, "DEFAULT_ROOTS", [root]), patch.object(SERVER, "SUMMARIES_PATH", summaries):
                page = SERVER.html_page()
                handler = object.__new__(SERVER.Handler)
                handler.path = "/api/skills"
                headers: dict[str, str] = {}
                handler.send_response = lambda _status: None
                handler.send_header = lambda key, value: headers.__setitem__(key, value)
                handler.end_headers = lambda: None
                handler.wfile = io.BytesIO()
                SERVER.Handler.do_GET(handler)
                payload = json.loads(handler.wfile.getvalue().decode("utf-8"))
                content_type = headers.get("Content-Type")
                nosniff = headers.get("X-Content-Type-Options")

        self.assertNotIn(dangerous, page)
        self.assertNotIn("const skills =", page)
        self.assertEqual(content_type, "application/json; charset=utf-8")
        self.assertEqual(nosniff, "nosniff")
        self.assertEqual(payload["skills"][0]["name"], dangerous)

    def test_session_agents_discovery_and_management_metadata_contracts(self) -> None:
        lock = {
            "version": 3,
            "skills": {
                "demo": {
                    "source": "owner/repo",
                    "installedAt": "2026-01-01T00:00:00Z",
                    "updatedAt": "2026-02-01T00:00:00Z",
                    "skillFolderHash": "abc",
                }
            },
        }
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            root = base / "skills"
            write_skill(root, "demo", name="demo", description="Use when demonstrating management")
            summaries = base / "summaries.json"
            summaries.write_text("{}", encoding="utf-8")
            agents = [{"id": "codex", "name": "Codex", "detected": True, "available": True, "default": True}]
            remote = [{"id": "owner/repo/demo", "name": "demo", "source": "owner/repo", "installs": 12, "url": "https://skills.sh/owner/repo/demo"}]
            with (
                patch.object(SERVER, "DEFAULT_ROOTS", [root]),
                patch.object(SERVER, "SUMMARIES_PATH", summaries),
                patch.object(SERVER, "load_skill_lock", return_value=lock),
                patch.object(SERVER, "detect_agents", return_value=agents),
                patch.object(SERVER, "discover_skills", return_value=remote),
                patch.object(SERVER, "check_update_statuses", return_value={"demo": "available"}) as update_check,
            ):
                session_status, _, session_body = self.invoke_handler("GET", "/api/session")
                agents_status, _, agents_body = self.invoke_handler("GET", "/api/agents")
                discover_status, _, discover_body = self.invoke_handler("GET", "/api/discover?q=demo&limit=8")
                skills_status, _, skills_body = self.invoke_handler("GET", "/api/skills")
                updated_status, _, updated_body = self.invoke_handler("GET", "/api/skills?updates=1")

        session = json.loads(session_body)
        self.assertEqual(session_status, 200)
        self.assertGreaterEqual(len(session["csrfToken"]), 32)
        self.assertEqual(session["capabilities"]["cliVersion"], "1.5.9")
        self.assertEqual(agents_status, 200)
        self.assertEqual(json.loads(agents_body)["agents"], agents)
        self.assertEqual(discover_status, 200)
        discovered = json.loads(discover_body)["skills"]
        self.assertEqual(discovered[0]["name"], "demo")
        self.assertEqual(discovered[0]["source"], "owner/repo")
        self.assertEqual(discovered[0]["installs"], 12)
        self.assertEqual(discovered[0]["trustLabel"], "需审查")
        self.assertEqual(skills_status, 200)
        management = json.loads(skills_body)["skills"][0]["management"]
        self.assertTrue(management["managed"])
        self.assertEqual(management["source"], "owner/repo")
        self.assertEqual(updated_status, 200)
        self.assertEqual(json.loads(updated_body)["skills"][0]["management"]["updateStatus"], "available")
        update_check.assert_called_once_with(lock)

    def test_store_apis_decorate_results_and_validate_queries(self) -> None:
        class FakeStoreCatalog:
            def home(self):
                return {
                    "views": {"popular": [{"id": "owner/repo/demo", "skillId": "demo", "name": "demo", "source": "owner/repo", "installs": 20000}], "trending": [], "hot": []},
                    "categories": [{"id": "frontend", "label": "前端开发"}],
                    "cache": {"status": "fresh", "fetchedAt": "2026-07-23T00:00:00Z", "ageSeconds": 0},
                }

            def list(self, **kwargs):
                if kwargs.get("category") == "unknown":
                    raise SERVER.StoreValidationError("未知商店分类")
                return {"view": kwargs.get("view"), "category": kwargs.get("category"), "skills": [{"id": "other/repo/demo", "skillId": "demo", "name": "demo", "source": "other/repo", "installs": 5}], "cache": {"status": "stale"}}

            def detail(self, skill_id):
                return {"id": skill_id, "source": "owner/repo", "skillId": "demo", "description": "远程摘要", "cache": {"status": "fresh"}}

        installed = {("owner/repo", "demo"): "agents:demo"}
        with (
            patch.object(SERVER, "STORE_CATALOG", FakeStoreCatalog()),
            patch.object(SERVER, "installed_remote_index", return_value=installed),
        ):
            home_status, _, home_body = self.invoke_handler("GET", "/api/store/home")
            list_status, _, list_body = self.invoke_handler("GET", "/api/store/list?view=popular&limit=6")
            detail_status, _, detail_body = self.invoke_handler("GET", "/api/store/detail?id=owner/repo/demo")
            invalid_status, _, invalid_body = self.invoke_handler("GET", "/api/store/list?category=unknown")

        home = json.loads(home_body)
        listed = json.loads(list_body)
        detail = json.loads(detail_body)
        self.assertEqual(home_status, 200)
        self.assertTrue(home["views"]["popular"][0]["installed"])
        self.assertEqual(home["views"]["popular"][0]["installedId"], "agents:demo")
        self.assertEqual(home["views"]["popular"][0]["trustLabel"], "热门社区")
        self.assertEqual(list_status, 200)
        self.assertFalse(listed["skills"][0]["installed"])
        self.assertEqual(detail_status, 200)
        self.assertEqual(detail["description"], "远程摘要")
        self.assertEqual(invalid_status, 422)
        self.assertEqual(json.loads(invalid_body)["error"], "store_validation_error")

    def test_discovery_install_match_uses_source_and_skill_name(self) -> None:
        raw = [
            {"id": "owner/repo/demo", "skillId": "demo", "name": "demo", "source": "owner/repo", "installs": 12000},
            {"id": "other/repo/demo", "skillId": "demo", "name": "demo", "source": "other/repo", "installs": 12000},
        ]
        decorated = SERVER.decorate_store_skills(raw, {("owner/repo", "demo"): "agents:demo"})

        self.assertTrue(decorated[0]["installed"])
        self.assertEqual(decorated[0]["installedId"], "agents:demo")
        self.assertFalse(decorated[1]["installed"])

    def test_mutating_apis_require_same_origin_json_and_csrf_then_use_two_phase_contract(self) -> None:
        class FakeCoordinator:
            def __init__(self):
                self.previews = []

            def preview(self, action, payload, _skills):
                self.previews.append((action, payload))
                return {"previewToken": "preview-token", "action": action, "audit": {"level": "low"}}

            def execute(self, token, confirmed_risk=False):
                self.executed = (token, confirmed_risk)
                return {"operationId": "op-1", "status": "queued"}

            def operation(self, operation_id):
                return {"id": operation_id, "status": "completed", "progress": 100}

            def backups(self):
                return [{"id": "backup-1", "sizeBytes": 12}]

        coordinator = FakeCoordinator()
        payload = json.dumps({"action": "install", "source": "owner/repo", "skill": "demo", "agents": ["codex"]}).encode()
        base_headers = {
            "Host": f"127.0.0.1:{SERVER.PORT}",
            "Content-Type": "application/json",
            "X-Skill-Help-CSRF": SERVER.CSRF_TOKEN,
        }
        with patch.object(SERVER, "COORDINATOR", coordinator):
            forbidden_status, _, forbidden_body = self.invoke_handler(
                "POST", "/api/operations/preview", request_headers=base_headers, body=payload
            )
            valid_headers = {**base_headers, "Origin": f"http://127.0.0.1:{SERVER.PORT}"}
            preview_status, _, preview_body = self.invoke_handler(
                "POST", "/api/operations/preview", request_headers=valid_headers, body=payload
            )
            execute_status, _, execute_body = self.invoke_handler(
                "POST",
                "/api/operations/execute",
                request_headers=valid_headers,
                body=json.dumps({"previewToken": "preview-token", "confirmedRisk": True}).encode(),
            )
            operation_status, _, operation_body = self.invoke_handler("GET", "/api/operations/op-1")
            backups_status, _, backups_body = self.invoke_handler("GET", "/api/backups")

        self.assertEqual(forbidden_status, 403)
        self.assertEqual(json.loads(forbidden_body)["error"], "forbidden_origin")
        self.assertEqual(preview_status, 200)
        self.assertEqual(json.loads(preview_body)["previewToken"], "preview-token")
        self.assertEqual(coordinator.previews, [("install", {"source": "owner/repo", "skill": "demo", "agents": ["codex"]})])
        self.assertEqual(execute_status, 202)
        self.assertEqual(json.loads(execute_body)["operationId"], "op-1")
        self.assertEqual(coordinator.executed, ("preview-token", True))
        self.assertEqual(operation_status, 200)
        self.assertEqual(json.loads(operation_body)["status"], "completed")
        self.assertEqual(backups_status, 200)
        self.assertEqual(json.loads(backups_body)["backups"][0]["id"], "backup-1")

    def test_manual_install_preview_returns_structured_422_details(self) -> None:
        details = {
            "reason": "file_too_large",
            "source": "owner/repo",
            "skill": "toolkit",
            "commit": "a" * 40,
            "observed": {"file": "fixtures/large.bin", "bytes": 3_000_000},
            "limits": {"fileBytes": 2 * 1024 * 1024, "totalBytes": 20 * 1024 * 1024},
            "guide": {
                "sourceUrl": "https://github.com/owner/repo/tree/" + ("a" * 40),
                "readmeUrl": "https://github.com/owner/repo/blob/" + ("a" * 40) + "/README.md",
                "status": "upstream_unverified",
                "requirements": ["Git", "Bun"],
                "commands": [{"command": "./setup --host codex", "risk": "low", "copyAllowed": True}],
            },
        }

        class FakeCoordinator:
            def preview(self, _action, _payload, _skills):
                error = SERVER.ValidationError("该项目需要手动安装")
                error.code = "manual_install_required"
                error.details = details
                raise error

        headers = {
            "Host": f"127.0.0.1:{SERVER.PORT}",
            "Origin": f"http://127.0.0.1:{SERVER.PORT}",
            "Content-Type": "application/json",
            "X-Skill-Help-CSRF": SERVER.CSRF_TOKEN,
        }
        body = json.dumps({"action": "install", "source": "owner/repo", "skill": "toolkit", "agents": ["codex"]}).encode()
        with patch.object(SERVER, "COORDINATOR", FakeCoordinator()):
            status, _, response = self.invoke_handler(
                "POST",
                "/api/operations/preview",
                request_headers=headers,
                body=body,
            )

        payload = json.loads(response)
        self.assertEqual(status, 422)
        self.assertEqual(payload["error"], "manual_install_required")
        self.assertEqual(payload["details"], details)

    def test_mutating_api_rejects_wrong_content_type_or_csrf(self) -> None:
        common = {"Host": f"127.0.0.1:{SERVER.PORT}", "Origin": f"http://127.0.0.1:{SERVER.PORT}"}
        content_status, _, content_body = self.invoke_handler(
            "POST",
            "/api/operations/preview",
            request_headers={**common, "Content-Type": "text/plain", "X-Skill-Help-CSRF": SERVER.CSRF_TOKEN},
            body=b"{}",
        )
        csrf_status, _, csrf_body = self.invoke_handler(
            "POST",
            "/api/operations/preview",
            request_headers={**common, "Content-Type": "application/json", "X-Skill-Help-CSRF": "wrong"},
            body=b"{}",
        )

        self.assertEqual(content_status, 415)
        self.assertEqual(json.loads(content_body)["error"], "unsupported_media_type")
        self.assertEqual(csrf_status, 403)
        self.assertEqual(json.loads(csrf_body)["error"], "csrf_failed")


if __name__ == "__main__":
    unittest.main()
