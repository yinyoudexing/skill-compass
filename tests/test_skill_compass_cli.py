"""Skill Compass 终端入口的兼容与扫描测试。"""

from __future__ import annotations

import importlib.util
import io
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path


PROJECT = Path(__file__).resolve().parents[1]
CLI_PATH = PROJECT / "scripts" / "skill_compass_cli.py"
SPEC = importlib.util.spec_from_file_location("skill_compass_cli_under_test", CLI_PATH)
assert SPEC and SPEC.loader
CLI = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = CLI
SPEC.loader.exec_module(CLI)


def write_skill(root: Path, directory: str, *, name: str, description: str) -> Path:
    skill_dir = root / directory
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(
        f"---\nname: {name}\ndescription: {description}\n---\n# {name}\n",
        encoding="utf-8",
    )
    return skill_dir


class SkillCompassCliTests(unittest.TestCase):
    def invoke(
        self,
        args: list[str],
        *,
        home: Path,
        environ: dict[str, str] | None = None,
    ) -> tuple[int, str, str]:
        stdout = io.StringIO()
        stderr = io.StringIO()
        code = CLI.main(
            args,
            home=home,
            environ=environ or {},
            stdout=stdout,
            stderr=stderr,
        )
        return code, stdout.getvalue(), stderr.getvalue()

    def test_url_uses_new_namespace_then_legacy_namespace(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            code, output, _ = self.invoke(
                ["--url"],
                home=home,
                environ={
                    "SKILL_COMPASS_URL": "http://127.0.0.1:49000",
                    "SKILL_HELP_URL": "http://127.0.0.1:48000",
                },
            )
            self.assertEqual((code, output), (0, "http://127.0.0.1:49000\n"))

            code, output, _ = self.invoke(
                ["--url"],
                home=home,
                environ={"SKILL_HELP_URL": "http://127.0.0.1:48000"},
            )
            self.assertEqual((code, output), (0, "http://127.0.0.1:48000\n"))

    def test_scan_filters_skills_and_reports_scripts_and_wrapper_commands(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            root = home / "skills"
            bin_dir = home / "bin"
            skill_dir = write_skill(
                root,
                "api-designer",
                name="api-designer",
                description="Use when designing REST APIs",
            )
            write_skill(root, "pdf", name="pdf", description="Use when editing documents")
            scripts_dir = skill_dir / "scripts"
            scripts_dir.mkdir()
            executable = scripts_dir / "inspect-api"
            executable.write_text("#!/bin/sh\n", encoding="utf-8")
            executable.chmod(executable.stat().st_mode | stat.S_IXUSR)
            bin_dir.mkdir()
            wrapper = bin_dir / "api-check"
            wrapper.symlink_to(executable)

            code, output, error = self.invoke(
                ["api"],
                home=home,
                environ={
                    "SKILL_COMPASS_ROOTS": str(root),
                    "SKILL_COMPASS_BIN_DIRS": str(bin_dir),
                },
            )

        self.assertEqual(code, 0)
        self.assertEqual(error, "")
        self.assertIn("Skill Compass", output)
        self.assertIn("api-designer", output)
        self.assertIn("api-check", output)
        self.assertIn("inspect-api", output)
        self.assertNotIn("pdf |", output)

    def test_new_environment_roots_take_precedence_and_legacy_roots_remain_supported(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            preferred = home / "preferred"
            legacy = home / "legacy"
            write_skill(preferred, "new", name="new-skill", description="Use when new")
            write_skill(legacy, "old", name="old-skill", description="Use when old")

            _, preferred_output, _ = self.invoke(
                [],
                home=home,
                environ={
                    "SKILL_COMPASS_ROOTS": str(preferred),
                    "SKILL_HELP_ROOTS": str(legacy),
                },
            )
            _, legacy_output, _ = self.invoke(
                [],
                home=home,
                environ={"SKILL_HELP_ROOTS": str(legacy)},
            )

        self.assertIn("new-skill", preferred_output)
        self.assertNotIn("old-skill", preferred_output)
        self.assertIn("old-skill", legacy_output)

    def test_unknown_option_returns_usage_error_without_scanning(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            code, output, error = self.invoke(["--unknown"], home=Path(temp))

        self.assertEqual(code, 2)
        self.assertEqual(output, "")
        self.assertIn("未知参数", error)
        self.assertIn("skill-compass", error)

    def test_all_adds_superpowers_only_when_roots_are_not_explicit(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            write_skill(home / ".codex" / "superpowers" / "skills", "extra", name="extra", description="Use when extra")

            _, default_output, _ = self.invoke([], home=home)
            _, all_output, _ = self.invoke(["--all"], home=home)

        self.assertNotIn("extra |", default_output)
        self.assertIn("extra |", all_output)


if __name__ == "__main__":
    unittest.main()
