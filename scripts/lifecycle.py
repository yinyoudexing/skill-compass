from __future__ import annotations

import hashlib
import inspect
import io
import json
import os
import re
import secrets
import shutil
import subprocess
import tarfile
import tempfile
import threading
import time
from pathlib import Path, PurePosixPath
from typing import Callable
from urllib.parse import quote, urlencode, urlparse
from urllib.request import Request, urlopen


CLI_VERSION = "1.5.9"
DISCOVERY_API = "https://skills.sh/api/search"
ALLOWED_AGENTS = {"codex", "claude-code", "cursor"}
SKILL_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$")
OWNER_REPO_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$")
DISCOVERY_SOURCE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}(?:/[A-Za-z0-9][A-Za-z0-9_.-]{0,99})?$")
BACKUP_ID_RE = re.compile(r"^\d{8}-\d{6}-[a-f0-9]{8}$")
CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
MAX_DISCOVERY_BYTES = 1_000_000
MAX_ARCHIVE_BYTES = 20 * 1024 * 1024
MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_TOTAL_BYTES = 20 * 1024 * 1024
MAX_README_BYTES = 512 * 1024


class LifecycleError(Exception):
    code = "lifecycle_error"


class ValidationError(LifecycleError):
    code = "validation_error"


class SecurityError(LifecycleError):
    code = "security_error"


class ManualInstallRequired(ValidationError):
    code = "manual_install_required"

    def __init__(self, message: str, details: dict[str, object]):
        super().__init__(message)
        self.details = details


class SelectedSkillLimitError(SecurityError):
    def __init__(
        self,
        reason: str,
        observed: dict[str, object],
        limits: dict[str, int],
        selected_prefix: PurePosixPath,
    ):
        super().__init__("所选 Skill 超过自动安装安全上限")
        self.reason = reason
        self.observed = observed
        self.limits = limits
        self.selected_prefix = selected_prefix


class ExpiredPreviewError(LifecycleError):
    code = "preview_expired"


class OperationBusyError(LifecycleError):
    code = "operation_busy"


class OperationNotFoundError(LifecycleError):
    code = "operation_not_found"


def clean_text(value: object, max_length: int = 500) -> str:
    if not isinstance(value, str):
        return ""
    return CONTROL_RE.sub("", value).strip()[:max_length]


def validate_skill_name(value: object) -> str:
    name = clean_text(value, 100)
    if not SKILL_NAME_RE.fullmatch(name):
        raise ValidationError("Skill 名称格式无效")
    return name


def validate_agents(value: object) -> list[str]:
    if not isinstance(value, list) or not value:
        raise ValidationError("至少选择一个 Agent")
    agents: list[str] = []
    for item in value:
        agent = clean_text(item, 32)
        if agent not in ALLOWED_AGENTS:
            raise ValidationError("包含不支持的 Agent")
        if agent not in agents:
            agents.append(agent)
    return agents


def validate_public_source(value: object) -> dict[str, str]:
    raw = clean_text(value, 500)
    if OWNER_REPO_RE.fullmatch(raw):
        owner, repo = raw.split("/", 1)
        return {
            "source": f"{owner}/{repo.removesuffix('.git')}",
            "owner": owner,
            "repo": repo.removesuffix(".git"),
            "ref": "",
            "subpath": "",
            "url": f"https://github.com/{owner}/{repo.removesuffix('.git')}",
        }

    parsed = urlparse(raw)
    if parsed.scheme != "https" or parsed.hostname != "github.com" or parsed.username or parsed.password or parsed.port:
        raise ValidationError("仅支持公开 GitHub HTTPS 地址或 owner/repo")
    parts = [part for part in parsed.path.split("/") if part]
    if len(parts) < 2 or not OWNER_REPO_RE.fullmatch("/".join(parts[:2])):
        raise ValidationError("GitHub 地址缺少 owner/repo")
    owner, repo = parts[0], parts[1].removesuffix(".git")
    ref = ""
    subpath = ""
    if len(parts) > 2:
        if len(parts) < 4 or parts[2] != "tree":
            raise ValidationError("仅支持仓库首页或 /tree/<ref>/<path> 地址")
        ref = parts[3]
        subpath = "/".join(parts[4:])
    path_parts = [owner, repo]
    if ref:
        path_parts.append(ref)
    path_parts.extend(item for item in subpath.split("/") if item)
    for part in path_parts:
        if part in {".", ".."} or not re.fullmatch(r"[A-Za-z0-9_.-]+", part):
            raise ValidationError("GitHub 地址包含无效路径")
    source = f"{owner}/{repo}"
    url = f"https://github.com/{source}"
    if ref:
        url += f"/tree/{quote(ref, safe='')}{('/' + subpath) if subpath else ''}"
    return {"source": source, "owner": owner, "repo": repo, "ref": ref, "subpath": subpath, "url": url}


def _read_response(response: object, max_bytes: int) -> bytes:
    content = response.read(max_bytes + 1)
    if len(content) > max_bytes:
        raise SecurityError("上游响应超过大小限制")
    return content


def discover_skills(query: object, limit: object = 10, opener: Callable = urlopen) -> list[dict[str, object]]:
    normalized_query = clean_text(query, 201)
    if len(normalized_query) < 2 or len(normalized_query) > 200:
        raise ValidationError("搜索词长度必须为 2 到 200 个字符")
    try:
        normalized_limit = max(1, min(int(limit), 20))
    except (TypeError, ValueError):
        normalized_limit = 10
    request = Request(
        f"{DISCOVERY_API}?{urlencode({'q': normalized_query, 'limit': normalized_limit})}",
        headers={"Accept": "application/json", "User-Agent": "Skill-Compass/3.0"},
    )
    try:
        with opener(request, timeout=8) as response:
            payload = json.loads(_read_response(response, MAX_DISCOVERY_BYTES).decode("utf-8"))
    except LifecycleError:
        raise
    except Exception as error:
        raise LifecycleError("在线搜索暂时不可用") from error
    raw_skills = payload.get("skills") if isinstance(payload, dict) else None
    if not isinstance(raw_skills, list):
        return []
    results: list[dict[str, object]] = []
    for position, raw in enumerate(raw_skills[:normalized_limit]):
        if not isinstance(raw, dict):
            continue
        skill_id = clean_text(raw.get("id"), 300)
        name = clean_text(raw.get("name"), 100)
        source = clean_text(raw.get("source"), 200)
        public_skill_id = clean_text(raw.get("skillId"), 120) or clean_text(skill_id.rsplit("/", 1)[-1], 120) or name
        if not skill_id or not name or not public_skill_id or not DISCOVERY_SOURCE_RE.fullmatch(source):
            continue
        installs = raw.get("installs")
        if not isinstance(installs, int) or installs < 0:
            installs = 0
        results.append(
            {
                "id": skill_id,
                "skillId": public_skill_id,
                "name": name,
                "source": source,
                "installs": installs,
                "isOfficial": raw.get("isOfficial") is True,
                "description": clean_text(raw.get("description"), 800),
                "url": f"https://skills.sh/{quote(skill_id, safe='/')}",
                "_position": position,
            }
        )
    folded_query = normalized_query.casefold()
    results.sort(
        key=lambda item: (
            not (str(item["name"]).casefold() == folded_query or str(item["skillId"]).casefold() == folded_query),
            not bool(item["isOfficial"]),
            -int(item["installs"]),
            int(item["_position"]),
        )
    )
    for item in results:
        item.pop("_position", None)
    return results


