#!/usr/bin/env python3
"""Dependency-free terminal browser for local Agent Skills."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Mapping, TextIO


def environment_value(
    environ: Mapping[str, str],
    preferred: str,
    legacy: str,
    default: str = "",
) -> str:
    return environ.get(preferred) or environ.get(legacy) or default


def split_paths(value: str) -> list[Path]:
    return [Path(item) for item in value.split(os.pathsep) if item]


def configured_roots(
    home: Path,
    environ: Mapping[str, str],
    *,
    include_all: bool,
) -> list[Path]:
    configured = environment_value(environ, "SKILL_COMPASS_ROOTS", "SKILL_HELP_ROOTS")
    if configured:
        return split_paths(configured)
    roots = [home / ".agents" / "skills", home / ".codex" / "skills"]
    if include_all:
        roots.append(home / ".codex" / "superpowers" / "skills")
    return roots


def configured_bin_dirs(home: Path, environ: Mapping[str, str]) -> list[Path]:
    configured = environment_value(environ, "SKILL_COMPASS_BIN_DIRS", "SKILL_HELP_BIN_DIRS")
    return split_paths(configured) if configured else [home / ".local" / "bin"]


def configured_url(environ: Mapping[str, str]) -> str:
    explicit = environment_value(environ, "SKILL_COMPASS_URL", "SKILL_HELP_URL")
    if explicit:
        return explicit
    port = environment_value(environ, "SKILL_COMPASS_PORT", "SKILL_HELP_PORT", "48765")
    return f"http://127.0.0.1:{port}"


def read_frontmatter(path: Path) -> dict[str, str]:
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return {}
    if not lines or lines[0].strip() != "---":
        return {}
    try:
        end = next(index for index, line in enumerate(lines[1:], 1) if line.strip() == "---")
    except StopIteration:
        return {}

    values: dict[str, str] = {}
    index = 1
    while index < end:
        line = lines[index]
        if ":" not in line or line[:1].isspace():
            index += 1
            continue
        key, raw = line.split(":", 1)
        key = key.strip()
        raw = raw.strip()
        if raw in {"|", "|-", "|+", ">", ">-", ">+"}:
            block: list[str] = []
            index += 1
            while index < end and (not lines[index].strip() or lines[index][:1].isspace()):
                block.append(lines[index].strip())
                index += 1
            values[key] = ("\n" if raw.startswith("|") else " ").join(block).strip()
            continue
        if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in {"'", '"'}:
            raw = raw[1:-1]
        values[key] = raw
        index += 1
    return values


def short_path(path: Path, home: Path) -> str:
    try:
        return f"~/{path.resolve().relative_to(home.resolve())}"
    except (OSError, ValueError):
        return str(path)


def is_executable_file(path: Path) -> bool:
    try:
        return path.is_file() and os.access(path, os.X_OK)
    except OSError:
        return False


def wrapper_matches_skill(wrapper: Path, skill_dir: Path) -> bool:
    try:
        if wrapper.is_symlink():
            return wrapper.resolve().is_relative_to(skill_dir.resolve())
        if wrapper.stat().st_size > 131_072:
            return False
        text = wrapper.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return False
    references = (
        str(skill_dir),
        f".agents/skills/{skill_dir.name}",
        f".codex/skills/{skill_dir.name}",
    )
    return any(reference in text for reference in references)


def commands_for_skill(skill_dir: Path, bin_dirs: list[Path], home: Path) -> list[str]:
    commands: set[str] = set()
    for bin_dir in bin_dirs:
        try:
            candidates = list(bin_dir.iterdir())
        except OSError:
            continue
        for candidate in candidates:
            if is_executable_file(candidate) and wrapper_matches_skill(candidate, skill_dir):
                commands.add(candidate.name)

    scripts_dir = skill_dir / "scripts"
    try:
        scripts = list(scripts_dir.iterdir())
    except OSError:
        scripts = []
    for script in scripts:
        if is_executable_file(script):
            commands.add(short_path(script, home))
    return sorted(commands, key=str.casefold)


def scan_skills(
    roots: list[Path],
    bin_dirs: list[Path],
    home: Path,
    keyword: str = "",
) -> list[dict[str, object]]:
    normalized_keyword = keyword.casefold().strip()
    rows: list[dict[str, object]] = []
    for root in roots:
        try:
            skill_files = sorted(root.glob("*/SKILL.md"))
        except OSError:
            continue
        for skill_file in skill_files:
            skill_dir = skill_file.parent
            if skill_dir.is_symlink():
                continue
            metadata = read_frontmatter(skill_file)
            name = metadata.get("name") or skill_dir.name
            description = metadata.get("description") or "无说明"
            haystack = f"{name} {description} {skill_dir}".casefold()
            if normalized_keyword and normalized_keyword not in haystack:
                continue
            rows.append(
                {
                    "name": name,
                    "description": description,
                    "commands": commands_for_skill(skill_dir, bin_dirs, home),
                }
            )
    return sorted(rows, key=lambda row: str(row["name"]).casefold())


def usage(program: str = "skill-compass") -> str:
    return f"""用法:
  {program} [关键词]
  {program} --all [关键词]
  {program} --url

说明:
  查看个人 Skill 列表、说明、Codex 触发语句和可执行命令。

选项:
  --url       只输出 HTML 文档地址
  --all       同时包含 superpowers 等更广的本地 Skill 根目录
  -h, --help  显示帮助
"""


def main(
    argv: list[str] | None = None,
    *,
    home: Path | None = None,
    environ: Mapping[str, str] | None = None,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    actual_home = Path.home() if home is None else home
    actual_environ = os.environ if environ is None else environ
    out = sys.stdout if stdout is None else stdout
    err = sys.stderr if stderr is None else stderr
    include_all = False
    keywords: list[str] = []

    for argument in arguments:
        if argument == "--url":
            print(configured_url(actual_environ), file=out)
            return 0
        if argument == "--all":
            include_all = True
        elif argument in {"-h", "--help"}:
            print(usage(), end="", file=out)
            return 0
        elif argument.startswith("-"):
            print(f"未知参数: {argument}", file=err)
            print(usage(), end="", file=err)
            return 2
        else:
            keywords.append(argument)

    keyword = " ".join(keywords)
    rows = scan_skills(
        configured_roots(actual_home, actual_environ, include_all=include_all),
        configured_bin_dirs(actual_home, actual_environ),
        actual_home,
        keyword,
    )
    if not rows:
        suffix = f" 关键词: {keyword}" if keyword else ""
        print(f"没有找到匹配的 Skill。{suffix}", file=out)
        return 0

    title = "Skill Compass"
    if keyword:
        title += f" - 关键词: {keyword}"
    print(title, file=out)
    print(f"HTML 文档：{configured_url(actual_environ)}\n", file=out)
    for row in rows:
        commands = ", ".join(row["commands"]) if row["commands"] else "无固定命令"
        print(
            f"- {row['name']} | 命令: {commands} | 触发: 请用 {row['name']} ... | 说明: {row['description']}",
            file=out,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
