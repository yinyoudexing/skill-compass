#!/usr/bin/env python3
"""Fail a release when private paths, credentials, or generated artifacts leak."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKIP_PARTS = {".git", "__pycache__", ".playwright-cli"}
GENERATED_NAMES = {".DS_Store"}
TEXT_SUFFIXES = {
    "",
    ".css",
    ".html",
    ".js",
    ".json",
    ".md",
    ".mjs",
    ".py",
    ".sh",
    ".txt",
    ".yml",
    ".yaml",
}
FORBIDDEN = {
    "macOS temporary path": re.compile(r"/var/folders/[A-Za-z0-9_/.-]+"),
    "QQ email address": re.compile(r"\b\d{5,}@qq\.com\b", re.IGNORECASE),
    "GitHub token": re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b"),
    "private key": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
}
if local_user := os.environ.get("USER"):
    FORBIDDEN["current macOS user path"] = re.compile(
        rf"/Users/{re.escape(local_user)}(?:/|$)"
    )


def repository_files() -> list[Path]:
    try:
        result = subprocess.run(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return [path for path in ROOT.rglob("*") if path.is_file()]
    return [ROOT / line for line in result.stdout.splitlines() if line]


def main() -> int:
    failures: list[str] = []
    for path in repository_files():
        relative = path.relative_to(ROOT)
        if any(part in SKIP_PARTS for part in relative.parts):
            failures.append(f"generated artifact: {relative}")
            continue
        if path.name in GENERATED_NAMES or path.suffix == ".log":
            failures.append(f"generated artifact: {relative}")
            continue
        if path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for label, pattern in FORBIDDEN.items():
            if pattern.search(text):
                failures.append(f"{label}: {relative}")
    if failures:
        for failure in sorted(set(failures)):
            print(f"release hygiene failed: {failure}", file=sys.stderr)
        return 1
    print("release hygiene: clean")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
