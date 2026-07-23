from __future__ import annotations

import json
import math
import os
import re
import tempfile
import threading
import time
from datetime import datetime, timezone
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from typing import Callable
from urllib.parse import quote
from urllib.request import Request, urlopen


STORE_BASE = "https://www.skills.sh"
STORE_VIEW_PATHS = {"popular": "/", "trending": "/trending", "hot": "/hot"}
STORE_CATEGORIES = (
    {"id": "frontend", "label": "前端开发", "query": "react nextjs typescript frontend", "glyph": "<>"},
    {"id": "design", "label": "设计与体验", "query": "ui ux design accessibility", "glyph": "◇"},
    {"id": "mobile", "label": "移动端", "query": "react native expo flutter mobile", "glyph": "▣"},
    {"id": "testing", "label": "测试与质量", "query": "testing playwright e2e test", "glyph": "✓"},
    {"id": "database", "label": "数据库与数据", "query": "database sql postgres data", "glyph": "▦"},
    {"id": "devops", "label": "DevOps 与云", "query": "deploy docker kubernetes ci-cd", "glyph": "☁"},
    {"id": "ai-workflows", "label": "AI 与 Agent 工作流", "query": "agent workflow prompt rag mcp", "glyph": "✦"},
    {"id": "marketing", "label": "内容与营销", "query": "content marketing seo copywriting", "glyph": "↗"},
)
STORE_CATEGORY_MAP = {item["id"]: item for item in STORE_CATEGORIES}
OWNER_REPO_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$")
DISPLAY_SOURCE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}(?:/[A-Za-z0-9][A-Za-z0-9_.-]{0,99})?$")
DISPLAY_SKILL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:+-]{0,119}$")
INSTALL_SKILL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$")
CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
MAX_STORE_BYTES = 1_000_000
MAX_CACHE_BYTES = 2_000_000
FRESH_SECONDS = 30 * 60
HISTORICAL_SECONDS = 7 * 24 * 60 * 60


class StoreError(Exception):
    code = "store_error"


class StoreValidationError(StoreError):
    code = "store_validation_error"


class StoreUnavailable(StoreError):
    code = "store_unavailable"


def clean_text(value: object, max_length: int = 500) -> str:
    if not isinstance(value, str):
        return ""
    return CONTROL_RE.sub("", unescape(value)).strip()[:max_length]


def _public_url(source: str, skill_id: str) -> str:
    parts = [*source.split("/"), skill_id]
    return f"{STORE_BASE}/" + "/".join(quote(part, safe="-._~:") for part in parts)


def trust_metadata(is_official: object, installs: object, source: object, skill_id: object) -> dict[str, str]:
    official = is_official is True
    count = installs if isinstance(installs, int) and not isinstance(installs, bool) and installs >= 0 else 0
    normalized_source = clean_text(source, 200)
    normalized_skill = clean_text(skill_id, 120)
    complete = bool(OWNER_REPO_RE.fullmatch(normalized_source) and DISPLAY_SKILL_RE.fullmatch(normalized_skill))
    if official:
        return {"trustLabel": "官方", "trustReason": "skills.sh 明确标记为官方来源"}
    if not complete:
        return {"trustLabel": "需审查", "trustReason": "来源或元数据不完整，安装前需要重点核对"}
    if count >= 10_000:
        return {"trustLabel": "热门社区", "trustReason": "社区安装量较高，但不代表官方背书"}
    if count >= 100:
        return {"trustLabel": "社区来源", "trustReason": "公开社区来源，仍需查看安全审计"}
    return {"trustLabel": "需审查", "trustReason": "安装量较少，安装前需要重点核对"}