def safe_extract_tar(
    fileobj,
    destination: Path,
    *,
    max_file_bytes: int = MAX_FILE_BYTES,
    max_total_bytes: int = MAX_TOTAL_BYTES,
) -> list[Path]:
    destination = destination.resolve()
    destination.mkdir(parents=True, exist_ok=True)
    extracted: list[Path] = []
    total = 0
    try:
        archive = tarfile.open(fileobj=fileobj, mode="r:*")
    except tarfile.TarError as error:
        raise SecurityError("无法读取仓库压缩包") from error
    with archive:
        members = archive.getmembers()
        if len(members) > 5000:
            raise SecurityError("仓库文件数量超过限制")
        for member in members:
            pure = PurePosixPath(member.name)
            if pure.is_absolute() or not pure.parts or any(part in {"", ".", ".."} for part in pure.parts):
                raise SecurityError("压缩包包含路径逃逸")
            if member.islnk() or member.isdev() or member.isfifo():
                raise SecurityError("压缩包包含不允许的链接或设备文件")
            if not (member.isdir() or member.isreg() or member.issym()):
                raise SecurityError("压缩包包含不支持的文件类型")
            if member.size > max_file_bytes:
                raise SecurityError("压缩包包含超大文件")
            total += member.size
            if total > max_total_bytes:
                raise SecurityError("仓库解压后超过总大小限制")
            target = destination.joinpath(*pure.parts)
            try:
                target.resolve().relative_to(destination)
            except ValueError as error:
                raise SecurityError("压缩包包含路径逃逸") from error
            if member.issym():
                link_name = member.linkname
                link_path = PurePosixPath(link_name)
                if link_path.is_absolute() or not link_path.parts:
                    raise SecurityError("压缩包包含逃逸符号链接")
                try:
                    (target.parent / Path(link_name)).resolve().relative_to(destination)
                except ValueError as error:
                    raise SecurityError("压缩包包含逃逸符号链接") from error
                target.parent.mkdir(parents=True, exist_ok=True)
                if target.exists() or target.is_symlink():
                    raise SecurityError("压缩包包含重复路径")
                target.symlink_to(link_name)
                extracted.append(target)
                continue
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            source = archive.extractfile(member)
            if source is None:
                raise SecurityError("无法读取压缩包文件")
            with source, target.open("wb") as output:
                shutil.copyfileobj(source, output, length=64 * 1024)
            extracted.append(target)
    return extracted


def _validated_tar_members(archive: tarfile.TarFile, destination: Path) -> list[tuple[tarfile.TarInfo, PurePosixPath]]:
    members = archive.getmembers()
    if len(members) > 5000:
        raise SecurityError("仓库文件数量超过限制")
    validated: list[tuple[tarfile.TarInfo, PurePosixPath]] = []
    for member in members:
        pure = PurePosixPath(member.name)
        if pure.is_absolute() or not pure.parts or any(part in {"", ".", ".."} for part in pure.parts):
            raise SecurityError("压缩包包含路径逃逸")
        if member.islnk() or member.isdev() or member.isfifo():
            raise SecurityError("压缩包包含不允许的链接或设备文件")
        if not (member.isdir() or member.isreg() or member.issym()):
            raise SecurityError("压缩包包含不支持的文件类型")
        target = destination.joinpath(*pure.parts)
        try:
            target.resolve().relative_to(destination)
        except ValueError as error:
            raise SecurityError("压缩包包含路径逃逸") from error
        if member.issym():
            link_path = PurePosixPath(member.linkname)
            if link_path.is_absolute() or not link_path.parts:
                raise SecurityError("压缩包包含逃逸符号链接")
            try:
                (target.parent / Path(member.linkname)).resolve().relative_to(destination)
            except ValueError as error:
                raise SecurityError("压缩包包含逃逸符号链接") from error
        validated.append((member, pure))
    return validated


def _archive_skill_name(archive: tarfile.TarFile, member: tarfile.TarInfo, fallback: str) -> str:
    source = archive.extractfile(member)
    if source is None:
        return fallback
    with source:
        header = source.read(20_001)
    text = header[:20_000].decode("utf-8", errors="replace")
    match = re.search(r"(?m)^name:\s*['\"]?([^'\"\n]+)", text)
    return clean_text(match.group(1), 100) if match else fallback


def extract_selected_skill_tar(
    fileobj,
    destination: Path,
    skill_name: str,
    *,
    subpath: str = "",
    max_file_bytes: int = MAX_FILE_BYTES,
    max_total_bytes: int = MAX_TOTAL_BYTES,
) -> Path:
    """Validate the full archive, then extract and size-check only one Skill subtree."""
    destination = destination.resolve()
    destination.mkdir(parents=True, exist_ok=True)
    try:
        archive = tarfile.open(fileobj=fileobj, mode="r:*")
    except tarfile.TarError as error:
        raise SecurityError("无法读取仓库压缩包") from error
    with archive:
        members = _validated_tar_members(archive, destination)
        requested_subpath = PurePosixPath(subpath) if subpath else None
        candidates: list[PurePosixPath] = []
        for member, pure in members:
            if not member.isreg() or pure.name != "SKILL.md" or len(pure.parts) < 2:
                continue
            relative_parent = PurePosixPath(*pure.parts[1:-1])
            if requested_subpath and relative_parent != requested_subpath and requested_subpath not in relative_parent.parents:
                continue
            candidate_name = _archive_skill_name(archive, member, pure.parent.name)
            if candidate_name == skill_name or pure.parent.name == skill_name:
                candidates.append(pure.parent)
        if not candidates:
            raise ValidationError("仓库中找不到指定 Skill")
        selected_prefix = sorted(set(candidates), key=lambda path: (len(path.parts), path.as_posix()))[0]
        selected_members = [
            (member, pure)
            for member, pure in members
            if pure == selected_prefix or selected_prefix in pure.parents
        ]
        regular_members = [(member, pure) for member, pure in selected_members if member.isreg()]
        total = sum(member.size for member, _pure in regular_members)
        oversized = [(member, pure) for member, pure in regular_members if member.size > max_file_bytes]
        limits = {"fileBytes": max_file_bytes, "totalBytes": max_total_bytes}
        if oversized:
            member, pure = max(oversized, key=lambda item: item[0].size)
            raise SelectedSkillLimitError(
                "file_too_large",
                {"file": pure.relative_to(selected_prefix).as_posix(), "bytes": member.size},
                limits,
                selected_prefix,
            )
        if total > max_total_bytes:
            raise SelectedSkillLimitError(
                "total_too_large",
                {"bytes": total, "fileCount": len(regular_members)},
                limits,
                selected_prefix,
            )

        for member, pure in selected_members:
            target = destination.joinpath(*pure.parts)
            if member.issym():
                target.parent.mkdir(parents=True, exist_ok=True)
                if target.exists() or target.is_symlink():
                    raise SecurityError("压缩包包含重复路径")
                target.symlink_to(member.linkname)
                continue
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists() or target.is_symlink():
                raise SecurityError("压缩包包含重复路径")
            source = archive.extractfile(member)
            if source is None:
                raise SecurityError("无法读取压缩包文件")
            with source, target.open("wb") as output:
                shutil.copyfileobj(source, output, length=64 * 1024)
        return destination.joinpath(*selected_prefix.parts)


