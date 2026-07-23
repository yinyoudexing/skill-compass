#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
import mimetypes
import os
import secrets
import sys
import threading
import time
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse


def compatible_environment(preferred: str, legacy: str, default: str | None = None) -> str | None:
    return os.environ.get(preferred) or os.environ.get(legacy) or default


HOST = "127.0.0.1"
HOME = Path.home()
PORT = int(compatible_environment("SKILL_COMPASS_PORT", "SKILL_HELP_PORT", "48765"))
SCRIPT_DIR = Path(__file__).resolve().parent
SUMMARIES_PATH = SCRIPT_DIR / "summaries.zh.json"
LOCAL_SUMMARIES_PATH = Path(
    compatible_environment(
        "SKILL_COMPASS_METADATA_FILE",
        "SKILL_HELP_METADATA_FILE",
        str(HOME / ".config" / "skill-compass" / "summaries.local.zh.json"),
    )
)
STATIC_DIR = SCRIPT_DIR / "static"
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from lifecycle import (  # noqa: E402
    CLI_VERSION,
    ExpiredPreviewError,
    LifecycleCoordinator,
    LifecycleError,
    OperationBusyError,
    OperationNotFoundError,
    SecurityError,
    ValidationError,
    check_update_statuses,
    detect_agents,
    discover_skills,
    load_skill_lock,
    management_for_skill,
    skill_lock_path,
)
from store import (  # noqa: E402
    StoreCatalog,
    StoreUnavailable,
    StoreValidationError,
    normalize_store_skill,
)

def paths_from_environment(variable: str, defaults: list[Path]) -> list[Path]:
    value = os.environ.get(variable)
    if not value:
        return defaults
    return [Path(item) for item in value.split(":") if item]


def compatible_paths_from_environment(preferred: str, legacy: str, defaults: list[Path]) -> list[Path]:
    value = compatible_environment(preferred, legacy)
    if not value:
        return defaults
    return [Path(item) for item in value.split(":") if item]


BUILTIN_ROOTS = [HOME / ".agents" / "skills", HOME / ".codex" / "skills"]
ALL_EXTRA_ROOTS = [HOME / ".codex" / "superpowers" / "skills"]


def configured_skill_roots(include_all: bool = False) -> list[Path]:
    roots = compatible_paths_from_environment("SKILL_COMPASS_ROOTS", "SKILL_HELP_ROOTS", BUILTIN_ROOTS)
    configured = compatible_environment("SKILL_COMPASS_ROOTS", "SKILL_HELP_ROOTS")
    if include_all and not configured:
        return [*roots, *ALL_EXTRA_ROOTS]
    return roots


ROOTS_FROM_ENVIRONMENT = bool(compatible_environment("SKILL_COMPASS_ROOTS", "SKILL_HELP_ROOTS"))
DEFAULT_ROOTS = configured_skill_roots()
BIN_DIRS = compatible_paths_from_environment(
    "SKILL_COMPASS_BIN_DIRS",
    "SKILL_HELP_BIN_DIRS",
    [HOME / ".local" / "bin"],
)
LOCK_PATH = skill_lock_path()
BACKUP_DIR = HOME / ".local" / "share" / "skill-compass" / "backups"
STORE_CACHE_PATH = HOME / ".cache" / "skill-compass" / "store-v1.json"
CSRF_TOKEN = secrets.token_urlsafe(32)
COORDINATOR = LifecycleCoordinator(home=HOME, skill_roots=DEFAULT_ROOTS, backup_dir=BACKUP_DIR)
STORE_CATALOG = StoreCatalog(cache_path=STORE_CACHE_PATH, searcher=discover_skills)
FIXED_CATEGORIES = (
    "开发与代码",
    "架构与运维",
    "数据与 AI",
    "飞书办公",
    "内容与设计",
    "工作流与系统",
)
STRUCTURED_FIELDS = ("aliases", "useCases", "notFor", "examples", "related", "tags")
_FILE_CACHE_LOCK = threading.RLock()
_FILE_CACHE: dict[str, tuple[tuple[int, int, int], "CachedFile"]] = {}
FILE_READ_RETRIES = 3