def normalize_store_skill(raw: object) -> dict[str, object] | None:
    if not isinstance(raw, dict):
        return None
    source = clean_text(raw.get("source"), 200)
    name = clean_text(raw.get("name"), 120)
    skill_id = clean_text(raw.get("skillId"), 120) or name
    if not DISPLAY_SOURCE_RE.fullmatch(source) or not DISPLAY_SKILL_RE.fullmatch(skill_id) or not name:
        return None
    installs = raw.get("installs")
    if not isinstance(installs, int) or isinstance(installs, bool) or installs < 0:
        installs = 0
    weekly = raw.get("weeklyInstalls")
    weekly_installs = [item for item in weekly[:8] if isinstance(item, int) and not isinstance(item, bool) and item >= 0] if isinstance(weekly, list) else []
    is_official = raw.get("isOfficial") is True
    trust = trust_metadata(is_official, installs, source, skill_id)
    installable = bool(OWNER_REPO_RE.fullmatch(source) and INSTALL_SKILL_RE.fullmatch(skill_id))
    return {
        "id": f"{source}/{skill_id}",
        "skillId": skill_id,
        "name": name,
        "source": source,
        "installs": installs,
        "weeklyInstalls": weekly_installs,
        "isOfficial": is_official,
        **trust,
        "installable": installable,
        "installReason": "" if installable else "当前来源不能通过公开 GitHub 安全安装",
        "installed": bool(raw.get("installed") is True),
        "installedId": clean_text(raw.get("installedId"), 300),
        "description": clean_text(raw.get("description"), 800),
        "url": _public_url(source, skill_id),
    }


class _ScriptCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.in_script = False
        self.current: list[str] = []
        self.scripts: list[str] = []

    def handle_starttag(self, tag: str, _attrs) -> None:
        if tag.lower() == "script":
            self.in_script = True
            self.current = []

    def handle_data(self, data: str) -> None:
        if self.in_script:
            self.current.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "script" and self.in_script:
            self.scripts.append("".join(self.current))
            self.current = []
            self.in_script = False


def _flight_strings(page: str) -> list[str]:
    parser = _ScriptCollector()
    parser.feed(page)
    prefix = "self.__next_f.push("
    values: list[str] = []
    for script in parser.scripts:
        stripped = script.strip()
        if not stripped.startswith(prefix) or not stripped.endswith(")"):
            continue
        try:
            payload = json.loads(stripped[len(prefix) : -1])
        except (json.JSONDecodeError, TypeError):
            continue
        if isinstance(payload, list):
            values.extend(item for item in payload if isinstance(item, str))
    return values


def _skill_arrays(page: str) -> list[list[object]]:
    arrays: list[list[object]] = []
    decoder = json.JSONDecoder()
    markers = ('"initialSkills":', '"skills":')
    for flight in _flight_strings(page):
        for marker in markers:
            offset = 0
            while True:
                found = flight.find(marker, offset)
                if found < 0:
                    break
                start = found + len(marker)
                try:
                    value, consumed = decoder.raw_decode(flight[start:])
                except json.JSONDecodeError:
                    offset = start
                    continue
                if isinstance(value, list):
                    arrays.append(value)
                offset = start + consumed
    return arrays


def parse_ranked_page(page: object, limit: object = 20) -> list[dict[str, object]]:
    if isinstance(page, bytes):
        try:
            page = page.decode("utf-8")
        except UnicodeDecodeError:
            return []
    if not isinstance(page, str):
        return []
    try:
        normalized_limit = max(1, min(int(limit), 50))
    except (TypeError, ValueError):
        normalized_limit = 20
    results: list[dict[str, object]] = []
    seen: set[str] = set()
    for array in _skill_arrays(page):
        for raw in array:
            item = normalize_store_skill(raw)
            if item is None or str(item["id"]) in seen:
                continue
            seen.add(str(item["id"]))
            results.append(item)
            if len(results) >= normalized_limit:
                return results
    return results


