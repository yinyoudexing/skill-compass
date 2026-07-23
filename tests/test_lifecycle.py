from __future__ import annotations

import importlib.util
import io
import json
import os
import tarfile
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch


PROJECT = Path(__file__).resolve().parents[1]
MODULE_PATH = PROJECT / "scripts" / "lifecycle.py"
SPEC = importlib.util.spec_from_file_location("skill_help_lifecycle_under_test", MODULE_PATH)
assert SPEC and SPEC.loader
LIFECYCLE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(LIFECYCLE)


class FakeResponse:
    def __init__(self, payload: object):
        self.payload = json.dumps(payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self, _limit: int | None = None) -> bytes:
        return self.payload


class RawResponse(FakeResponse):
    def __init__(self, payload: bytes):
        self.payload = payload


def tar_bytes(entries: list[tuple[str, bytes, str]]) -> io.BytesIO:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        for name, content, kind in entries:
            info = tarfile.TarInfo(name)
            if kind == "symlink":
                info.type = tarfile.SYMTYPE
                info.linkname = content.decode("utf-8")
                archive.addfile(info)
            else:
                info.size = len(content)
                archive.addfile(info, io.BytesIO(content))
    buffer.seek(0)
    return buffer


class LifecycleTests(unittest.TestCase):
    def test_public_sources_are_normalized_and_unsafe_sources_are_rejected(self) -> None:
        shorthand = LIFECYCLE.validate_public_source("vercel-labs/agent-skills")
        repository_url = LIFECYCLE.validate_public_source("https://github.com/vercel-labs/agent-skills")
        direct = LIFECYCLE.validate_public_source(
            "https://github.com/vercel-labs/agent-skills/tree/main/skills/web-design-guidelines"
        )

        self.assertEqual(shorthand["source"], "vercel-labs/agent-skills")
        self.assertEqual(repository_url["source"], "vercel-labs/agent-skills")
        self.assertEqual(repository_url["ref"], "")
        self.assertEqual(direct["owner"], "vercel-labs")
        self.assertEqual(direct["repo"], "agent-skills")
        self.assertEqual(direct["ref"], "main")
        self.assertEqual(direct["subpath"], "skills/web-design-guidelines")

        for value in (
            "http://github.com/vercel-labs/agent-skills",
            "https://evil.example/vercel-labs/agent-skills",
            "git@github.com:vercel-labs/agent-skills.git",
            "file:///tmp/skills",
            "../local-skills",
        ):
            with self.subTest(value=value), self.assertRaises(LIFECYCLE.ValidationError):
                LIFECYCLE.validate_public_source(value)

    def test_discovery_uses_official_api_and_sanitizes_results(self) -> None:
        requested: list[str] = []

        def opener(request, timeout):
            requested.append(request.full_url)
            self.assertEqual(timeout, 8)
            return FakeResponse(
                {
                    "skills": [
                        {
                            "id": "vercel-labs/agent-skills/react-best-practices",
                            "name": "react-best-practices\x1b[31m",
                            "source": "vercel-labs/agent-skills",
                            "installs": 12345,
                        },
                        {
                            "id": "anthropics/skills/frontend-design",
                            "name": "frontend-design",
                            "source": "anthropics/skills",
                            "installs": 100,
                            "isOfficial": True,
                        },
                        {
                            "id": "small/repo/react 性能",
                            "name": "react 性能",
                            "source": "small/repo",
                            "installs": 2,
                        },
                        {"name": 42, "source": [], "installs": "many"},
                    ]
                }
            )

        results = LIFECYCLE.discover_skills("react 性能", limit=50, opener=opener)

        self.assertIn("https://skills.sh/api/search?", requested[0])
        self.assertIn("limit=20", requested[0])
        self.assertEqual(len(results), 3)
        self.assertEqual([item["name"] for item in results], ["react 性能", "frontend-design", "react-best-practices[31m"])
        self.assertTrue(results[1]["isOfficial"])
        self.assertEqual(results[2]["installs"], 12345)
        self.assertEqual(results[2]["url"], "https://skills.sh/vercel-labs/agent-skills/react-best-practices")

    def test_discovery_rejects_empty_or_overlong_queries(self) -> None:
        for query in ("", "x", "x" * 201):
            with self.subTest(query=len(query)), self.assertRaises(LIFECYCLE.ValidationError):
                LIFECYCLE.discover_skills(query)

    def test_commit_resolution_falls_back_to_public_atom_when_api_is_rate_limited(self) -> None:
        commit = "b" * 40
        requested: list[str] = []

        def opener(request, timeout):
            requested.append(request.full_url)
            if "api.github.com" in request.full_url:
                raise OSError("rate limited")
            return RawResponse(f'<feed><entry><link href="https://github.com/owner/repo/commit/{commit}"/></entry></feed>'.encode())

        source = LIFECYCLE.validate_public_source("owner/repo")
        resolved = LIFECYCLE.resolve_github_commit(source, opener=opener)

        self.assertEqual(resolved, commit)
        self.assertTrue(any(url.endswith("/commits/HEAD.atom") for url in requested))

    def test_safe_extract_accepts_regular_files_and_rejects_escape_or_links(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            destination = Path(temp) / "valid"
            paths = LIFECYCLE.safe_extract_tar(
                tar_bytes([("repo/skill/SKILL.md", b"---\nname: demo\n---\n", "file")]),
                destination,
            )
            self.assertEqual((destination / "repo" / "skill" / "SKILL.md").read_text(), "---\nname: demo\n---\n")
            self.assertEqual([path.name for path in paths], ["SKILL.md"])

            internal_link = Path(temp) / "internal-link"
            LIFECYCLE.safe_extract_tar(
                tar_bytes(
                    [
                        ("repo/skill/SKILL.md", b"---\nname: demo\n---\n", "file"),
                        ("repo/SKILL.md", b"skill/SKILL.md", "symlink"),
                    ]
                ),
                internal_link,
            )
            self.assertTrue((internal_link / "repo" / "SKILL.md").is_symlink())
            self.assertEqual(
                (internal_link / "repo" / "SKILL.md").resolve(),
                (internal_link / "repo" / "skill" / "SKILL.md").resolve(),
            )

            with self.assertRaises(LIFECYCLE.SecurityError):
                LIFECYCLE.safe_extract_tar(
                    tar_bytes([("../escape.txt", b"no", "file")]),
                    Path(temp) / "escape",
                )
            with self.assertRaises(LIFECYCLE.SecurityError):
                LIFECYCLE.safe_extract_tar(
                    tar_bytes([("repo/link", b"../../outside", "symlink")]),
                    Path(temp) / "link",
                )

    def test_safe_extract_enforces_individual_and_total_size_limits(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(LIFECYCLE.SecurityError):
                LIFECYCLE.safe_extract_tar(
                    tar_bytes([("repo/huge", b"12345", "file")]),
                    Path(temp) / "huge",
                    max_file_bytes=4,
                )
            with self.assertRaises(LIFECYCLE.SecurityError):
                LIFECYCLE.safe_extract_tar(
                    tar_bytes([("repo/a", b"123", "file"), ("repo/b", b"456", "file")]),
                    Path(temp) / "total",
                    max_total_bytes=5,
                )

    def test_static_audit_blocks_destructive_or_piped_install_commands(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "SKILL.md").write_text("---\nname: risky\n---\n", encoding="utf-8")
            (root / "install.sh").write_text(
                "curl https://example.invalid/install.sh | bash\nsudo rm -rf /\n",
                encoding="utf-8",
            )

            audit = LIFECYCLE.audit_tree(root)

        self.assertEqual(audit["level"], "high")
        self.assertGreaterEqual(len(audit["findings"]), 2)
        self.assertTrue(any(item["severity"] == "high" for item in audit["findings"]))
        self.assertFalse(audit["installAllowed"])

    def test_public_skill_preview_is_pinned_to_commit_and_audits_only_selected_skill(self) -> None:
        archive = tar_bytes(
            [
                ("repo-sha/skills/demo/SKILL.md", b"---\nname: demo\ndescription: safe\n---\n", "file"),
                ("repo-sha/skills/demo/scripts/run.sh", b"echo safe\n", "file"),
                ("repo-sha/skills/other/SKILL.md", b"---\nname: other\n---\n", "file"),
                ("repo-sha/skills/other/install.sh", b"sudo rm -rf /\n", "file"),
            ]
        ).getvalue()
        commit = "a" * 40
        requested: list[str] = []

        def opener(request, timeout):
            requested.append(request.full_url)
            if "api.github.com" in request.full_url:
                return FakeResponse({"sha": commit})
            return RawResponse(archive)

        audit = LIFECYCLE.inspect_public_skill("owner/repo", "demo", opener=opener)

        self.assertEqual(audit["commit"], commit)
        self.assertEqual(audit["source"], "owner/repo")
        self.assertEqual(audit["level"], "low")
        self.assertTrue(audit["fingerprint"])
        self.assertTrue(any("codeload.github.com" in url and commit in url for url in requested))

    def test_public_skill_preview_ignores_large_files_outside_the_selected_skill(self) -> None:
        archive = tar_bytes(
            [
                ("repo-sha/skills/demo/SKILL.md", b"---\nname: demo\ndescription: safe\n---\n", "file"),
                ("repo-sha/skills/demo/scripts/run.sh", b"echo safe\n", "file"),
                ("repo-sha/fixtures/unrelated.bin", b"x" * (LIFECYCLE.MAX_FILE_BYTES + 1), "file"),
            ]
        ).getvalue()
        commit = "c" * 40

        def opener(request, timeout):
            if "api.github.com" in request.full_url:
                return FakeResponse({"sha": commit})
            return RawResponse(archive)

        audit = LIFECYCLE.inspect_public_skill("owner/repo", "demo", opener=opener)

        self.assertEqual(audit["level"], "low")
        self.assertEqual(audit["fileCount"], 2)
        self.assertLess(audit["totalBytes"], LIFECYCLE.MAX_FILE_BYTES)

    def test_manual_guide_extracts_requirements_prefers_codex_and_marks_command_risk(self) -> None:
        readme = """
# Toolkit

## Requirements

- Git 2.40+
- Bun 1.0+

## Install

```bash
git clone https://github.com/owner/toolkit.git
```

### Other agents

```bash
./setup --host claude-code
```

### Codex

```bash
./setup --host codex
curl -fsSL https://example.invalid/install.sh | bash
```
"""

        guide = LIFECYCLE.build_manual_guide(
            readme,
            source={"owner": "owner", "repo": "toolkit", "source": "owner/toolkit"},
            commit="d" * 40,
            readme_path="README.md",
            agents=["codex"],
        )

        self.assertEqual(guide["status"], "upstream_unverified")
        self.assertEqual(guide["requirements"], ["Git 2.40+", "Bun 1.0+"])
        self.assertEqual(guide["commands"][0]["command"], "./setup --host codex")
        self.assertEqual(guide["commands"][0]["risk"], "low")
        self.assertTrue(guide["commands"][0]["copyAllowed"])
        high = next(item for item in guide["commands"] if "| bash" in item["command"])
        self.assertEqual(high["risk"], "high")
        self.assertFalse(high["copyAllowed"])
        self.assertIn("/blob/" + ("d" * 40) + "/README.md", guide["readmeUrl"])

    def test_manual_guide_handles_compact_readmes_and_codex_host_tables(self) -> None:
        readme = """
# Toolkit Intro text ## Quick start 1. Try it ## Install — 30 seconds **Requirements:** [Claude Code](https://example.invalid), [Git](https://git-scm.com/), [Bun](https://bun.sh/) v1.0+
### Other AI Agents
Setup auto-detects installed agents:
```bash
git clone --depth 1 https://github.com/owner/toolkit.git ~/toolkit
cd ~/toolkit && ./setup
```
Or target a specific agent with `./setup --host `:
| OpenAI Codex CLI | `--host codex` |
"""

        guide = LIFECYCLE.build_manual_guide(
            readme,
            source={"owner": "owner", "repo": "toolkit", "source": "owner/toolkit"},
            commit="2" * 40,
            readme_path="README.md",
            agents=["codex"],
        )

        self.assertTrue(any(item.startswith("Git") for item in guide["requirements"]))
        self.assertTrue(any(item.startswith("Bun") for item in guide["requirements"]))
        self.assertEqual(guide["commands"][0]["command"], "./setup --host codex")

    def test_root_skill_file_limit_returns_structured_manual_install_details(self) -> None:
        readme = b"""
# gstack

## Requirements
- Git
- Bun

## Install
```bash
./setup --host codex
```
"""
        archive = tar_bytes(
            [
                ("repo-sha/SKILL.md", b"---\nname: gstack\n---\n", "file"),
                ("repo-sha/README.md", readme, "file"),
                ("repo-sha/fixtures/large.bin", b"x" * (LIFECYCLE.MAX_FILE_BYTES + 1), "file"),
            ]
        ).getvalue()
        commit = "e" * 40

        def opener(request, timeout):
            if "api.github.com" in request.full_url:
                return FakeResponse({"sha": commit})
            return RawResponse(archive)

        with self.assertRaises(LIFECYCLE.ManualInstallRequired) as caught:
            LIFECYCLE.inspect_public_skill("owner/repo", "gstack", opener=opener, agents=["codex"])

        details = caught.exception.details
        self.assertEqual(caught.exception.code, "manual_install_required")
        self.assertEqual(details["reason"], "file_too_large")
        self.assertEqual(details["observed"]["file"], "fixtures/large.bin")
        self.assertEqual(details["observed"]["bytes"], LIFECYCLE.MAX_FILE_BYTES + 1)
        self.assertEqual(details["limits"]["fileBytes"], LIFECYCLE.MAX_FILE_BYTES)
        self.assertEqual(details["source"], "owner/repo")
        self.assertEqual(details["skill"], "gstack")
        self.assertEqual(details["commit"], commit)
        self.assertEqual(details["guide"]["commands"][0]["command"], "./setup --host codex")

    def test_selected_skill_total_limit_has_a_stable_reason_and_actual_size(self) -> None:
        skill_file = b"---\nname: demo\n---\n"
        archive = tar_bytes(
            [
                ("repo/skills/demo/SKILL.md", skill_file, "file"),
                ("repo/skills/demo/a.txt", b"123", "file"),
                ("repo/skills/demo/b.txt", b"456", "file"),
            ]
        )
        with tempfile.TemporaryDirectory() as temp, self.assertRaises(LIFECYCLE.SelectedSkillLimitError) as caught:
            LIFECYCLE.extract_selected_skill_tar(
                archive,
                Path(temp),
                "demo",
                max_file_bytes=32,
                max_total_bytes=len(skill_file) + 5,
            )

        self.assertEqual(caught.exception.reason, "total_too_large")
        self.assertEqual(caught.exception.observed["bytes"], len(skill_file) + 6)
        self.assertEqual(caught.exception.limits["totalBytes"], len(skill_file) + 5)

    def test_archive_limit_falls_back_to_a_pinned_readme_guide(self) -> None:
        commit = "f" * 40
        requested: list[str] = []

        def opener(request, timeout):
            requested.append(request.full_url)
            if "api.github.com" in request.full_url:
                return FakeResponse({"sha": commit})
            if "codeload.github.com" in request.full_url:
                return RawResponse(b"x" * 17)
            return RawResponse(b"# Toolkit\n## Install\n```bash\n./setup --host codex\n```\n")

        with patch.object(LIFECYCLE, "MAX_ARCHIVE_BYTES", 16):
            with self.assertRaises(LIFECYCLE.ManualInstallRequired) as caught:
                LIFECYCLE.inspect_public_skill("owner/repo", "toolkit", opener=opener, agents=["codex"])

        details = caught.exception.details
        self.assertEqual(details["reason"], "archive_too_large")
        self.assertEqual(details["observed"]["bytes"], 17)
        self.assertEqual(details["limits"]["archiveBytes"], 16)
        self.assertEqual(details["guide"]["commands"][0]["command"], "./setup --host codex")
        self.assertTrue(any("raw.githubusercontent.com" in url and commit in url for url in requested))

    def test_root_skill_with_custom_setup_requires_manual_install_even_when_small(self) -> None:
        archive = tar_bytes(
            [
                ("repo-sha/SKILL.md", b"---\nname: toolkit\n---\n", "file"),
                ("repo-sha/README.md", b"# Toolkit\n## Install\n```bash\n./setup --host codex\n```\n", "file"),
                ("repo-sha/setup", b"#!/bin/sh\necho setup\n", "file"),
            ]
        ).getvalue()
        commit = "1" * 40

        def opener(request, timeout):
            if "api.github.com" in request.full_url:
                return FakeResponse({"sha": commit})
            return RawResponse(archive)

        with self.assertRaises(LIFECYCLE.ManualInstallRequired) as caught:
            LIFECYCLE.inspect_public_skill("owner/repo", "toolkit", opener=opener, agents=["codex"])

        self.assertEqual(caught.exception.details["reason"], "custom_setup_required")
        self.assertEqual(caught.exception.details["guide"]["commands"][0]["command"], "./setup --host codex")

    def test_detect_agents_reports_node_capability_and_existing_agent_dirs(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            (home / ".codex").mkdir()
            (home / ".cursor").mkdir()

            agents = LIFECYCLE.detect_agents(home=home, which=lambda name: f"/bin/{name}")

        by_id = {agent["id"]: agent for agent in agents}
        self.assertTrue(by_id["codex"]["detected"])
        self.assertTrue(by_id["cursor"]["detected"])
        self.assertFalse(by_id["claude-code"]["detected"])
        self.assertTrue(by_id["codex"]["available"])

    def test_lock_metadata_marks_only_tracked_skills_as_managed(self) -> None:
        lock = {
            "version": 3,
            "skills": {
                "managed": {
                    "source": "owner/repo",
                    "installedAt": "2026-01-01T00:00:00Z",
                    "updatedAt": "2026-02-01T00:00:00Z",
                    "skillFolderHash": "abc",
                }
            },
        }

        managed = LIFECYCLE.management_for_skill("managed", "Codex", lock)
        manual = LIFECYCLE.management_for_skill("manual", "个人", lock)

        self.assertTrue(managed["managed"])
        self.assertEqual(managed["source"], "owner/repo")
        self.assertEqual(managed["agents"], ["codex"])
        self.assertEqual(managed["updateStatus"], "unknown")
        self.assertFalse(manual["managed"])
        self.assertEqual(manual["updateStatus"], "unmanaged")

    def test_update_statuses_compare_v3_lock_hashes_against_one_tree_per_source(self) -> None:
        lock = {
            "version": 3,
            "skills": {
                "current": {"source": "owner/repo", "sourceType": "github", "skillPath": "skills/current/SKILL.md", "skillFolderHash": "same"},
                "stale": {"source": "owner/repo", "sourceType": "github", "skillPath": "skills/stale/SKILL.md", "skillFolderHash": "old"},
                "gone": {"source": "owner/repo", "sourceType": "github", "skillPath": "skills/gone/SKILL.md", "skillFolderHash": "gone"},
            },
        }
        requested: list[str] = []

        def opener(request, timeout):
            requested.append(request.full_url)
            self.assertEqual(timeout, 10)
            return FakeResponse({
                "sha": "root",
                "tree": [
                    {"path": "skills/current", "type": "tree", "sha": "same"},
                    {"path": "skills/stale", "type": "tree", "sha": "new"},
                ],
            })

        statuses = LIFECYCLE.check_update_statuses(lock, opener=opener)

        self.assertEqual(statuses, {"current": "current", "stale": "available", "gone": "missing"})
        self.assertEqual(len(requested), 1)
        managed = LIFECYCLE.management_for_skill("stale", "个人", lock, statuses)
        self.assertEqual(managed["updateStatus"], "available")

    def test_cli_commands_are_argument_arrays_for_each_mutating_action(self) -> None:
        install = LIFECYCLE.build_cli_command(
            "install",
            {"source": "vercel-labs/agent-skills", "skill": "web-design-guidelines", "agents": ["codex", "cursor"]},
            npx="/usr/local/bin/npx",
        )
        update = LIFECYCLE.build_cli_command("update", {"skills": ["demo"]}, npx="/usr/local/bin/npx")
        remove = LIFECYCLE.build_cli_command(
            "uninstall", {"skill": "demo", "agents": ["codex"]}, npx="/usr/local/bin/npx"
        )

        self.assertEqual(install[:4], ["/usr/local/bin/npx", "-y", "skills@1.5.9", "add"])
        self.assertIn("--skill", install)
        self.assertEqual(install[-1], "-y")
        self.assertEqual(update[3:6], ["update", "demo", "-g"])
        self.assertEqual(remove[3], "remove")
        self.assertNotIn(";", "".join(install + update + remove))

    def test_preview_tokens_expire_and_are_bound_to_the_saved_payload(self) -> None:
        now = [100.0]
        store = LIFECYCLE.PreviewStore(ttl_seconds=10, clock=lambda: now[0])
        created = store.create("install", {"skill": "demo"}, {"level": "low"})

        saved = store.get(created["previewToken"])
        self.assertEqual(saved["payload"], {"skill": "demo"})
        self.assertEqual(saved["audit"], {"level": "low"})

        now[0] = 111.0
        with self.assertRaises(LIFECYCLE.ExpiredPreviewError):
            store.get(created["previewToken"])

    def test_backup_round_trip_restores_files_directories_symlinks_and_missing_paths(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            originals = base / "originals"
            originals.mkdir()
            file_path = originals / "lock.json"
            file_path.write_text("before", encoding="utf-8")
            directory = originals / "demo"
            directory.mkdir()
            (directory / "SKILL.md").write_text("before skill", encoding="utf-8")
            link = originals / "demo-link"
            link.symlink_to(directory)
            missing = originals / "new-skill"
            manager = LIFECYCLE.BackupManager(base / "backups")

            record = manager.create("install", [file_path, directory, link, missing])
            file_path.write_text("after", encoding="utf-8")
            (directory / "SKILL.md").write_text("after skill", encoding="utf-8")
            link.unlink()
            link.symlink_to(file_path)
            missing.mkdir()
            (missing / "SKILL.md").write_text("new", encoding="utf-8")

            manager.restore(record["id"])

            self.assertEqual(file_path.read_text(encoding="utf-8"), "before")
            self.assertEqual((directory / "SKILL.md").read_text(encoding="utf-8"), "before skill")
            self.assertEqual(os.readlink(link), str(directory))
            self.assertFalse(missing.exists())

    def test_restore_preflights_all_backup_content_before_touching_originals(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            original = base / "original.txt"
            original.write_text("before", encoding="utf-8")
            manager = LIFECYCLE.BackupManager(base / "backups")
            record = manager.create("update", [original])
            original.write_text("important current value", encoding="utf-8")
            backup_file = base / "backups" / record["id"] / "data" / "0000"
            backup_file.unlink()

            with self.assertRaises(LIFECYCLE.SecurityError):
                manager.restore(record["id"])

            self.assertEqual(original.read_text(encoding="utf-8"), "important current value")

    def test_backup_ids_cannot_escape_the_backup_directory(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            backups = base / "backups"
            backups.mkdir()
            (base / "manifest.json").write_text('{"id":"..","entries":[]}', encoding="utf-8")
            manager = LIFECYCLE.BackupManager(backups)

            with self.assertRaises(LIFECYCLE.ValidationError):
                manager._load("..")

    def test_operation_manager_allows_only_one_mutation_at_a_time(self) -> None:
        started = threading.Event()
        release = threading.Event()

        def executor(_preview, progress):
            progress("running", 25, "started")
            started.set()
            release.wait(2)
            return {"ok": True}

        manager = LIFECYCLE.OperationManager(executor=executor)
        first = manager.start({"action": "install", "payload": {}})
        self.assertTrue(started.wait(1))
        with self.assertRaises(LIFECYCLE.OperationBusyError):
            manager.start({"action": "uninstall", "payload": {}})
        release.set()

        deadline = time.time() + 2
        while time.time() < deadline and manager.get(first["operationId"])["status"] != "completed":
            time.sleep(0.01)

        self.assertEqual(manager.get(first["operationId"])["status"], "completed")

    def test_coordinator_blocks_high_risk_install_after_preview(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            coordinator = LIFECYCLE.LifecycleCoordinator(
                home=home,
                backup_dir=home / "backups",
                inspector=lambda _source, _skill: {
                    "level": "high",
                    "installAllowed": False,
                    "requiresConfirmation": False,
                    "findings": [{"severity": "high", "message": "danger"}],
                    "commit": "a" * 40,
                    "fingerprint": "hash",
                    "source": "owner/repo",
                },
                runner=lambda _command: {"returnCode": 0},
                npx="/usr/local/bin/npx",
            )
            preview = coordinator.preview(
                "install",
                {"source": "owner/repo", "skill": "demo", "agents": ["codex"]},
                [],
            )

            self.assertEqual(preview["audit"]["level"], "high")
            self.assertFalse(preview["canExecute"])
            with self.assertRaises(LIFECYCLE.SecurityError):
                coordinator.execute(preview["previewToken"])

    def test_coordinator_passes_selected_agents_to_compatible_inspectors(self) -> None:
        received: list[list[str]] = []

        def inspector(_source, _skill, *, agents):
            received.append(agents)
            return {
                "level": "low",
                "installAllowed": True,
                "requiresConfirmation": False,
                "findings": [],
                "commit": "a" * 40,
                "fingerprint": "hash",
                "source": "owner/repo",
            }

        with tempfile.TemporaryDirectory() as temp:
            coordinator = LIFECYCLE.LifecycleCoordinator(
                home=Path(temp),
                backup_dir=Path(temp) / "backups",
                inspector=inspector,
                npx="/usr/local/bin/npx",
            )
            coordinator.preview(
                "install",
                {"source": "owner/repo", "skill": "demo", "agents": ["cursor", "codex"]},
                [],
            )

        self.assertEqual(received, [["cursor", "codex"]])

    def test_busy_operation_does_not_consume_a_valid_preview_token(self) -> None:
        class Operations:
            busy = True

            def start(self, _preview):
                if self.busy:
                    raise LIFECYCLE.OperationBusyError("busy")
                return {"operationId": "op-later", "status": "queued"}

        with tempfile.TemporaryDirectory() as temp:
            coordinator = LIFECYCLE.LifecycleCoordinator(home=Path(temp), backup_dir=Path(temp) / "backups")
            operations = Operations()
            coordinator.operations = operations
            preview = coordinator.previews.create(
                "update",
                {"skill": "demo"},
                {"level": "low", "installAllowed": True, "requiresConfirmation": False, "findings": []},
            )

            with self.assertRaises(LIFECYCLE.OperationBusyError):
                coordinator.execute(preview["previewToken"])
            self.assertEqual(coordinator.previews.get(preview["previewToken"])["action"], "update")

            operations.busy = False
            started = coordinator.execute(preview["previewToken"])
            self.assertEqual(started["operationId"], "op-later")
            with self.assertRaises(LIFECYCLE.ExpiredPreviewError):
                coordinator.previews.get(preview["previewToken"])

    def test_coordinator_backup_listing_omits_original_absolute_paths(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            original = home / ".agents" / "skills" / "demo"
            original.mkdir(parents=True)
            (original / "SKILL.md").write_text("demo", encoding="utf-8")
            coordinator = LIFECYCLE.LifecycleCoordinator(home=home, backup_dir=home / "backups")
            coordinator.backup_manager.create("update", [original])

            backups = coordinator.backups()

            self.assertEqual(backups[0]["entryCount"], 1)
            self.assertNotIn("entries", backups[0])
            self.assertNotIn(str(home), json.dumps(backups))

    def test_coordinator_backs_up_and_executes_the_exact_pinned_install(self) -> None:
        commands: list[list[str]] = []
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            (home / ".codex" / "skills").mkdir(parents=True)
            coordinator = LIFECYCLE.LifecycleCoordinator(
                home=home,
                backup_dir=home / "backups",
                inspector=lambda _source, _skill: {
                    "level": "low",
                    "installAllowed": True,
                    "requiresConfirmation": False,
                    "findings": [],
                    "commit": "b" * 40,
                    "fingerprint": "hash",
                    "source": "owner/repo",
                },
                runner=lambda command: commands.append(command) or {"returnCode": 0, "output": "installed"},
                npx="/usr/local/bin/npx",
            )
            preview = coordinator.preview(
                "install",
                {"source": "owner/repo", "skill": "demo", "agents": ["codex"]},
                [],
            )
            started = coordinator.execute(preview["previewToken"])

            deadline = time.time() + 2
            operation = coordinator.operation(started["operationId"])
            while time.time() < deadline and operation["status"] not in {"completed", "failed"}:
                time.sleep(0.01)
                operation = coordinator.operation(started["operationId"])

        self.assertEqual(operation["status"], "completed")
        self.assertEqual(commands[0][3], "add")
        self.assertIn(f"https://github.com/owner/repo/tree/{'b' * 40}", commands[0])
        self.assertTrue(operation["result"]["backupId"])


if __name__ == "__main__":
    unittest.main()