@dataclass(frozen=True)
class Skill:
    name: str
    description: str
    summary_zh: str
    root_label: str
    path: Path
    commands: tuple[str, ...]
    trigger: str
    updated_at: float
    skill_id: str
    category: str
    aliases: tuple[str, ...]
    use_cases: tuple[str, ...]
    not_for: tuple[str, ...]
    examples: tuple[str, ...]
    related: tuple[str, ...]
    tags: tuple[str, ...]
    metadata_status: str


@dataclass(frozen=True)
class WrapperCommand:
    name: str
    target: str
    text: str


@dataclass(frozen=True)
class CachedFile:
    content: bytes
    digest: str


def cached_file(path: Path) -> tuple[os.stat_result, CachedFile]:
    """Return immutable file content keyed by the filesystem identity used by polling."""
    with _FILE_CACHE_LOCK:
        for _ in range(FILE_READ_RETRIES):
            before = path.stat()
            path_key = str(path)
            fingerprint = (before.st_ino, before.st_mtime_ns, before.st_size)
            cached_entry = _FILE_CACHE.get(path_key)
            if cached_entry is not None and cached_entry[0] == fingerprint:
                cached = cached_entry[1]
                return before, cached
            content = path.read_bytes()
            after = path.stat()
            after_fingerprint = (after.st_ino, after.st_mtime_ns, after.st_size)
            if fingerprint != after_fingerprint:
                continue
            cached = CachedFile(content=content, digest=hashlib.sha256(content).hexdigest())
            _FILE_CACHE[path_key] = (fingerprint, cached)
            return after, cached
    raise OSError(f"file changed while reading: {path.name}")


def short_path(path: Path) -> str:
    text = str(path)
    home = str(HOME)
    if text == home:
        return "~"
    if text.startswith(home + "/"):
        return "~/" + text[len(home) + 1 :]
    return text


def read_frontmatter(path: Path) -> dict[str, str]:
    try:
        content = cached_file(path)[1].content
        lines = content.decode("utf-8").splitlines()
    except UnicodeDecodeError:
        lines = content.decode(errors="replace").splitlines()
    except OSError:
        return {}
    if not lines or lines[0].strip() != "---":
        return {}
    try:
        closing_index = next(index for index, line in enumerate(lines[1:], 1) if line.strip() == "---")
    except StopIteration:
        return {}

    values: dict[str, str] = {}
    current_key: str | None = None
    current_value: list[str] = []
    block_style: str | None = None

    def save_current() -> None:
        if not current_key:
            return
        if block_style == "|":
            values[current_key] = "\n".join(current_value).strip()
        else:
            values[current_key] = " ".join(current_value).strip()

    for line in lines[1:closing_index]:
        if line.startswith((" ", "\t")) and current_key:
            current_value.append(line.strip())
            continue
        if ":" not in line:
            continue
        save_current()
        key, value = line.split(":", 1)
        current_key = key.strip()
        raw_value = value.strip()
        block_style = raw_value[0] if raw_value in {">", "|", ">-", ">+", "|-", "|+"} else None
        if block_style:
            current_value = []
        else:
            if len(raw_value) >= 2 and raw_value[0] == raw_value[-1] and raw_value[0] in {"'", '\"'}:
                raw_value = raw_value[1:-1]
            current_value = [raw_value]
    save_current()
    return values