class _DetailParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.meta = ""
        self.heading_tag = ""
        self.heading_text: list[str] = []
        self.after_summary = False
        self.capture_tag = ""
        self.capture_text: list[str] = []
        self.summary: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        normalized = tag.lower()
        values = {str(key).lower(): value for key, value in attrs}
        if normalized == "meta" and str(values.get("name", "")).lower() == "description":
            self.meta = clean_text(values.get("content"), 800)
        if normalized in {"h1", "h2", "h3", "h4"}:
            self.heading_tag = normalized
            self.heading_text = []
        elif self.after_summary and normalized in {"p", "li"} and len(self.summary) < 4:
            self.capture_tag = normalized
            self.capture_text = []

    def handle_data(self, data: str) -> None:
        if self.heading_tag:
            self.heading_text.append(data)
        if self.capture_tag:
            self.capture_text.append(data)

    def handle_endtag(self, tag: str) -> None:
        normalized = tag.lower()
        if self.heading_tag == normalized:
            heading = clean_text(" ".join(self.heading_text), 100).casefold()
            self.after_summary = heading == "summary"
            self.heading_tag = ""
            self.heading_text = []
        if self.capture_tag == normalized:
            value = clean_text(" ".join(self.capture_text), 400)
            if value:
                self.summary.append(value)
            self.capture_tag = ""
            self.capture_text = []


def parse_skill_detail_page(page: object) -> dict[str, str]:
    if isinstance(page, bytes):
        try:
            page = page.decode("utf-8")
        except UnicodeDecodeError:
            return {"description": ""}
    if not isinstance(page, str):
        return {"description": ""}
    parser = _DetailParser()
    parser.feed(page)
    visible = clean_text(" ".join(parser.summary), 800)
    return {"description": visible or parser.meta}


def _read_response(response: object) -> bytes:
    content = response.read(MAX_STORE_BYTES + 1)
    if len(content) > MAX_STORE_BYTES:
        raise StoreUnavailable("商店上游响应超过大小限制")
    return content


def _iso_time(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp, timezone.utc).isoformat().replace("+00:00", "Z")


def _cache_status(age: float) -> str:
    if age <= FRESH_SECONDS:
        return "fresh"
    if age > HISTORICAL_SECONDS:
        return "historical"
    return "stale"


def _default_background_runner(callback: Callable[[], None]) -> None:
    threading.Thread(target=callback, name="skill-store-refresh", daemon=True).start()