AUDIT_RULES = (
    ("high", "piped-shell", re.compile(r"(?:curl|wget)[^\n|]{0,500}\|\s*(?:ba)?sh\b", re.I), "下载内容被直接交给 shell 执行"),
    ("high", "privilege", re.compile(r"\bsudo\b", re.I), "包含提权命令 sudo"),
    ("high", "destructive-root", re.compile(r"\brm\s+-[^\n]*r[^\n]*f[^\n]*(?:\s/\s*$|\$HOME|~)", re.I | re.M), "可能执行大范围破坏性删除"),
    ("high", "encoded-exec", re.compile(r"base64[^\n]{0,200}(?:decode|--decode)[^\n]{0,200}(?:exec|eval|sh)", re.I), "可能执行编码后的载荷"),
    ("medium", "credential-path", re.compile(r"(?:\.ssh|\.aws|\.gnupg|keychain|credentials)", re.I), "访问常见凭据目录"),
    ("medium", "network-upload", re.compile(r"(?:requests\.post|fetch\s*\(|curl\s+[^\n]*(?:-d|--data|--upload-file))", re.I), "包含网络上传行为"),
    ("medium", "dynamic-eval", re.compile(r"\b(?:eval|exec)\s*\(", re.I), "包含动态代码执行"),
)


def audit_text(value: str) -> dict[str, object]:
    findings: list[dict[str, str]] = []
    for severity, rule, pattern, message in AUDIT_RULES:
        if pattern.search(value):
            findings.append({"severity": severity, "rule": rule, "message": message})
    levels = {item["severity"] for item in findings}
    level = "high" if "high" in levels else "medium" if "medium" in levels else "low"
    return {"level": level, "findings": findings}


def _manual_section_key(title: str) -> str:
    normalized = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", title.casefold()).strip()
    if re.search(r"\b(requirements?|prerequisites?|dependencies)\b", normalized) or "环境要求" in normalized or "依赖" in normalized:
        return "requirements"
    if re.search(r"\b(installation|install|setup|quick start|getting started)\b", normalized) or "安装" in normalized or "快速开始" in normalized:
        return "install"
    return ""


def _normalize_readme_structure(readme: str) -> str:
    normalized = readme[:MAX_README_BYTES]
    normalized = re.sub(r"[ \t]+(?=#{1,6}[ \t]+)", "\n", normalized)
    normalized = re.sub(
        r"\s*\*{1,2}(requirements?|prerequisites?|dependencies)\s*:\*{1,2}\s*",
        lambda match: f"\n## {match.group(1)}\n",
        normalized,
        flags=re.I,
    )
    for title in ("quick start", "other ai agents"):
        normalized = re.sub(
            rf"(?im)^(#{{1,6}}[ \t]+{title})(?=[ \t]+)",
            r"\1\n",
            normalized,
        )
    return normalized


def _readme_sections(readme: str) -> dict[str, list[str]]:
    sections = {"requirements": [], "install": []}
    current = ""
    current_level = 0
    for raw_line in _normalize_readme_structure(readme).splitlines():
        heading = re.match(r"^\s{0,3}(#{1,6})\s+(.+?)\s*#*\s*$", raw_line)
        if heading:
            level = len(heading.group(1))
            section_key = _manual_section_key(heading.group(2))
            if section_key:
                current = section_key
                current_level = level
            elif not current or level <= current_level:
                current = ""
                current_level = 0
            continue
        if current and sum(len(line) for line in sections[current]) < 80_000:
            sections[current].append(raw_line[:2_000])
    return sections


def _plain_requirement(line: str) -> str:
    value = re.sub(r"^\s*(?:[-*+]|\d+[.)])\s+", "", line).strip()
    value = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", value)
    value = value.replace("`", "").replace("**", "").replace("__", "")
    if not value or value.startswith(("```", "<")):
        return ""
    return clean_text(value, 240)


def _commands_from_markdown(lines: list[str]) -> list[str]:
    text = "\n".join(lines)
    commands: list[str] = []
    for match in re.finditer(r"```(?:bash|sh|shell|zsh)?[^\n]*\n(.*?)```", text, re.I | re.S):
        pending = ""
        for raw_line in match.group(1).splitlines():
            line = raw_line.strip()
            if line.startswith("$ "):
                line = line[2:].strip()
            if not line or line.startswith("#"):
                continue
            pending = f"{pending}\n{line}".strip() if pending else line
            if line.endswith("\\"):
                continue
            command = clean_text(pending, 1_000)
            if command and command not in commands:
                commands.append(command)
            pending = ""
            if len(commands) >= 20:
                return commands
        if pending:
            command = clean_text(pending, 1_000)
            if command and command not in commands:
                commands.append(command)
    for match in re.finditer(r"(?<!`)`([^`\n]{1,1000})`(?!`)", text):
        command = clean_text(match.group(1), 1_000)
        if (
            command
            and not command.endswith("--host")
            and re.search(r"(?:^|[;&|]\s*)(?:git|cd|npm|npx|bun|brew|pip|python|bash|sh|clawhub|\./)", command, re.I)
            and command not in commands
        ):
            commands.append(command)
        if len(commands) >= 20:
            break
    return commands


def build_manual_guide(
    readme: str,
    *,
    source: dict[str, str],
    commit: str,
    readme_path: str = "",
    agents: list[str] | None = None,
    truncated: bool = False,
) -> dict[str, object]:
    sections = _readme_sections(readme)
    requirements: list[str] = []
    in_fence = False
    for line in sections["requirements"]:
        if line.strip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        for part in re.split(r"\s*,\s*", line):
            requirement = _plain_requirement(part)
            if requirement and requirement not in requirements:
                requirements.append(requirement)
            if len(requirements) >= 8:
                break
        if len(requirements) >= 8:
            break

    preferred_agents = agents or ["codex"]
    commands = _commands_from_markdown(sections["install"])
    for agent in preferred_agents:
        flag = {"codex": "codex", "claude-code": "claude-code", "cursor": "cursor"}.get(agent)
        if flag and re.search(r"\./setup\s+--host\s+", readme, re.I) and re.search(rf"--host\s+{re.escape(flag)}\b", readme, re.I):
            preferred_command = f"./setup --host {flag}"
            if preferred_command not in commands:
                commands.append(preferred_command)
    agent_tokens = {"codex": ("codex",), "claude-code": ("claude",), "cursor": ("cursor",)}

    def priority(command: str) -> tuple[int, int]:
        folded = command.casefold()
        for index, agent in enumerate(preferred_agents):
            if any(token in folded for token in agent_tokens.get(agent, ())):
                return (index, 0)
        if any(token in folded for tokens in agent_tokens.values() for token in tokens):
            return (len(preferred_agents) + 1, 0)
        return (len(preferred_agents), 0)

    normalized_commands: list[dict[str, object]] = []
    for command in sorted(enumerate(commands), key=lambda item: (*priority(item[1]), item[0]))[:12]:
        value = command[1]
        audit = audit_text(value)
        normalized_commands.append(
            {
                "command": value,
                "risk": audit["level"],
                "findings": audit["findings"],
                "copyAllowed": audit["level"] != "high",
            }
        )
    repository_url = f"https://github.com/{source['source']}"
    source_url = f"{repository_url}/tree/{commit}"
    readme_url = f"{repository_url}/blob/{commit}/{quote(readme_path, safe='/')}" if readme_path else repository_url
    return {
        "sourceUrl": source_url,
        "readmeUrl": readme_url,
        "status": "upstream_unverified" if readme.strip() else "unavailable",
        "requirements": requirements,
        "commands": normalized_commands,
        "truncated": truncated is True,
    }