def load_metadata_file(path: Path) -> dict[str, object]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(cached_file(path)[1].content.decode("utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def merge_metadata_record(base: object, override: object) -> object:
    if not isinstance(base, (str, dict)):
        return override
    if not isinstance(override, (str, dict)):
        return base
    merged = {"summaryZh": base} if isinstance(base, str) else dict(base)
    if isinstance(override, str):
        merged["summaryZh"] = override
    else:
        merged.update(override)
    return merged


def load_summaries() -> dict[str, object]:
    summaries = load_metadata_file(SUMMARIES_PATH)
    for name, record in load_metadata_file(LOCAL_SUMMARIES_PATH).items():
        summaries[name] = merge_metadata_record(summaries.get(name), record)
    return summaries


def fallback_summary(name: str, description: str) -> str:
    text = description.strip()
    if text.lower().startswith("use when "):
        text = text[9:].strip()
    if not text or text == "无说明":
        return f"用于和 {name} 相关的专项工作。"
    return f"用于处理这些场景：{text}"


def root_label(root: Path) -> str:
    text = short_path(root)
    if text == "~/.agents/skills":
        return "个人"
    if text == "~/.codex/skills":
        return "Codex"
    if text == "~/.codex/superpowers/skills":
        return "Superpowers"
    return text


def as_text_list(value: object) -> tuple[str, ...]:
    if not isinstance(value, list):
        return ()
    return tuple(item for item in value if isinstance(item, str))


def derive_category(name: str, description: str) -> str:
    text = f"{name} {description}".lower()
    rules = (
        ("飞书办公", ("lark", "feishu", "飞书", "日历", "审批", "会议", "文档", "通讯录")),
        ("工作流与系统", ("workflow", "automation", "skill", "prompt", "agent", "mcp", "系统")),
        ("数据与 AI", ("data", "database", "sql", "pandas", "spark", "ml", "ai", "rag", "llm", "model", "数据")),
        ("内容与设计", ("design", "content", "document", "pdf", "slides", "image", "写作", "设计", "内容")),
        ("架构与运维", ("architect", "devops", "cloud", "kubernetes", "terraform", "security", "monitor", "sre", "ops", "运维", "架构")),
    )
    for category, keywords in rules:
        if any(keyword in text for keyword in keywords):
            return category
    return "开发与代码"


def derive_metadata(name: str, description: str) -> dict[str, object]:
    summary = fallback_summary(name, description)
    return {
        "summaryZh": summary,
        "category": derive_category(name, description),
        "aliases": (),
        "useCases": (summary,),
        "notFor": (),
        "examples": (f"请用 {name} 帮助我处理相关工作",),
        "related": (),
        "tags": (),
        "metadataStatus": "derived",
    }


def metadata_for_skill(name: str, directory: str, description: str, summaries: dict[str, object]) -> dict[str, object]:
    raw = summaries.get(name, summaries.get(directory))
    derived = derive_metadata(name, description)
    if not isinstance(raw, dict):
        if isinstance(raw, str) and raw.strip():
            derived["summaryZh"] = raw
            derived["useCases"] = (raw,)
        return derived

    metadata = dict(derived)
    has_valid_override = False
    summary = raw.get("summaryZh", raw.get("summary"))
    if isinstance(summary, str) and summary.strip():
        metadata["summaryZh"] = summary
        has_valid_override = True
    category = raw.get("category")
    if category in FIXED_CATEGORIES:
        metadata["category"] = category
        has_valid_override = True
    for field in STRUCTURED_FIELDS:
        value = raw.get(field)
        if isinstance(value, list) and all(isinstance(item, str) for item in value):
            metadata[field] = tuple(value)
            has_valid_override = True
    if has_valid_override:
        metadata["metadataStatus"] = "provided"
    return metadata


def executable_files(path: Path) -> list[Path]:
    if not path.is_dir():
        return []
    files: list[Path] = []
    for child in path.iterdir():
        try:
            if child.is_file() and os.access(child, os.X_OK):
                files.append(child)
        except OSError:
            continue
    return sorted(files, key=lambda child: child.name)


def build_wrapper_index() -> list[WrapperCommand]:
    wrappers: list[WrapperCommand] = []
    for bin_dir in sorted(BIN_DIRS, key=str):
        for binary in executable_files(bin_dir):
            target = binary
            try:
                if binary.is_symlink():
                    target = Path(os.readlink(binary))
                    if not target.is_absolute():
                        target = (binary.parent / target).resolve()
            except OSError:
                target = binary
            try:
                size = binary.stat().st_size
                text = cached_file(binary)[1].content.decode("utf-8", errors="ignore") if size <= 131_072 else ""
            except OSError:
                text = ""
            wrappers.append(WrapperCommand(binary.name, str(target), text))
    return sorted(wrappers, key=lambda wrapper: (wrapper.name, wrapper.target))


def commands_for_skill(skill_dir: Path, wrappers: list[WrapperCommand]) -> tuple[str, ...]:
    base = skill_dir.name
    path_text = str(skill_dir)
    command_names = [
        wrapper.name
        for wrapper in wrappers
        if wrapper.target.startswith(path_text)
        or path_text in wrapper.text
        or f".agents/skills/{base}" in wrapper.text
        or f".codex/skills/{base}" in wrapper.text
    ]
    command_names.extend(short_path(path) for path in executable_files(skill_dir / "scripts"))
    return tuple(dict.fromkeys(command_names))


def skill_updated_at(skill_dir: Path) -> float:
    latest = 0.0
    paths = [skill_dir / "SKILL.md"]
    scripts_dir = skill_dir / "scripts"
    if scripts_dir.is_dir():
        paths.extend(sorted(scripts_dir.glob("*"), key=lambda path: path.name))
    for path in paths:
        try:
            latest = max(latest, path.stat().st_mtime)
        except OSError:
            continue
    return latest


def scan_skills(include_all: bool = False) -> list[Skill]:
    roots = [*DEFAULT_ROOTS, *(ALL_EXTRA_ROOTS if include_all and not ROOTS_FROM_ENVIRONMENT else [])]
    wrappers = build_wrapper_index()
    summaries = load_summaries()
    skills: list[Skill] = []
    for root in sorted(roots, key=str):
        if not root.is_dir():
            continue
        records: list[tuple[Path, dict[str, str], str, str]] = []
        for skill_file in sorted(root.glob("*/SKILL.md"), key=lambda path: path.parent.relative_to(root).as_posix()):
            directory = skill_file.parent
            frontmatter = read_frontmatter(skill_file)
            name = frontmatter.get("name") or directory.name
            description = frontmatter.get("description") or "无说明"
            records.append((directory, frontmatter, name, description))
        duplicate_names = {name for _, _, name, _ in records if sum(other_name == name for _, _, other_name, _ in records) > 1}
        for directory, _, name, description in records:
            metadata = metadata_for_skill(name, directory.name, description, summaries)
            label = root_label(root)
            suffix = f":{directory.relative_to(root).as_posix()}" if name in duplicate_names else ""
            skills.append(
                Skill(
                    name=name,
                    description=description,
                    summary_zh=str(metadata["summaryZh"]),
                    root_label=label,
                    path=directory,
                    commands=commands_for_skill(directory, wrappers),
                    trigger=f"请用 {name} ...",
                    updated_at=skill_updated_at(directory),
                    skill_id=f"{label}:{name}{suffix}",
                    category=str(metadata["category"]),
                    aliases=tuple(metadata["aliases"]),
                    use_cases=tuple(metadata["useCases"]),
                    not_for=tuple(metadata["notFor"]),
                    examples=tuple(metadata["examples"]),
                    related=tuple(metadata["related"]),
                    tags=tuple(metadata["tags"]),
                    metadata_status=str(metadata["metadataStatus"]),
                )
            )
    return sorted(skills, key=lambda item: (item.root_label, item.name.lower()))


def skill_to_dict(
    skill: Skill,
    lock: dict[str, object] | None = None,
    update_statuses: dict[str, str] | None = None,
) -> dict[str, object]:
    current_lock = load_skill_lock(LOCK_PATH) if lock is None else lock
    return {
        "id": skill.skill_id,
        "name": skill.name,
        "description": skill.description,
        "summaryZh": skill.summary_zh,
        "root": skill.root_label,
        "path": short_path(skill.path),
        "commands": list(skill.commands),
        "trigger": skill.trigger,
        "updatedAt": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(skill.updated_at)) if skill.updated_at else "未知",
        "category": skill.category,
        "aliases": list(skill.aliases),
        "useCases": list(skill.use_cases),
        "notFor": list(skill.not_for),
        "examples": list(skill.examples),
        "related": list(skill.related),
        "tags": list(skill.tags),
        "metadataStatus": skill.metadata_status,
        "management": management_for_skill(skill.name, skill.root_label, current_lock, update_statuses),
    }


def installed_remote_index(include_all: bool = False) -> dict[tuple[str, str], str]:
    lock = load_skill_lock(LOCK_PATH)
    installed: dict[tuple[str, str], str] = {}
    for skill in scan_skills(include_all):
        management = management_for_skill(skill.name, skill.root_label, lock)
        source = management.get("source") if isinstance(management, dict) else ""
        if management.get("managed") is True and isinstance(source, str) and source:
            installed[(source.casefold(), skill.name.casefold())] = skill.skill_id
    return installed


def decorate_store_skills(
    raw_skills: object,
    installed: dict[tuple[str, str], str] | None = None,
) -> list[dict[str, object]]:
    installed_index = installed if installed is not None else installed_remote_index()
    normalized_index = {(source.casefold(), name.casefold()): skill_id for (source, name), skill_id in installed_index.items()}
    results: list[dict[str, object]] = []
    if not isinstance(raw_skills, list):
        return results
    for raw in raw_skills:
        item = normalize_store_skill(raw)
        if item is None:
            continue
        key = (str(item["source"]).casefold(), str(item["skillId"]).casefold())
        installed_id = normalized_index.get(key, "")
        item["installed"] = bool(installed_id)
        item["installedId"] = installed_id
        results.append(item)
    return results


def decorate_store_home(payload: object, installed: dict[tuple[str, str], str]) -> dict[str, object]:
    if not isinstance(payload, dict):
        return {"views": {"popular": [], "trending": [], "hot": []}, "categories": [], "cache": {"status": "unavailable"}}
    raw_views = payload.get("views")
    views = {
        view: decorate_store_skills(raw_views.get(view), installed) if isinstance(raw_views, dict) else []
        for view in ("popular", "trending", "hot")
    }
    return {**payload, "views": views}


def file_fingerprint(path: Path) -> dict[str, object]:
    try:
        stat, cached = cached_file(path)
    except OSError:
        return {"path": str(path), "missing": True}
    return {
        "path": str(path),
        "mtimeNs": stat.st_mtime_ns,
        "size": stat.st_size,
        "content": cached.digest,
    }


def static_fingerprints() -> list[dict[str, object]]:
    if not STATIC_DIR.is_dir():
        return []
    files: list[dict[str, object]] = []
    for path in STATIC_DIR.rglob("*"):
        try:
            if path.is_symlink() or not path.is_file():
                continue
        except OSError:
            continue
        files.append(file_fingerprint(path))
    return sorted(files, key=lambda value: str(value["path"]))


def signature(include_all: bool = False) -> str:
    lock = load_skill_lock(LOCK_PATH)
    payload = {
        "skills": [skill_to_dict(skill, lock) for skill in scan_skills(include_all)],
        "metadata": [
            file_fingerprint(SUMMARIES_PATH),
            file_fingerprint(LOCAL_SUMMARIES_PATH),
        ],
        "static": static_fingerprints(),
        "management": file_fingerprint(LOCK_PATH),
    }
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def resolve_static_asset(request_path: str) -> tuple[Path, str] | None:
    decoded = unquote(request_path)
    if not decoded.startswith("/static/"):
        return None
    relative = decoded[len("/static/") :]
    if not relative or relative.startswith("/") or "//" in decoded or "\\" in relative:
        return None
    relative_path = Path(relative)
    if relative_path.is_absolute() or ".." in relative_path.parts:
        return None
    try:
        static_root = STATIC_DIR.resolve()
        candidate = STATIC_DIR / relative_path
        current = STATIC_DIR
        for part in relative_path.parts:
            current = current / part
            if current.is_symlink():
                return None
        resolved = candidate.resolve()
        resolved.relative_to(static_root)
        if not candidate.is_file() or resolved.is_dir():
            return None
    except (OSError, ValueError):
        return None
    if resolved.suffix.lower() in {".mjs", ".js"}:
        mime_type = "application/javascript; charset=utf-8"
    else:
        mime_type = mimetypes.guess_type(resolved.name)[0] or "application/octet-stream"
        if mime_type.startswith("text/") or mime_type in {"application/json", "image/svg+xml"}:
            mime_type += "; charset=utf-8"
    return resolved, mime_type


def html_page(include_all: bool = False) -> str:
    index = STATIC_DIR / "index.html"
    try:
        return cached_file(index)[1].content.decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return "<!doctype html><html lang=\"zh-CN\"><meta charset=\"utf-8\"><title>个人 Skill 帮助</title><body><main id=\"app\"></main></body></html>"


class Handler(BaseHTTPRequestHandler):
    server_version = "SkillHelp/3.0"

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        params = parse_qs(parsed.query)
        include_all = params.get("all", ["0"])[0] == "1"

        if parsed.path.startswith("/static/"):
            asset = resolve_static_asset(parsed.path)
            if asset is None:
                self.send_error_response(404)
                return
            path, mime_type = asset
            try:
                self.send_bytes(200, path.read_bytes(), mime_type)
            except OSError:
                self.send_error_response(404)
            return
        if parsed.path == "/api/signature":
            self.send_json({"signature": signature(include_all)})
            return
        if parsed.path == "/api/skills":
            lock = load_skill_lock(LOCK_PATH)
            update_statuses = check_update_statuses(lock) if params.get("updates", ["0"])[0] == "1" else None
            self.send_json({"skills": [skill_to_dict(skill, lock, update_statuses) for skill in scan_skills(include_all)]})
            return
        if parsed.path == "/api/session":
            agents = detect_agents()
            self.send_json(
                {
                    "csrfToken": CSRF_TOKEN,
                    "capabilities": {
                        "cliVersion": CLI_VERSION,
                        "install": any(bool(agent.get("available")) for agent in agents),
                        "publicSourcesOnly": True,
                    },
                }
            )
            return
        if parsed.path == "/api/agents":
            self.send_json({"agents": detect_agents()})
            return
        if parsed.path == "/api/discover":
            try:
                results = discover_skills(params.get("q", [""])[0], params.get("limit", ["10"])[0])
            except ValidationError as error:
                self.send_api_error(422, error.code, str(error))
            except LifecycleError as error:
                self.send_api_error(502, error.code, str(error))
            else:
                self.send_json({"skills": decorate_store_skills(results)})
            return
        if parsed.path == "/api/store/home":
            try:
                payload = STORE_CATALOG.home()
            except StoreUnavailable as error:
                self.send_api_error(502, error.code, str(error))
            else:
                installed = installed_remote_index(include_all)
                self.send_json(decorate_store_home(payload, installed))
            return
        if parsed.path == "/api/store/list":
            try:
                payload = STORE_CATALOG.list(
                    view=params.get("view", [""])[0],
                    category=params.get("category", [""])[0],
                    limit=params.get("limit", ["20"])[0],
                )
            except StoreValidationError as error:
                self.send_api_error(422, error.code, str(error))
            except StoreUnavailable as error:
                self.send_api_error(502, error.code, str(error))
            else:
                installed = installed_remote_index(include_all)
                self.send_json({**payload, "skills": decorate_store_skills(payload.get("skills"), installed)})
            return
        if parsed.path == "/api/store/detail":
            try:
                payload = STORE_CATALOG.detail(params.get("id", [""])[0])
            except StoreValidationError as error:
                self.send_api_error(422, error.code, str(error))
            except StoreUnavailable as error:
                self.send_api_error(502, error.code, str(error))
            else:
                self.send_json(payload)
            return
        if parsed.path == "/api/backups":
            self.send_json({"backups": COORDINATOR.backups()})
            return
        if parsed.path.startswith("/api/operations/"):
            operation_id = unquote(parsed.path[len("/api/operations/") :])
            if not operation_id or "/" in operation_id:
                self.send_error_response(404)
                return
            try:
                operation = COORDINATOR.operation(operation_id)
            except OperationNotFoundError as error:
                self.send_api_error(404, error.code, str(error))
            else:
                self.send_json(operation)
            return
        if parsed.path == "/health":
            self.send_json({"ok": True, "url": f"http://{HOST}:{PORT}"})
            return
        if parsed.path in {"/", "/index.html"}:
            self.send_bytes(200, html_page(include_all).encode("utf-8"), "text/html; charset=utf-8")
            return
        self.send_error_response(404)

    def do_HEAD(self) -> None:
        self._head_only = True
        try:
            self.do_GET()
        finally:
            del self._head_only

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path not in {"/api/operations/preview", "/api/operations/execute"}:
            self.send_error_response(405)
            return
        if not self.validate_mutating_request():
            return
        try:
            body = self.read_json_body()
            if parsed.path == "/api/operations/preview":
                action = body.pop("action", None)
                lock = load_skill_lock(LOCK_PATH)
                skills = [skill_to_dict(skill, lock) for skill in scan_skills(False)]
                response = COORDINATOR.preview(action, body, skills)
                self.send_json(response)
                return
            response = COORDINATOR.execute(body.get("previewToken"), bool(body.get("confirmedRisk", False)))
            self.send_json(response, 202)
        except ValidationError as error:
            self.send_api_error(422, error.code, str(error), getattr(error, "details", None))
        except SecurityError as error:
            self.send_api_error(403, error.code, str(error))
        except ExpiredPreviewError as error:
            self.send_api_error(410, error.code, str(error))
        except OperationBusyError as error:
            self.send_api_error(409, error.code, str(error))
        except LifecycleError as error:
            self.send_api_error(502, error.code, str(error))

    def do_unsupported(self) -> None:
        self.send_error_response(405)

    do_PUT = do_unsupported
    do_DELETE = do_unsupported
    do_PATCH = do_unsupported
    do_OPTIONS = do_unsupported

    def validate_mutating_request(self) -> bool:
        headers = self.headers
        host = headers.get("Host", "")
        allowed_hosts = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}
        if host not in allowed_hosts or headers.get("Origin", "") != f"http://{host}":
            self.send_api_error(403, "forbidden_origin", "仅允许本地同源页面执行写操作")
            return False
        if not headers.get("Content-Type", "").lower().startswith("application/json"):
            self.send_api_error(415, "unsupported_media_type", "请求必须使用 application/json")
            return False
        if not secrets.compare_digest(headers.get("X-Skill-Help-CSRF", ""), CSRF_TOKEN):
            self.send_api_error(403, "csrf_failed", "会话令牌无效，请刷新页面")
            return False
        return True

    def read_json_body(self) -> dict[str, object]:
        try:
            length = int(self.headers.get("Content-Length", "0") or "0")
        except ValueError as error:
            raise ValidationError("Content-Length 无效") from error
        if length < 0 or length > 65_536:
            raise ValidationError("请求体超过大小限制")
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ValidationError("请求 JSON 格式无效") from error
        if not isinstance(payload, dict):
            raise ValidationError("请求 JSON 必须是对象")
        return payload

    def send_safe_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        self.send_header("Cache-Control", "no-store")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; base-uri 'none'; object-src 'none'; frame-ancestors 'none'",
        )

    def send_bytes(self, status: int, body: bytes, content_type: str, extra_headers: dict[str, str] | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        for name, value in (extra_headers or {}).items():
            self.send_header(name, value)
        self.send_safe_headers()
        self.end_headers()
        if not getattr(self, "_head_only", False):
            self.wfile.write(body)

    def send_json(self, value: object, status: int = 200, extra_headers: dict[str, str] | None = None) -> None:
        self.send_bytes(status, json.dumps(value, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8", extra_headers)

    def send_error_response(self, status: int) -> None:
        error = "method_not_allowed" if status == 405 else "not_found"
        headers = {"Allow": "GET, HEAD"} if status == 405 else None
        self.send_json({"error": error}, status, headers)

    def send_api_error(self, status: int, code: str, message: str, details: object = None) -> None:
        payload: dict[str, object] = {"error": code, "message": message}
        if isinstance(details, dict):
            payload["details"] = details
        self.send_json(payload, status)

    def log_message(self, fmt: str, *args: object) -> None:
        return


def main() -> None:
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"Skill Compass server: http://{HOST}:{PORT}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