class StoreCatalog:
    def __init__(
        self,
        *,
        cache_path: Path,
        opener: Callable = urlopen,
        searcher: Callable | None = None,
        now: Callable[[], float] = time.time,
        background_runner: Callable[[Callable[[], None]], object] = _default_background_runner,
    ) -> None:
        self.cache_path = Path(cache_path)
        self.opener = opener
        self.searcher = searcher
        self.now = now
        self.background_runner = background_runner
        self._memory: dict[str, object] | None = None
        self._lock = threading.RLock()
        self._refreshing: set[str] = set()

    def _empty_cache(self) -> dict[str, object]:
        return {"version": 1, "fetchedAt": 0.0, "views": {"popular": [], "trending": [], "hot": []}, "categories": {}, "details": {}}

    def _normalize_cache(self, raw: object) -> dict[str, object] | None:
        if not isinstance(raw, dict) or raw.get("version") != 1:
            return None
        fetched_at = raw.get("fetchedAt")
        if not isinstance(fetched_at, (int, float)) or isinstance(fetched_at, bool) or not math.isfinite(fetched_at) or fetched_at < 0:
            return None
        cache = self._empty_cache()
        cache["fetchedAt"] = float(fetched_at)
        raw_views = raw.get("views")
        if isinstance(raw_views, dict):
            for view in STORE_VIEW_PATHS:
                values = raw_views.get(view)
                if isinstance(values, list):
                    cache["views"][view] = [item for raw_item in values[:50] if (item := normalize_store_skill(raw_item)) is not None]
        raw_categories = raw.get("categories")
        if isinstance(raw_categories, dict):
            categories: dict[str, object] = {}
            for category_id, entry in raw_categories.items():
                if category_id not in STORE_CATEGORY_MAP or not isinstance(entry, dict):
                    continue
                entry_time = entry.get("fetchedAt")
                skills = entry.get("skills")
                if not isinstance(entry_time, (int, float)) or not math.isfinite(entry_time) or not isinstance(skills, list):
                    continue
                categories[category_id] = {"fetchedAt": float(entry_time), "skills": [item for raw_item in skills[:50] if (item := normalize_store_skill(raw_item)) is not None]}
            cache["categories"] = categories
        raw_details = raw.get("details")
        if isinstance(raw_details, dict):
            details: dict[str, object] = {}
            for item_id, entry in raw_details.items():
                if not isinstance(item_id, str) or not isinstance(entry, dict):
                    continue
                entry_time = entry.get("fetchedAt")
                if isinstance(entry_time, (int, float)) and math.isfinite(entry_time):
                    details[item_id] = {"fetchedAt": float(entry_time), "description": clean_text(entry.get("description"), 800)}
            cache["details"] = details
        return cache

    def _load_cache(self) -> dict[str, object] | None:
        with self._lock:
            if self._memory is not None:
                return self._memory
            try:
                if self.cache_path.stat().st_size > MAX_CACHE_BYTES:
                    return None
                raw = json.loads(self.cache_path.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError):
                return None
            self._memory = self._normalize_cache(raw)
            return self._memory

    def _write_cache(self, cache: dict[str, object]) -> None:
        normalized = self._normalize_cache(cache)
        if normalized is None:
            raise StoreUnavailable("商店缓存格式无效")
        encoded = json.dumps(normalized, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        if len(encoded) > MAX_CACHE_BYTES:
            raise StoreUnavailable("商店缓存超过大小限制")
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        temp_name = ""
        try:
            with tempfile.NamedTemporaryFile(dir=self.cache_path.parent, prefix=".store-", suffix=".tmp", delete=False) as handle:
                handle.write(encoded)
                handle.flush()
                os.fsync(handle.fileno())
                temp_name = handle.name
            os.replace(temp_name, self.cache_path)
        finally:
            if temp_name:
                try:
                    Path(temp_name).unlink(missing_ok=True)
                except OSError:
                    pass
        with self._lock:
            self._memory = normalized

    def _fetch(self, path: str) -> str:
        if path not in {*STORE_VIEW_PATHS.values()} and not path.startswith("/detail/"):
            raise StoreValidationError("商店上游路径无效")
        target = path.removeprefix("/detail/") if path.startswith("/detail/") else ""
        url = f"{STORE_BASE}/{target}" if target else f"{STORE_BASE}{path}"
        request = Request(url, headers={"Accept": "text/html", "User-Agent": "Skill-Compass/4.0"})
        try:
            with self.opener(request, timeout=8) as response:
                return _read_response(response).decode("utf-8")
        except StoreError:
            raise
        except Exception as error:
            raise StoreUnavailable("商店暂时不可用") from error

    def _response_cache(self, fetched_at: float) -> dict[str, object]:
        age = max(0.0, self.now() - fetched_at)
        return {"status": _cache_status(age), "fetchedAt": _iso_time(fetched_at), "ageSeconds": int(age)}

    def _home_response(self, cache: dict[str, object]) -> dict[str, object]:
        return {
            "views": {key: list(cache["views"].get(key, []))[:12] for key in STORE_VIEW_PATHS},
            "categories": [dict(item) for item in STORE_CATEGORIES],
            "cache": self._response_cache(float(cache["fetchedAt"])),
        }

    def _refresh_home(self) -> dict[str, object]:
        previous = self._load_cache() or self._empty_cache()
        views = {key: list(previous["views"].get(key, [])) for key in STORE_VIEW_PATHS}
        succeeded = False
        for view, path in STORE_VIEW_PATHS.items():
            try:
                parsed = parse_ranked_page(self._fetch(path), limit=20)
            except StoreError:
                continue
            if parsed:
                views[view] = parsed
                succeeded = True
        if not succeeded and not any(views.values()):
            raise StoreUnavailable("商店暂时不可用")
        cache = {**previous, "version": 1, "fetchedAt": self.now(), "views": views}
        self._write_cache(cache)
        return cache

    def _schedule(self, key: str, callback: Callable[[], None]) -> None:
        with self._lock:
            if key in self._refreshing:
                return
            self._refreshing.add(key)

        def run() -> None:
            try:
                callback()
            except StoreError:
                pass
            finally:
                with self._lock:
                    self._refreshing.discard(key)

        self.background_runner(run)

    def home(self) -> dict[str, object]:
        cache = self._load_cache()
        if cache is None or not any(cache["views"].values()):
            return self._home_response(self._refresh_home())
        result = self._home_response(cache)
        if result["cache"]["status"] != "fresh":
            self._schedule("home", self._refresh_home)
        return result

    def _refresh_category(self, category_id: str, limit: int) -> dict[str, object]:
        if self.searcher is None:
            raise StoreUnavailable("商店分类暂时不可用")
        category = STORE_CATEGORY_MAP[category_id]
        try:
            raw_skills = self.searcher(category["query"], limit)
        except StoreError:
            raise
        except Exception as error:
            raise StoreUnavailable("商店分类暂时不可用") from error
        skills = [item for raw in raw_skills if (item := normalize_store_skill(raw)) is not None]
        skills.sort(key=lambda item: (not bool(item["isOfficial"]), -int(item["installs"]), str(item["name"]).casefold()))
        cache = self._load_cache() or self._empty_cache()
        categories = dict(cache["categories"])
        categories[category_id] = {"fetchedAt": self.now(), "skills": skills[:limit]}
        self._write_cache({**cache, "categories": categories})
        return categories[category_id]

    def list(self, *, view: object = "", category: object = "", limit: object = 20) -> dict[str, object]:
        try:
            normalized_limit = max(1, min(int(limit), 50))
        except (TypeError, ValueError):
            normalized_limit = 20
        category_id = clean_text(category, 40)
        view_id = clean_text(view, 20)
        if category_id:
            if category_id not in STORE_CATEGORY_MAP:
                raise StoreValidationError("未知商店分类")
            cache = self._load_cache()
            entry = cache["categories"].get(category_id) if cache else None
            if not isinstance(entry, dict):
                entry = self._refresh_category(category_id, normalized_limit)
            status = self._response_cache(float(entry["fetchedAt"]))
            if status["status"] != "fresh":
                self._schedule(f"category:{category_id}", lambda: self._refresh_category(category_id, normalized_limit))
            return {"category": category_id, "skills": list(entry["skills"])[:normalized_limit], "cache": status}
        if view_id not in STORE_VIEW_PATHS:
            raise StoreValidationError("未知商店榜单")
        home = self.home()
        return {"view": view_id, "skills": home["views"][view_id][:normalized_limit], "cache": home["cache"]}

    def detail(self, skill_id: object) -> dict[str, object]:
        normalized_id = clean_text(skill_id, 320)
        parts = normalized_id.split("/")
        if len(parts) == 3:
            source, item_id = "/".join(parts[:2]), parts[2]
        elif len(parts) == 2:
            source, item_id = parts
        else:
            raise StoreValidationError("Skill ID 格式无效")
        if not DISPLAY_SOURCE_RE.fullmatch(source) or not DISPLAY_SKILL_RE.fullmatch(item_id):
            raise StoreValidationError("Skill ID 格式无效")
        cache = self._load_cache()
        entry = cache["details"].get(normalized_id) if cache else None
        if not isinstance(entry, dict) or self.now() - float(entry["fetchedAt"]) > FRESH_SECONDS:
            page = self._fetch(f"/detail/{'/'.join(quote(part, safe='-._~:') for part in parts)}")
            parsed = parse_skill_detail_page(page)
            cache = self._load_cache() or self._empty_cache()
            details = dict(cache["details"])
            entry = {"fetchedAt": self.now(), "description": parsed["description"]}
            details[normalized_id] = entry
            self._write_cache({**cache, "details": details})
        return {
            "id": normalized_id,
            "source": source,
            "skillId": item_id,
            "description": clean_text(entry.get("description"), 800),
            "cache": self._response_cache(float(entry["fetchedAt"])),
        }