def _read_archive_readme(
    archive_bytes: bytes,
    selected_prefix: PurePosixPath,
) -> tuple[str, str, bool]:
    try:
        archive = tarfile.open(fileobj=io.BytesIO(archive_bytes), mode="r:*")
    except tarfile.TarError:
        return "", "", False
    with archive:
        repository_prefix = PurePosixPath(selected_prefix.parts[0])
        candidates: list[tuple[int, str, tarfile.TarInfo, PurePosixPath]] = []
        for member in archive.getmembers():
            pure = PurePosixPath(member.name)
            if not member.isreg() or not pure.name.casefold().startswith("readme"):
                continue
            if pure.parent == selected_prefix:
                candidates.append((0, pure.as_posix(), member, pure))
            elif pure.parent == repository_prefix:
                candidates.append((1, pure.as_posix(), member, pure))
        if not candidates:
            return "", "", False
        _rank, _name, member, pure = sorted(candidates, key=lambda item: (item[0], item[1]))[0]
        stream = archive.extractfile(member)
        if stream is None:
            return "", "", False
        with stream:
            raw = stream.read(MAX_README_BYTES + 1)
        truncated = len(raw) > MAX_README_BYTES
        relative = pure.relative_to(repository_prefix).as_posix()
        return raw[:MAX_README_BYTES].decode("utf-8", errors="replace"), relative, truncated


def _fetch_pinned_readme(
    source: dict[str, str],
    commit: str,
    *,
    opener: Callable = urlopen,
) -> tuple[str, str, bool]:
    candidates: list[str] = []
    if source.get("subpath"):
        candidates.extend(f"{source['subpath']}/{name}" for name in ("README.md", "README", "readme.md"))
    candidates.extend(("README.md", "README", "readme.md"))
    for path in dict.fromkeys(candidates):
        request = Request(
            f"https://raw.githubusercontent.com/{quote(source['owner'])}/{quote(source['repo'])}/{commit}/{quote(path, safe='/')}",
            headers={"Accept": "text/plain", "User-Agent": "Skill-Compass/3.0"},
        )
        try:
            with opener(request, timeout=10) as response:
                raw = response.read(MAX_README_BYTES + 1)
        except Exception:
            continue
        if not raw:
            continue
        truncated = len(raw) > MAX_README_BYTES
        return raw[:MAX_README_BYTES].decode("utf-8", errors="replace"), path, truncated
    return "", "", False


def audit_tree(root: Path) -> dict[str, object]:
    findings: list[dict[str, object]] = []
    file_count = 0
    total_bytes = 0
    for path in sorted(root.rglob("*"), key=lambda item: item.as_posix()):
        try:
            if path.is_symlink():
                findings.append(
                    {"severity": "high", "rule": "symlink", "file": path.relative_to(root).as_posix(), "line": 0, "message": "Skill 包含符号链接"}
                )
                continue
            if not path.is_file():
                continue
            size = path.stat().st_size
        except OSError:
            continue
        file_count += 1
        total_bytes += size
        if size > MAX_FILE_BYTES:
            findings.append(
                {"severity": "high", "rule": "large-file", "file": path.relative_to(root).as_posix(), "line": 0, "message": "文件超过 2 MB"}
            )
            continue
        try:
            raw = path.read_bytes()
            if b"\x00" in raw[:4096]:
                continue
            text = raw.decode("utf-8", errors="replace")
        except OSError:
            continue
        for severity, rule, pattern, message in AUDIT_RULES:
            for match in pattern.finditer(text):
                findings.append(
                    {
                        "severity": severity,
                        "rule": rule,
                        "file": path.relative_to(root).as_posix(),
                        "line": text.count("\n", 0, match.start()) + 1,
                        "message": message,
                    }
                )
                if len(findings) >= 100:
                    break
            if len(findings) >= 100:
                break
    levels = {item["severity"] for item in findings}
    level = "high" if "high" in levels else "medium" if "medium" in levels else "low"
    return {
        "level": level,
        "installAllowed": level != "high",
        "requiresConfirmation": level == "medium",
        "findings": findings,
        "fileCount": file_count,
        "totalBytes": total_bytes,
    }


def detect_agents(home: Path | None = None, which: Callable[[str], str | None] = shutil.which) -> list[dict[str, object]]:
    home = home or Path.home()
    cli_available = bool(which("node") and which("npx"))
    configs = (
        ("codex", "Codex", home / ".codex"),
        ("claude-code", "Claude Code", home / ".claude"),
        ("cursor", "Cursor", home / ".cursor"),
    )
    return [
        {
            "id": agent_id,
            "name": name,
            "detected": path.exists(),
            "available": cli_available,
            "globalRoot": str(path / "skills"),
            "default": agent_id == "codex",
        }
        for agent_id, name, path in configs
    ]


def build_cli_command(action: str, payload: dict[str, object], *, npx: str | None = None) -> list[str]:
    npx_path = npx or shutil.which("npx")
    if not npx_path:
        raise LifecycleError("未找到 npx，无法管理 Skill")
    prefix = [npx_path, "-y", f"skills@{CLI_VERSION}"]
    if action == "install":
        source_info = validate_public_source(payload.get("source"))
        source = source_info["url"] if source_info["ref"] else source_info["source"]
        skill = validate_skill_name(payload.get("skill"))
        agents = validate_agents(payload.get("agents"))
        return [*prefix, "add", source, "--skill", skill, "-g", "-a", *agents, "-y"]
    if action in {"update", "updateAll"}:
        raw_skills = payload.get("skills", [])
        if not isinstance(raw_skills, list):
            raise ValidationError("更新列表格式无效")
        skills = [validate_skill_name(item) for item in raw_skills]
        if action == "update" and not skills:
            raise ValidationError("请选择要更新的 Skill")
        return [*prefix, "update", *skills, "-g", "-y"]
    if action == "uninstall":
        skill = validate_skill_name(payload.get("skill"))
        agents = validate_agents(payload.get("agents"))
        return [*prefix, "remove", skill, "-g", "-a", *agents, "-y"]
    raise ValidationError("不支持的 CLI 操作")


