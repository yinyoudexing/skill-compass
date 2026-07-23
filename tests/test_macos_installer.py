"""macOS 安装器在隔离 HOME 中的行为测试。"""

from __future__ import annotations

import importlib.util
import io
import json
import plistlib
import tempfile
import unittest
from pathlib import Path


PROJECT = Path(__file__).resolve().parents[1]
INSTALLER_PATH = PROJECT / "scripts" / "macos_installer.py"
SPEC = importlib.util.spec_from_file_location("macos_installer_under_test", INSTALLER_PATH)
assert SPEC and SPEC.loader
INSTALLER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(INSTALLER)


class FakeLaunchctl:
    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def __call__(self, arguments: list[str]) -> int:
        self.calls.append(arguments)
        return 0


class MacosInstallerTests(unittest.TestCase):
    def invoke(
        self,
        arguments: list[str],
        *,
        home: Path,
        launchctl: FakeLaunchctl | None = None,
        platform_name: str = "Darwin",
        macos_version: tuple[int, int] = (13, 0),
        python_version: tuple[int, int] = (3, 11),
        node_version: tuple[int, int] | None = (20, 0),
    ) -> tuple[int, str, str, FakeLaunchctl]:
        stdout = io.StringIO()
        stderr = io.StringIO()
        runner = launchctl or FakeLaunchctl()
        code = INSTALLER.main(
            arguments,
            source_root=PROJECT,
            home=home,
            launchctl=runner,
            platform_name=platform_name,
            macos_version=macos_version,
            python_version=python_version,
            node_version=node_version,
            stdout=stdout,
            stderr=stderr,
            uid=501,
        )
        return code, stdout.getvalue(), stderr.getvalue(), runner

    def test_dry_run_describes_install_without_writing_or_loading_agent(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            code, output, error, launchctl = self.invoke(["install", "--dry-run"], home=home)

            self.assertEqual(list(home.iterdir()), [])

        self.assertEqual(code, 0)
        self.assertEqual(error, "")
        self.assertIn("dry-run", output)
        self.assertIn("dev.skillcompass.server", output)
        self.assertEqual(launchctl.calls, [])

    def test_install_creates_skill_commands_config_and_safe_launch_agent(self) -> None:
        with tempfile.TemporaryDirectory(prefix="Skill Compass Home ") as temp:
            home = Path(temp)
            code, output, error, launchctl = self.invoke(
                ["install", "--port", "49123"],
                home=home,
                node_version=None,
            )

            skill_dir = home / ".agents" / "skills" / "skill-compass"
            command = home / ".local" / "bin" / "skill-compass"
            legacy_command = home / ".local" / "bin" / "skill-help"
            plist_path = home / "Library" / "LaunchAgents" / "dev.skillcompass.server.plist"
            local_metadata = home / ".config" / "skill-compass" / "summaries.local.zh.json"
            marker = json.loads((skill_dir / ".skill-compass-install.json").read_text(encoding="utf-8"))
            plist = plistlib.loads(plist_path.read_bytes())

            self.assertEqual(code, 0)
            self.assertEqual(error, "")
            self.assertIn("Node.js 18+", output)
            self.assertTrue((skill_dir / "SKILL.md").is_file())
            self.assertTrue((skill_dir / "scripts" / "skill_compass_cli.py").is_file())
            self.assertEqual(command.resolve(), (skill_dir / "scripts" / "skill_compass_cli.py").resolve())
            self.assertEqual(legacy_command.resolve(), command.resolve())
            self.assertEqual(json.loads(local_metadata.read_text(encoding="utf-8")), {})
            self.assertEqual(marker["product"], "skill-compass")
            self.assertEqual(plist["Label"], "dev.skillcompass.server")
            self.assertEqual(plist["EnvironmentVariables"]["SKILL_COMPASS_PORT"], "49123")
            self.assertEqual(plist["EnvironmentVariables"]["DISABLE_TELEMETRY"], "1")
            self.assertNotIn("HOME", plist["EnvironmentVariables"])
            self.assertNotIn("TOKEN", json.dumps(plist))
            self.assertTrue(any(call[0] == "bootstrap" for call in launchctl.calls))

    def test_reinstall_creates_recoverable_backup_before_replacing_files(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            first = self.invoke(["install"], home=home)
            self.assertEqual(first[0], 0)
            installed_skill = home / ".agents" / "skills" / "skill-compass"
            (installed_skill / "personal.txt").write_text("keep me", encoding="utf-8")

            second = self.invoke(["install"], home=home)
            backups = sorted((home / ".local" / "share" / "skill-compass" / "installer-backups").iterdir())

            self.assertEqual(second[0], 0)
            self.assertEqual(len(backups), 1)
            self.assertEqual(
                (backups[0] / "skill-compass" / "personal.txt").read_text(encoding="utf-8"),
                "keep me",
            )

    def test_uninstall_requires_confirmation_and_preserves_backups(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            self.assertEqual(self.invoke(["install"], home=home)[0], 0)
            backup_root = home / ".local" / "share" / "skill-compass" / "backups"
            backup_root.mkdir(parents=True)
            (backup_root / "keep.txt").write_text("keep", encoding="utf-8")

            refused = self.invoke(["uninstall"], home=home)
            removed = self.invoke(["uninstall", "--yes"], home=home)

            self.assertEqual(refused[0], 2)
            self.assertTrue((backup_root / "keep.txt").is_file())
            self.assertFalse((home / ".agents" / "skills" / "skill-compass").exists())
            self.assertFalse((home / ".local" / "bin" / "skill-compass").exists())
            self.assertFalse((home / "Library" / "LaunchAgents" / "dev.skillcompass.server.plist").exists())

        self.assertIn("--yes", refused[2])
        self.assertEqual(removed[0], 0)

    def test_legacy_launch_agent_requires_explicit_migration(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            legacy_plist = home / "Library" / "LaunchAgents" / "com.codex.skill-help-server.plist"
            legacy_plist.parent.mkdir(parents=True)
            legacy_plist.write_bytes(plistlib.dumps({"Label": "com.codex.skill-help-server"}))

            refused = self.invoke(["install"], home=home)
            migrated = self.invoke(["install", "--migrate-legacy"], home=home)

            backup_root = home / ".local" / "share" / "skill-compass" / "installer-backups"
            backed_up_legacy = list(backup_root.glob("*/legacy/com.codex.skill-help-server.plist"))

        self.assertEqual(refused[0], 3)
        self.assertIn("--migrate-legacy", refused[2])
        self.assertEqual(migrated[0], 0)
        self.assertEqual(len(backed_up_legacy), 1)

    def test_platform_and_python_requirements_fail_with_clear_messages(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            wrong_platform = self.invoke(["install"], home=home, platform_name="Linux")
            old_macos = self.invoke(["install"], home=home, macos_version=(12, 6))
            old_python = self.invoke(["install"], home=home, python_version=(3, 10))

        self.assertEqual(wrong_platform[0], 4)
        self.assertIn("macOS 13+", wrong_platform[2])
        self.assertEqual(old_macos[0], 4)
        self.assertIn("macOS 13+", old_macos[2])
        self.assertEqual(old_python[0], 4)
        self.assertIn("Python 3.11+", old_python[2])

    def test_port_validation_rejects_invalid_values_without_writes(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            code, _, error, _ = self.invoke(["install", "--port", "70000"], home=home)
            self.assertEqual(list(home.iterdir()), [])

        self.assertEqual(code, 2)
        self.assertIn("端口", error)


if __name__ == "__main__":
    unittest.main()
