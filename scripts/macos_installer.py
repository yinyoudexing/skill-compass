#!/usr/bin/env python3
"""Safe, dependency-free installer for Skill Compass on macOS."""

from __future__ import annotations

import json
import os
import platform
import plistlib
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable, TextIO


PRODUCT = "skill-compass"
VERSION = "1.0.0"
LABEL = "dev.skillcompass.server"
LEGACY_LABEL = "com.codex.skill-help-server"
DEFAULT_PORT = 48765
MINIMUM_PYTHON = (3, 11)
MINIMUM_NODE = (18, 0)
AUTO_NODE = object()


def run_launchctl(arguments: list[str]) -> int:
    try:
        completed = subprocess.run(
            ["launchctl", *arguments],
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError:
        return 127
    return completed.returncode


def detect_node_version() -> tuple[int, int] | None:
    try:
        completed = subprocess.run(
            ["node", "--version"],
            check=False,
            capture_output=True,
            text=True,
        )
    except OSError:
        return None
    if completed.returncode != 0:
        return None
    raw = completed.stdout.strip().lstrip("v").split(".")
    try:
        return int(raw[0]), int(raw[1])
    except (IndexError, ValueError):
        return None


def detect_macos_version() -> tuple[int, int]:
    raw = platform.mac_ver()[0].split(".")
    try:
        return int(raw[0]), int(raw[1])
    except (IndexError, ValueError):
        return 0, 0


def install_paths(home: Path) -> dict[str, Path]:
    skill_dir = home / ".agents" / "skills" / PRODUCT
    return {
        "skill": skill_dir,
        "cli": skill_dir / "scripts" / "skill_compass_cli.py",
        "command": home / ".local" / "bin" / "skill-compass",
        "legacy_command": home / ".local" / "bin" / "skill-help",
        "plist": home / "Library" / "LaunchAgents" / f"{LABEL}.plist",
        "legacy_plist": home / "Library" / "LaunchAgents" / f"{LEGACY_LABEL}.plist",
        "metadata": home / ".config" / PRODUCT / "summaries.local.zh.json",
        "logs": home / "Library" / "Logs" / "SkillCompass",
        "installer_backups": home / ".local" / "share" / PRODUCT / "installer-backups",
        "legacy_skill": home / ".agents" / "skills" / "skill-help",
    }


def valid_marker(skill_dir: Path) -> bool:
    marker = skill_dir / ".skill-compass-install.json"
    try:
        data = json.loads(marker.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    return data.get("product") == PRODUCT


def valid_plist(path: Path, label: str = LABEL) -> bool:
    try:
        data = plistlib.loads(path.read_bytes())
    except (OSError, plistlib.InvalidFileException):
        return False
    return data.get("Label") == label


def path_is_within(path: Path, parent: Path) -> bool:
    try:
        return path.resolve().is_relative_to(parent.resolve())
    except OSError:
        return False


def command_can_be_replaced(path: Path, expected_cli: Path, legacy_skill: Path, migrate_legacy: bool) -> bool:
    if not path.exists() and not path.is_symlink():
        return True
    if not path.is_symlink():
        return False
    try:
        resolved = path.resolve()
    except OSError:
        return False
    if resolved == expected_cli.resolve():
        return True
    return migrate_legacy and path.name == "skill-help" and path_is_within(resolved, legacy_skill)


def backup_existing(paths: dict[str, Path], *, include_legacy: bool) -> Path | None:
    candidates = [paths["skill"], paths["plist"], paths["command"], paths["legacy_command"]]
    if include_legacy:
        candidates.extend([paths["legacy_plist"], paths["legacy_skill"]])
    if not any(path.exists() or path.is_symlink() for path in candidates):
        return None

    backup = paths["installer_backups"] / f"{time.time_ns()}-install"
    backup.mkdir(parents=True)
    if paths["skill"].is_dir():
        shutil.copytree(paths["skill"], backup / "skill-compass", symlinks=True)
    if paths["plist"].is_file():
        shutil.copy2(paths["plist"], backup / paths["plist"].name)
    commands: dict[str, str] = {}
    for key in ("command", "legacy_command"):
        path = paths[key]
        if path.is_symlink():
            commands[path.name] = os.readlink(path)
    if commands:
        (backup / "commands.json").write_text(
            json.dumps(commands, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    if include_legacy:
        legacy = backup / "legacy"
        legacy.mkdir()
        if paths["legacy_plist"].is_file():
            shutil.copy2(paths["legacy_plist"], legacy / paths["legacy_plist"].name)
        if paths["legacy_skill"].is_dir():
            shutil.copytree(paths["legacy_skill"], legacy / "skill-help", symlinks=True)
    return backup


def build_plist(paths: dict[str, Path], *, port: int, python_executable: str) -> bytes:
    payload = {
        "Label": LABEL,
        "ProgramArguments": [
            python_executable,
            str(paths["skill"] / "scripts" / "skill-help-server.py"),
        ],
        "WorkingDirectory": str(paths["skill"]),
        "RunAtLoad": True,
        "KeepAlive": True,
        "EnvironmentVariables": {
            "SKILL_COMPASS_PORT": str(port),
            "DISABLE_TELEMETRY": "1",
            "PATH": "/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin",
        },
        "StandardOutPath": str(paths["logs"] / "server.out.log"),
        "StandardErrorPath": str(paths["logs"] / "server.err.log"),
        "ProcessType": "Interactive",
        "ThrottleInterval": 5,
    }
    return plistlib.dumps(payload, fmt=plistlib.FMT_XML, sort_keys=True)


def parse_arguments(arguments: list[str]) -> tuple[str, dict[str, object]] | tuple[None, str]:
    if not arguments or arguments[0] not in {"install", "uninstall"}:
        return None, "用法: macos_installer.py install|uninstall [选项]"
    action = arguments[0]
    options: dict[str, object] = {
        "dry_run": False,
        "migrate_legacy": False,
        "yes": False,
        "port": DEFAULT_PORT,
    }
    index = 1
    while index < len(arguments):
        argument = arguments[index]
        if argument == "--dry-run":
            options["dry_run"] = True
        elif argument == "--migrate-legacy" and action == "install":
            options["migrate_legacy"] = True
        elif argument == "--yes" and action == "uninstall":
            options["yes"] = True
        elif argument == "--port" and action == "install":
            index += 1
            if index >= len(arguments):
                return None, "--port 需要一个端口号"
            try:
                port = int(arguments[index])
            except ValueError:
                return None, "端口必须是数字"
            if not 1024 <= port <= 65535:
                return None, "端口必须在 1024 到 65535 之间"
            options["port"] = port
        elif argument in {"-h", "--help"}:
            return None, "用法: macos_installer.py install [--dry-run] [--port PORT] [--migrate-legacy]\n       macos_installer.py uninstall [--dry-run] [--yes]"
        else:
            return None, f"未知参数: {argument}"
        index += 1
    return action, options


def copy_product(source_root: Path, target: Path) -> None:
    target.mkdir(parents=True)
    shutil.copy2(source_root / "SKILL.md", target / "SKILL.md")
    shutil.copytree(
        source_root / "scripts",
        target / "scripts",
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store"),
    )
    for optional in ("LICENSE", "README.md", "README.zh-CN.md"):
        source = source_root / optional
        if source.is_file():
            shutil.copy2(source, target / optional)
    (target / ".skill-compass-install.json").write_text(
        json.dumps({"product": PRODUCT, "version": VERSION}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (target / "scripts" / "skill_compass_cli.py").chmod(0o755)
    (target / "scripts" / "skill-help-server.py").chmod(0o755)


def install(
    *,
    source_root: Path,
    home: Path,
    port: int,
    dry_run: bool,
    migrate_legacy: bool,
    launchctl: Callable[[list[str]], int],
    uid: int,
    python_executable: str,
    node_version: tuple[int, int] | None,
    stdout: TextIO,
    stderr: TextIO,
) -> int:
    paths = install_paths(home)
    if paths["legacy_plist"].exists() and not migrate_legacy:
        print(
            "检测到旧版 LaunchAgent。请先备份，或使用 --migrate-legacy 显式迁移。",
            file=stderr,
        )
        return 3
    if paths["skill"].exists() and not valid_marker(paths["skill"]):
        print(f"目标目录不是可验证的 Skill Compass 安装：{paths['skill']}", file=stderr)
        return 3
    if paths["plist"].exists() and not valid_plist(paths["plist"]):
        print(f"LaunchAgent 文件属于其他程序：{paths['plist']}", file=stderr)
        return 3
    for key in ("command", "legacy_command"):
        if not command_can_be_replaced(paths[key], paths["cli"], paths["legacy_skill"], migrate_legacy):
            print(f"命令路径已被其他程序占用：{paths[key]}", file=stderr)
            return 3

    print(
        f"{'[dry-run] ' if dry_run else ''}安装 Skill Compass 到 {paths['skill']}，"
        f"LaunchAgent: {LABEL}，端口: {port}",
        file=stdout,
    )
    if node_version is None or node_version < MINIMUM_NODE:
        print("未检测到 Node.js 18+；本地浏览可用，商店安装、更新和卸载功能将禁用。", file=stdout)
    if dry_run:
        return 0

    backup = backup_existing(paths, include_legacy=migrate_legacy)
    if backup:
        print(f"已创建可恢复备份：{backup}", file=stdout)

    domain = f"gui/{uid}"
    if paths["legacy_plist"].exists() and migrate_legacy:
        launchctl(["bootout", domain, str(paths["legacy_plist"])])
        paths["legacy_plist"].unlink()
    if paths["plist"].exists():
        launchctl(["bootout", domain, str(paths["plist"])])
        if paths["skill"].exists():
            shutil.rmtree(paths["skill"])
        paths["plist"].unlink()

    copy_product(source_root, paths["skill"])
    paths["command"].parent.mkdir(parents=True, exist_ok=True)
    for key in ("command", "legacy_command"):
        command = paths[key]
        if command.exists() or command.is_symlink():
            command.unlink()
        command.symlink_to(paths["cli"])

    paths["metadata"].parent.mkdir(parents=True, exist_ok=True)
    if not paths["metadata"].exists():
        paths["metadata"].write_text("{}\n", encoding="utf-8")
    paths["logs"].mkdir(parents=True, exist_ok=True)
    paths["plist"].parent.mkdir(parents=True, exist_ok=True)
    paths["plist"].write_bytes(
        build_plist(paths, port=port, python_executable=python_executable)
    )
    launchctl(["bootstrap", domain, str(paths["plist"])])
    launchctl(["kickstart", "-k", f"{domain}/{LABEL}"])
    print(f"安装完成：http://127.0.0.1:{port}", file=stdout)
    return 0


def uninstall(
    *,
    home: Path,
    dry_run: bool,
    confirmed: bool,
    launchctl: Callable[[list[str]], int],
    uid: int,
    stdout: TextIO,
    stderr: TextIO,
) -> int:
    paths = install_paths(home)
    if not confirmed:
        print("卸载需要明确确认，请重新运行并添加 --yes。", file=stderr)
        return 2
    if paths["skill"].exists() and not valid_marker(paths["skill"]):
        print(f"拒绝删除未通过产品标记校验的目录：{paths['skill']}", file=stderr)
        return 3
    if paths["plist"].exists() and not valid_plist(paths["plist"]):
        print(f"拒绝删除未通过 Label 校验的 LaunchAgent：{paths['plist']}", file=stderr)
        return 3
    print(f"{'[dry-run] ' if dry_run else ''}卸载 Skill Compass（保留配置与备份）", file=stdout)
    if dry_run:
        return 0

    domain = f"gui/{uid}"
    if paths["plist"].exists():
        launchctl(["bootout", domain, str(paths["plist"])])
        paths["plist"].unlink()
    for key in ("command", "legacy_command"):
        command = paths[key]
        if command.is_symlink():
            try:
                exact = command.resolve() == paths["cli"].resolve()
            except OSError:
                exact = False
            if exact:
                command.unlink()
    if paths["skill"].exists():
        shutil.rmtree(paths["skill"])
    print("卸载完成。个人元数据和生命周期备份均已保留。", file=stdout)
    return 0


def main(
    arguments: list[str] | None = None,
    *,
    source_root: Path | None = None,
    home: Path | None = None,
    launchctl: Callable[[list[str]], int] = run_launchctl,
    platform_name: str | None = None,
    macos_version: tuple[int, int] | None = None,
    python_version: tuple[int, int] | None = None,
    node_version: object = AUTO_NODE,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
    uid: int | None = None,
) -> int:
    args = list(sys.argv[1:] if arguments is None else arguments)
    out = sys.stdout if stdout is None else stdout
    err = sys.stderr if stderr is None else stderr
    parsed = parse_arguments(args)
    if parsed[0] is None:
        print(parsed[1], file=err)
        return 2
    action, options = parsed
    actual_platform = platform.system() if platform_name is None else platform_name
    actual_macos = detect_macos_version() if macos_version is None else macos_version
    actual_python = sys.version_info[:2] if python_version is None else python_version
    if actual_platform != "Darwin" or actual_macos < (13, 0):
        print("Skill Compass v1.0.0 仅支持 macOS 13+。", file=err)
        return 4
    if actual_python < MINIMUM_PYTHON:
        print("需要 Python 3.11+ 才能安装和运行 Skill Compass。", file=err)
        return 4

    actual_home = Path.home() if home is None else home
    actual_source = Path(__file__).resolve().parents[1] if source_root is None else source_root
    actual_uid = os.getuid() if uid is None else uid
    detected_node = detect_node_version() if node_version is AUTO_NODE else node_version
    if action == "install":
        return install(
            source_root=actual_source,
            home=actual_home,
            port=int(options["port"]),
            dry_run=bool(options["dry_run"]),
            migrate_legacy=bool(options["migrate_legacy"]),
            launchctl=launchctl,
            uid=actual_uid,
            python_executable=sys.executable,
            node_version=detected_node if isinstance(detected_node, tuple) else None,
            stdout=out,
            stderr=err,
        )
    return uninstall(
        home=actual_home,
        dry_run=bool(options["dry_run"]),
        confirmed=bool(options["yes"]),
        launchctl=launchctl,
        uid=actual_uid,
        stdout=out,
        stderr=err,
    )


if __name__ == "__main__":
    raise SystemExit(main())