def run_cli(command: list[str], *, timeout: int = 180) -> dict[str, object]:
    environment = os.environ.copy()
    environment["DISABLE_TELEMETRY"] = "1"
    environment["DO_NOT_TRACK"] = "1"
    try:
        completed = subprocess.run(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=timeout,
            check=False,
            shell=False,
            env=environment,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise LifecycleError("Skill 管理命令无法完成") from error
    stdout = clean_text(completed.stdout, 4000)
    stderr = clean_text(completed.stderr, 4000)
    if completed.returncode != 0:
        raise LifecycleError(stderr or stdout or "Skill 管理命令失败")
    return {"returnCode": completed.returncode, "output": stdout}


class PreviewStore:
    def __init__(self, ttl_seconds: int = 600, clock: Callable[[], float] = time.time):
        self.ttl_seconds = ttl_seconds
        self.clock = clock
        self._lock = threading.RLock()
        self._items: dict[str, dict[str, object]] = {}

    def create(
        self,
        action: str,
        payload: dict[str, object],
        audit: dict[str, object],
        details: dict[str, object] | None = None,
    ) -> dict[str, object]:
        token = secrets.token_urlsafe(32)
        expires_at = self.clock() + self.ttl_seconds
        record = {
            "previewToken": token,
            "action": action,
            "payload": json.loads(json.dumps(payload)),
            "audit": json.loads(json.dumps(audit)),
            "expiresAt": expires_at,
        }
        if details:
            record.update(json.loads(json.dumps(details)))
        with self._lock:
            self._items[token] = record
        return json.loads(json.dumps(record))

    def get(self, token: object) -> dict[str, object]:
        normalized = clean_text(token, 200)
        with self._lock:
            record = self._items.get(normalized)
            if record is None:
                raise ExpiredPreviewError("预览不存在或已经使用")
            if float(record["expiresAt"]) < self.clock():
                self._items.pop(normalized, None)
                raise ExpiredPreviewError("预览已过期，请重新检查")
            return json.loads(json.dumps(record))

    def consume(self, token: object) -> dict[str, object]:
        record = self.get(token)
        with self._lock:
            self._items.pop(record["previewToken"], None)
        return record


def _remove_existing(path: Path) -> None:
    if path.is_symlink() or path.is_file():
        path.unlink(missing_ok=True)
    elif path.is_dir():
        shutil.rmtree(path)


def _directory_size(path: Path) -> int:
    total = 0
    for child in path.rglob("*"):
        try:
            if child.is_file() and not child.is_symlink():
                total += child.stat().st_size
        except OSError:
            continue
    return total


class BackupManager:
    def __init__(self, base_dir: Path, allowed_roots: list[Path] | None = None):
        self.base_dir = base_dir
        self.allowed_roots = [root.resolve() for root in allowed_roots] if allowed_roots else []

    def _validate_original(self, path: Path) -> Path:
        normalized = path.expanduser().absolute()
        if not self.allowed_roots:
            return normalized
        comparable = normalized.parent.resolve() / normalized.name
        if not any(comparable == root or root in comparable.parents for root in self.allowed_roots):
            raise SecurityError("备份目标不在允许目录内")
        return normalized

    def create(self, action: str, paths: list[Path]) -> dict[str, object]:
        backup_id = f"{time.strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(4)}"
        directory = self.base_dir / backup_id
        data_dir = directory / "data"
        data_dir.mkdir(parents=True, exist_ok=False)
        entries: list[dict[str, object]] = []
        for index, raw_path in enumerate(dict.fromkeys(paths)):
            path = self._validate_original(raw_path)
            backup_name = f"{index:04d}"
            backup_path = data_dir / backup_name
            if path.is_symlink():
                entries.append({"original": str(path), "kind": "symlink", "target": os.readlink(path), "backup": ""})
            elif path.is_file():
                shutil.copy2(path, backup_path)
                entries.append({"original": str(path), "kind": "file", "backup": f"data/{backup_name}"})
            elif path.is_dir():
                shutil.copytree(path, backup_path, symlinks=True)
                entries.append({"original": str(path), "kind": "directory", "backup": f"data/{backup_name}"})
            else:
                entries.append({"original": str(path), "kind": "missing", "backup": ""})
        manifest = {
            "id": backup_id,
            "action": clean_text(action, 40),
            "createdAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "entries": entries,
        }
        (directory / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        manifest["sizeBytes"] = _directory_size(directory)
        return manifest

    def _load(self, backup_id: object) -> tuple[Path, dict[str, object]]:
        normalized = clean_text(backup_id, 120)
        if not BACKUP_ID_RE.fullmatch(normalized):
            raise ValidationError("备份 ID 无效")
        directory = self.base_dir / normalized
        manifest_path = directory / "manifest.json"
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise ValidationError("找不到可恢复的备份") from error
        if not isinstance(manifest, dict) or manifest.get("id") != normalized or not isinstance(manifest.get("entries"), list):
            raise SecurityError("备份清单格式无效")
        return directory, manifest

    def list(self) -> list[dict[str, object]]:
        if not self.base_dir.is_dir():
            return []
        records: list[dict[str, object]] = []
        for manifest_path in sorted(self.base_dir.glob("*/manifest.json"), reverse=True):
            try:
                record = json.loads(manifest_path.read_text(encoding="utf-8"))
                if not isinstance(record, dict) or not BACKUP_ID_RE.fullmatch(str(record.get("id", ""))):
                    continue
                record["sizeBytes"] = _directory_size(manifest_path.parent)
                records.append(record)
            except (OSError, json.JSONDecodeError):
                continue
        return records

    def restore(self, backup_id: object) -> dict[str, object]:
        directory, manifest = self._load(backup_id)
        prepared: list[tuple[Path, object, Path | None, str]] = []
        for entry in manifest["entries"]:
            if not isinstance(entry, dict):
                raise SecurityError("备份条目格式无效")
            original = self._validate_original(Path(str(entry.get("original", ""))))
            kind = entry.get("kind")
            if kind == "missing":
                prepared.append((original, kind, None, ""))
                continue
            if kind == "symlink":
                prepared.append((original, kind, None, str(entry.get("target", ""))))
                continue
            relative = PurePosixPath(str(entry.get("backup", "")))
            if relative.is_absolute() or ".." in relative.parts:
                raise SecurityError("备份文件路径无效")
            source = directory.joinpath(*relative.parts)
            try:
                source.resolve().relative_to(directory.resolve())
            except ValueError as error:
                raise SecurityError("备份文件路径逃逸") from error
            if kind == "file" and source.is_file():
                prepared.append((original, kind, source, ""))
            elif kind == "directory" and source.is_dir():
                prepared.append((original, kind, source, ""))
            else:
                raise SecurityError("备份内容不完整")

        for original, kind, source, target in prepared:
            _remove_existing(original)
            if kind == "missing":
                continue
            original.parent.mkdir(parents=True, exist_ok=True)
            if kind == "symlink":
                original.symlink_to(target)
            elif kind == "file" and source is not None:
                shutil.copy2(source, original)
            elif kind == "directory" and source is not None:
                shutil.copytree(source, original, symlinks=True)
        return {"restored": True, "backupId": manifest["id"], "action": manifest.get("action", "")}


class OperationManager:
    def __init__(self, executor: Callable[[dict[str, object], Callable[[str, int, str], None]], dict[str, object]]):
        self.executor = executor
        self._lock = threading.RLock()
        self._operations: dict[str, dict[str, object]] = {}
        self._active: str | None = None

    def start(self, preview: dict[str, object]) -> dict[str, object]:
        with self._lock:
            if self._active:
                active = self._operations.get(self._active)
                if active and active.get("status") in {"queued", "running"}:
                    raise OperationBusyError("已有 Skill 管理操作正在执行")
            operation_id = f"op-{int(time.time())}-{secrets.token_hex(4)}"
            record = {
                "id": operation_id,
                "operationId": operation_id,
                "action": preview.get("action", ""),
                "status": "queued",
                "phase": "queued",
                "progress": 0,
                "message": "操作已排队",
                "createdAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            }
            self._operations[operation_id] = record
            self._active = operation_id
        thread = threading.Thread(target=self._run, args=(operation_id, preview), daemon=True)
        thread.start()
        return {"operationId": operation_id, "status": "queued"}

    def _run(self, operation_id: str, preview: dict[str, object]) -> None:
        def progress(phase: str, percent: int, message: str) -> None:
            with self._lock:
                record = self._operations[operation_id]
                record.update(
                    status="running",
                    phase=clean_text(phase, 40),
                    progress=max(0, min(int(percent), 100)),
                    message=clean_text(message, 500),
                )

        progress("starting", 5, "正在准备操作")
        try:
            result = self.executor(preview, progress)
        except Exception as error:
            with self._lock:
                record = self._operations[operation_id]
                record.update(status="failed", phase="failed", progress=100, message=clean_text(str(error), 500) or "操作失败")
        else:
            with self._lock:
                record = self._operations[operation_id]
                record.update(status="completed", phase="completed", progress=100, message="操作已完成", result=result)
        finally:
            with self._lock:
                if self._active == operation_id:
                    self._active = None

    def get(self, operation_id: object) -> dict[str, object]:
        normalized = clean_text(operation_id, 120)
        with self._lock:
            record = self._operations.get(normalized)
            if record is None:
                raise OperationNotFoundError("找不到该操作")
            return json.loads(json.dumps(record))


def skill_lock_path(home: Path | None = None, environment: dict[str, str] | None = None) -> Path:
    environment = os.environ if environment is None else environment
    xdg_state = environment.get("XDG_STATE_HOME")
    if xdg_state:
        return Path(xdg_state) / "skills" / ".skill-lock.json"
    return (home or Path.home()) / ".agents" / ".skill-lock.json"


def load_skill_lock(path: Path | None = None) -> dict[str, object]:
    target = path or skill_lock_path()
    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"version": 3, "skills": {}}
    if not isinstance(payload, dict) or not isinstance(payload.get("skills"), dict):
        return {"version": 3, "skills": {}}
    return payload


def _skill_folder_path(skill_path: object) -> str:
    normalized = clean_text(skill_path, 800).replace("\\", "/").strip("/")
    if normalized.lower().endswith("/skill.md"):
        return normalized[:-9].rstrip("/")
    if normalized.lower() == "skill.md":
        return ""
    return normalized.rstrip("/")


def check_update_statuses(lock: dict[str, object], opener: Callable = urlopen) -> dict[str, str]:
    entries = lock.get("skills") if isinstance(lock, dict) else None
    if not isinstance(entries, dict):
        return {}
    groups: dict[tuple[str, str], list[tuple[str, dict[str, object]]]] = {}
    statuses: dict[str, str] = {}
    for name, raw_entry in entries.items():
        if not isinstance(name, str) or not isinstance(raw_entry, dict):
            continue
        if raw_entry.get("sourceType") != "github" or not raw_entry.get("skillFolderHash") or not raw_entry.get("skillPath"):
            continue
        source = clean_text(raw_entry.get("source"), 300)
        ref = clean_text(raw_entry.get("ref"), 120) or "HEAD"
        try:
            normalized_source = validate_public_source(source)["source"]
        except ValidationError:
            statuses[name] = "unknown"
            continue
        groups.setdefault((normalized_source, ref), []).append((name, raw_entry))
        statuses[name] = "unknown"

    for (source, ref), group in groups.items():
        owner, repo = source.split("/", 1)
        request = Request(
            f"https://api.github.com/repos/{quote(owner)}/{quote(repo)}/git/trees/{quote(ref, safe='')}?recursive=1",
            headers={"Accept": "application/vnd.github+json", "User-Agent": "Skill-Compass/3.0"},
        )
        try:
            with opener(request, timeout=10) as response:
                payload = json.loads(_read_response(response, MAX_ARCHIVE_BYTES).decode("utf-8"))
        except Exception:
            continue
        raw_tree = payload.get("tree") if isinstance(payload, dict) else None
        if not isinstance(raw_tree, list):
            continue
        tree = {
            clean_text(item.get("path"), 1000): clean_text(item.get("sha"), 80)
            for item in raw_tree
            if isinstance(item, dict) and item.get("type") == "tree"
        }
        root_sha = clean_text(payload.get("sha"), 80)
        for name, entry in group:
            folder = _skill_folder_path(entry.get("skillPath"))
            latest = root_sha if not folder else tree.get(folder, "")
            if not latest:
                statuses[name] = "missing"
            elif latest == clean_text(entry.get("skillFolderHash"), 80):
                statuses[name] = "current"
            else:
                statuses[name] = "available"
    return statuses


def management_for_skill(
    name: str,
    root_label: str,
    lock: dict[str, object],
    update_statuses: dict[str, str] | None = None,
) -> dict[str, object]:
    entries = lock.get("skills") if isinstance(lock, dict) else None
    entry = entries.get(name) if isinstance(entries, dict) else None
    agents = ["codex"] if root_label == "Codex" else ["universal"] if root_label == "个人" else []
    if not isinstance(entry, dict):
        return {
            "managed": False,
            "source": "",
            "agents": agents,
            "installedAt": "",
            "updatedAt": "",
            "updateStatus": "unmanaged",
        }
    return {
        "managed": True,
        "source": clean_text(entry.get("source") or entry.get("sourceUrl"), 300),
        "agents": agents,
        "installedAt": clean_text(entry.get("installedAt"), 80),
        "updatedAt": clean_text(entry.get("updatedAt"), 80),
        "updateStatus": (update_statuses or {}).get(name, "unknown" if entry.get("skillFolderHash") else "unmanaged"),
    }


def content_fingerprint(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*"), key=lambda item: item.as_posix()):
        if not path.is_file() or path.is_symlink():
            continue
        digest.update(path.relative_to(root).as_posix().encode("utf-8"))
        digest.update(path.read_bytes())
    return digest.hexdigest()


def resolve_github_commit(source: dict[str, str], opener: Callable = urlopen) -> str:
    ref = source.get("ref") or "HEAD"
    if re.fullmatch(r"[0-9a-fA-F]{40}", ref):
        return ref.lower()
    request = Request(
        f"https://api.github.com/repos/{quote(source['owner'])}/{quote(source['repo'])}/commits/{quote(ref, safe='')}",
        headers={"Accept": "application/vnd.github+json", "User-Agent": "Skill-Compass/3.0"},
    )
    try:
        with opener(request, timeout=10) as response:
            payload = json.loads(_read_response(response, MAX_DISCOVERY_BYTES).decode("utf-8"))
    except Exception:
        payload = None
    sha = clean_text(payload.get("sha") if isinstance(payload, dict) else None, 64)
    if re.fullmatch(r"[0-9a-fA-F]{40}", sha):
        return sha.lower()

    atom_request = Request(
        f"https://github.com/{quote(source['owner'])}/{quote(source['repo'])}/commits/{quote(ref, safe='')}.atom",
        headers={"Accept": "application/atom+xml", "User-Agent": "Skill-Compass/3.0"},
    )
    try:
        with opener(atom_request, timeout=10) as response:
            atom = _read_response(response, MAX_DISCOVERY_BYTES).decode("utf-8", errors="replace")
    except Exception as error:
        raise LifecycleError("无法确认 GitHub 仓库版本") from error
    match = re.search(r"/commit/([0-9a-fA-F]{40})(?:[\"'/?#<]|$)", atom)
    if not match:
        raise LifecycleError("GitHub 返回了无效版本信息")
    return match.group(1).lower()


def _manual_install_details(
    *,
    reason: str,
    source: dict[str, str],
    skill: str,
    commit: str,
    observed: dict[str, object],
    limits: dict[str, int],
    guide: dict[str, object],
) -> dict[str, object]:
    return {
        "reason": reason,
        "source": source["source"],
        "skill": skill,
        "commit": commit,
        "observed": observed,
        "limits": limits,
        "guide": guide,
    }


def inspect_public_skill(
    source_value: object,
    skill_name: object,
    opener: Callable = urlopen,
    *,
    agents: list[str] | None = None,
) -> dict[str, object]:
    source = validate_public_source(source_value)
    name = validate_skill_name(skill_name)
    commit = resolve_github_commit(source, opener=opener)
    request = Request(
        f"https://codeload.github.com/{quote(source['owner'])}/{quote(source['repo'])}/tar.gz/{commit}",
        headers={"Accept": "application/gzip", "User-Agent": "Skill-Compass/3.0"},
    )
    try:
        with opener(request, timeout=20) as response:
            archive_bytes = response.read(MAX_ARCHIVE_BYTES + 1)
    except Exception as error:
        raise LifecycleError("无法下载公开 Skill") from error
    if len(archive_bytes) > MAX_ARCHIVE_BYTES:
        readme, readme_path, truncated = _fetch_pinned_readme(source, commit, opener=opener)
        guide = build_manual_guide(
            readme,
            source=source,
            commit=commit,
            readme_path=readme_path,
            agents=agents,
            truncated=truncated,
        )
        raise ManualInstallRequired(
            "仓库压缩包超过自动预览安全上限，请按上游说明手动安装",
            _manual_install_details(
                reason="archive_too_large",
                source=source,
                skill=name,
                commit=commit,
                observed={"bytes": len(archive_bytes), "truncated": True},
                limits={"archiveBytes": MAX_ARCHIVE_BYTES, "fileBytes": MAX_FILE_BYTES, "totalBytes": MAX_TOTAL_BYTES},
                guide=guide,
            ),
        )
    with tempfile.TemporaryDirectory(prefix="skill-help-preview-") as temp:
        root = Path(temp).resolve()
        try:
            selected = extract_selected_skill_tar(io.BytesIO(archive_bytes), root, name, subpath=source["subpath"])
        except SelectedSkillLimitError as error:
            readme, readme_path, truncated = _read_archive_readme(archive_bytes, error.selected_prefix)
            guide = build_manual_guide(
                readme,
                source=source,
                commit=commit,
                readme_path=readme_path,
                agents=agents,
                truncated=truncated,
            )
            raise ManualInstallRequired(
                "该 Skill 超过自动安装安全上限，请按上游说明手动安装",
                _manual_install_details(
                    reason=error.reason,
                    source=source,
                    skill=name,
                    commit=commit,
                    observed=error.observed,
                    limits=error.limits,
                    guide=guide,
                ),
            ) from error
        selected_prefix = PurePosixPath(*selected.relative_to(root).parts)
        readme, readme_path, truncated = _read_archive_readme(archive_bytes, selected_prefix)
        guide = build_manual_guide(
            readme,
            source=source,
            commit=commit,
            readme_path=readme_path,
            agents=agents,
            truncated=truncated,
        )
        setup_commands = [
            item
            for item in guide["commands"]
            if re.search(r"(?:^|[\s;&])(?:\./)?setup(?:\.sh)?(?:\s|$)", str(item.get("command", "")), re.I)
        ]
        if selected.parent == root and setup_commands:
            raise ManualInstallRequired(
                "该仓库需要运行自定义 setup，请按上游说明手动安装",
                _manual_install_details(
                    reason="custom_setup_required",
                    source=source,
                    skill=name,
                    commit=commit,
                    observed={"setupCommandCount": len(setup_commands)},
                    limits={"fileBytes": MAX_FILE_BYTES, "totalBytes": MAX_TOTAL_BYTES},
                    guide=guide,
                ),
            )
        audit = audit_tree(selected)
        audit["fingerprint"] = content_fingerprint(selected)
        audit["commit"] = commit
        audit["source"] = source["source"]
        return audit


class LifecycleCoordinator:
    def __init__(
        self,
        *,
        home: Path | None = None,
        skill_roots: list[Path] | None = None,
        backup_dir: Path | None = None,
        inspector: Callable[[object, object], dict[str, object]] = inspect_public_skill,
        runner: Callable[[list[str]], dict[str, object]] = run_cli,
        npx: str | None = None,
    ):
        self.home = (home or Path.home()).resolve()
        self.skill_roots = skill_roots or [self.home / ".agents" / "skills", self.home / ".codex" / "skills"]
        self.lock_path = skill_lock_path(self.home, environment={})
        allowed_roots = [
            self.home / ".agents",
            self.home / ".codex",
            self.home / ".claude",
            self.home / ".cursor",
            self.lock_path.parent,
        ]
        self.backup_manager = BackupManager(
            backup_dir or self.home / ".local" / "share" / "skill-help" / "backups",
            allowed_roots=allowed_roots,
        )
        self.inspector = inspector
        self.runner = runner
        self.npx = npx
        self.previews = PreviewStore()
        self.operations = OperationManager(self._execute_preview)

    def _agent_paths(self, skill_name: str, agents: list[str]) -> list[Path]:
        roots = {
            "codex": self.home / ".codex" / "skills",
            "claude-code": self.home / ".claude" / "skills",
            "cursor": self.home / ".cursor" / "skills",
        }
        paths = [self.home / ".agents" / "skills" / skill_name, self.lock_path]
        paths.extend(roots[agent] / skill_name for agent in agents if agent in roots)
        return list(dict.fromkeys(paths))

    @staticmethod
    def _find_skill(skills: list[dict[str, object]], identifier: object) -> dict[str, object]:
        normalized = clean_text(identifier, 500)
        for skill in skills:
            if not isinstance(skill, dict):
                continue
            if skill.get("id") == normalized or skill.get("name") == normalized:
                return skill
        raise ValidationError("找不到指定的本地 Skill")

    def preview(self, action: object, payload: object, skills: list[dict[str, object]]) -> dict[str, object]:
        normalized_action = clean_text(action, 30)
        if normalized_action not in {"install", "update", "updateAll", "uninstall", "restore"}:
            raise ValidationError("不支持的操作")
        if not isinstance(payload, dict):
            raise ValidationError("操作参数格式无效")

        normalized_payload: dict[str, object]
        changes: list[dict[str, str]] = []
        targets: list[str] = []
        if normalized_action == "install":
            source_info = validate_public_source(payload.get("source"))
            skill_name = validate_skill_name(payload.get("skill"))
            agents = validate_agents(payload.get("agents"))
            try:
                parameters = inspect.signature(self.inspector).parameters.values()
                accepts_agents = any(
                    parameter.name == "agents" or parameter.kind == inspect.Parameter.VAR_KEYWORD
                    for parameter in parameters
                )
            except (TypeError, ValueError):
                accepts_agents = False
            audit = (
                self.inspector(source_info["url"], skill_name, agents=agents)
                if accepts_agents
                else self.inspector(source_info["url"], skill_name)
            )
            commit = clean_text(audit.get("commit"), 64)
            if not re.fullmatch(r"[0-9a-f]{40}", commit):
                raise LifecycleError("安装预览缺少可信的 Git commit")
            pinned_source = f"https://github.com/{source_info['source']}/tree/{commit}"
            normalized_payload = {
                "source": pinned_source,
                "originalSource": source_info["source"],
                "skill": skill_name,
                "agents": agents,
                "backupPaths": [str(path) for path in self._agent_paths(skill_name, agents)],
            }
            targets = agents
            changes = [{"kind": "install", "path": str(path)} for path in self._agent_paths(skill_name, agents)[:-1]]
        elif normalized_action in {"update", "uninstall"}:
            selected = self._find_skill(skills, payload.get("skillId") or payload.get("skill"))
            skill_name = validate_skill_name(selected.get("name"))
            requested_agents = payload.get("agents")
            if isinstance(requested_agents, list) and requested_agents:
                agents = validate_agents(requested_agents)
            else:
                management = selected.get("management") if isinstance(selected.get("management"), dict) else {}
                candidates = [item for item in management.get("agents", []) if item in ALLOWED_AGENTS]
                agents = candidates or ["codex"]
            audit = {"level": "low", "installAllowed": True, "requiresConfirmation": False, "findings": []}
            backup_paths = self._agent_paths(skill_name, agents)
            normalized_payload = {
                "skill": skill_name,
                "skills": [skill_name],
                "agents": agents,
                "backupPaths": [str(path) for path in backup_paths],
            }
            targets = agents
            kind = "update" if normalized_action == "update" else "remove"
            changes = [{"kind": kind, "path": str(path)} for path in backup_paths[:-1]]
        elif normalized_action == "updateAll":
            managed_names = []
            backup_paths: list[Path] = [self.lock_path]
            for skill in skills:
                management = skill.get("management") if isinstance(skill, dict) else None
                if not isinstance(management, dict) or not management.get("managed"):
                    continue
                try:
                    name = validate_skill_name(skill.get("name"))
                except ValidationError:
                    continue
                if name not in managed_names:
                    managed_names.append(name)
                    backup_paths.extend(self._agent_paths(name, ["codex"])[:-1])
            if not managed_names:
                raise ValidationError("没有可自动更新的 Skill")
            audit = {"level": "low", "installAllowed": True, "requiresConfirmation": False, "findings": []}
            normalized_payload = {
                "skills": managed_names,
                "backupPaths": [str(path) for path in dict.fromkeys(backup_paths)],
            }
            targets = ["codex"]
            changes = [{"kind": "update", "path": name} for name in managed_names]
        else:
            backup_id = clean_text(payload.get("backupId"), 120)
            _directory, manifest = self.backup_manager._load(backup_id)
            original_paths = [str(entry.get("original", "")) for entry in manifest["entries"] if isinstance(entry, dict)]
            audit = {"level": "low", "installAllowed": True, "requiresConfirmation": True, "findings": []}
            normalized_payload = {"backupId": backup_id, "backupPaths": original_paths}
            changes = [{"kind": "restore", "path": path} for path in original_paths]

        can_execute = audit.get("level") != "high"
        details = {
            "changes": changes,
            "targets": targets,
            "canExecute": can_execute,
            "summary": f"{normalized_action} 将影响 {len(changes)} 个位置",
        }
        return self.previews.create(normalized_action, normalized_payload, audit, details)

    def execute(self, preview_token: object, confirmed_risk: bool = False) -> dict[str, object]:
        preview = self.previews.get(preview_token)
        audit = preview.get("audit") if isinstance(preview.get("audit"), dict) else {}
        if audit.get("level") == "high" or not audit.get("installAllowed", True):
            raise SecurityError("高风险 Skill 不能通过页面执行")
        if audit.get("requiresConfirmation") and not confirmed_risk:
            raise ValidationError("请先确认风险提示")
        operation = self.operations.start(preview)
        self.previews.consume(preview_token)
        return operation

    def _execute_preview(
        self,
        preview: dict[str, object],
        progress: Callable[[str, int, str], None],
    ) -> dict[str, object]:
        payload = preview.get("payload") if isinstance(preview.get("payload"), dict) else {}
        raw_paths = payload.get("backupPaths") if isinstance(payload.get("backupPaths"), list) else []
        paths = [Path(item) for item in raw_paths if isinstance(item, str)]
        progress("backup", 20, "正在创建可恢复备份")
        backup = self.backup_manager.create(str(preview.get("action", "operation")), paths)
        if preview.get("action") == "restore":
            progress("restore", 65, "正在恢复 Skill 文件")
            restored = self.backup_manager.restore(payload.get("backupId"))
            return {**restored, "safetyBackupId": backup["id"], "backupId": backup["id"]}
        progress("execute", 55, "正在调用官方 skills CLI")
        command = build_cli_command(str(preview.get("action")), payload, npx=self.npx)
        cli_result = self.runner(command)
        progress("refresh", 90, "正在刷新本地能力列表")
        return {"backupId": backup["id"], "command": command[3], "cli": cli_result}

    def operation(self, operation_id: object) -> dict[str, object]:
        return self.operations.get(operation_id)

    def backups(self) -> list[dict[str, object]]:
        records: list[dict[str, object]] = []
        for backup in self.backup_manager.list():
            entries = backup.get("entries") if isinstance(backup.get("entries"), list) else []
            records.append(
                {
                    "id": backup.get("id", ""),
                    "action": backup.get("action", ""),
                    "createdAt": backup.get("createdAt", ""),
                    "sizeBytes": backup.get("sizeBytes", 0),
                    "entryCount": len(entries),
                }
            )
        return records
