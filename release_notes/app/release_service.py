"""发版稿用例：导入、修改、确认和导出。

路由只负责收集表单，业务校验和写库集中在这里。
"""
from __future__ import annotations

import re
from datetime import date
from typing import Any

from release_notes import __version__
from release_notes.adapters.db import (
    DuplicateVersion,
    LockedRelease,
    NotFound,
    ReleaseBlocked,
    StaleRevision,
    StoreError,
    store,
)
from release_notes.domain.release import (
    DomainError,
    export_pack,
    parse_sources,
    release_stats,
    validate_change,
)

VERSION_RE = re.compile(r"^v?\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?$")


def normalize_version(raw: str) -> str:
    version = str(raw or "").strip()
    if not version:
        raise DomainError("版本号不能为空。")
    if not version.startswith("v"):
        version = "v" + version
    if not VERSION_RE.match(version):
        raise DomainError("版本号格式应类似 v0.3.0。")
    return version


def parse_import_fields(fields: dict[str, Any], source_text: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    version = normalize_version(str(fields.get("version", "")))
    title = str(fields.get("title", "")).strip()
    if len(title) < 2:
        raise DomainError("版本标题至少 2 个字。")
    planned_date = str(fields.get("planned_date", "")).strip()
    if planned_date:
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", planned_date):
            raise DomainError("计划发布日期应写成 YYYY-MM-DD。")
        try:
            date.fromisoformat(planned_date)
        except ValueError as exc:
            raise DomainError(f"计划发布日期不存在：{planned_date}") from exc
    changes = parse_sources(source_text)
    if not changes:
        raise DomainError("没有解析到改动；请检查 CSV 是否只有表头。")
    return {
        "version": version,
        "title": title,
        "previous_version": str(fields.get("previous_version", "")).strip(),
        "planned_date": planned_date,
        "source_range": str(fields.get("source_range", "")).strip(),
    }, changes


def create_release(fields: dict[str, Any], source_text: str) -> str:
    clean_fields, changes = parse_import_fields(fields, source_text)
    return store.create_release(clean_fields, changes)


def update_change(release_id: str, change_id: str, values: dict[str, Any], base_revision: int) -> int:
    normalized = validate_change(values)
    return store.update_change(release_id, change_id, normalized, base_revision)


def confirm_release(release_id: str, base_revision: int) -> int:
    return store.confirm_release(release_id, base_revision)


def export_payload(release_id: str) -> tuple[dict[str, Any], dict[str, str], bytes]:
    release = store.get_release(release_id)
    if release is None:
        raise NotFound(f"发版稿 {release_id} 不存在")
    files, pack = export_pack(release, release["changes"])
    return release, files, pack


def sample_bundle(sample: dict[str, Any]) -> dict[str, Any]:
    changes = parse_sources(str(sample.get("changes", "")))
    release = {
        "id": "SAMPLE",
        "version": str(sample.get("version", "v0.3.0")),
        "title": str(sample.get("title", "当前版本发版稿")),
        "status": "draft",
        "revision": 4,
        "previous_version": str(sample.get("previous_version", "")),
        "planned_date": str(sample.get("planned_date", "")),
        "source_range": str(sample.get("source_range", "")),
        "created_at": "",
        "updated_at": "",
        "product_version": __version__,
    }
    release["changes"] = changes
    release["stats"] = release_stats(release, changes)
    return release


__all__ = [
    "DuplicateVersion",
    "LockedRelease",
    "NotFound",
    "ReleaseBlocked",
    "StaleRevision",
    "StoreError",
    "confirm_release",
    "create_release",
    "export_payload",
    "normalize_version",
    "parse_import_fields",
    "sample_bundle",
    "update_change",
]
