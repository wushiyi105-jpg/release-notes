"""产品配置：文案、字段、样例和主题只在这里改。"""
from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from typing import Any

from release_notes import __version__

ROOT = Path(__file__).resolve().parents[2]


def _sample_from_seed() -> dict[str, Any]:
    try:
        payload = json.loads((ROOT / "data" / "seed.json").read_text("utf-8"))
        release = payload["releases"][0]
    except (OSError, ValueError, KeyError, IndexError):
        return {
            "version": "v0.3.0",
            "title": "更清楚的导出，更稳妥的升级",
            "previous_version": "v0.2.4",
            "planned_date": "2026-12-05",
            "source_range": "2026-11-18..2026-12-01",
            "changes": "change_id,source_kind,source_id,title,description,category,impact,compat,url\n",
        }
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow([
        "change_id", "source_kind", "source_id", "title", "description",
        "category", "impact", "compat", "compat_note", "url", "author", "source_date",
    ])
    for change in release.get("changes", []):
        refs = change.get("refs", []) or [{}]
        for ref in refs:
            writer.writerow([
                change.get("change_key", ""),
                ref.get("kind", ""),
                ref.get("source_id", ""),
                change.get("title", ""),
                change.get("description", ""),
                change.get("category", ""),
                change.get("impact", ""),
                change.get("compat", ""),
                change.get("compat_note", ""),
                ref.get("url", ""),
                ref.get("author", ""),
                ref.get("source_date", ""),
            ])
    return {
        "version": release.get("version", "v0.3.0"),
        "title": release.get("title", "当前版本发版稿"),
        "previous_version": release.get("previous_version", ""),
        "planned_date": release.get("planned_date", ""),
        "source_range": release.get("source_range", ""),
        "changes": out.getvalue(),
    }


PRODUCT: dict[str, Any] = {
    "name": "Release Notes",
    "repo": "release-notes",
    "scope": "local",
    "slug": "release-notes",
    "pkg": "release_notes",
    "version": __version__,
    "cn": "发版台",
    "kicker": "改动来源与用户版发版稿",
    "headline": "每条改动，都能点回它从哪来。",
    "deck": "把提交和 PR 清单整理成用户看得懂的版本说明：合并重复、标出兼容变更，用户版与维护者版都保留同一条来源。",
    "action": "导入并生成发版稿",
    "steps": [
        "导入来源",
        "核对分类与兼容",
        "导出双版本",
    ],
    "fields": [
        {"name": "version", "label": "版本号", "rows": 1, "placeholder": "v0.3.0"},
        {"name": "title", "label": "版本标题", "rows": 1, "placeholder": "一句话说清这一版"},
        {"name": "previous_version", "label": "上一版本", "rows": 1, "placeholder": "v0.2.4"},
        {"name": "planned_date", "label": "计划发布日期", "rows": 1, "placeholder": "2026-12-05"},
        {"name": "source_range", "label": "来源区间", "rows": 1, "placeholder": "2026-11-18..2026-12-01"},
        {"name": "changes", "label": "改动来源 CSV（change_id,source_kind,source_id,title,description,category,impact,compat,url）", "rows": 16, "placeholder": "change_id,source_kind,source_id,title,..."},
    ],
    "sample": _sample_from_seed(),
    "theme": {
        "bg": "#f5f0e6",
        "surface": "#fffdf8",
        "ink": "#1f2a2a",
        "muted": "#5f655f",
        "line": "#d8cbb7",
        "accent": "#9e3b2b",
        "accent2": "#2e6b5e",
        "radius": "6px",
        "font": "system-ui, sans-serif",
        "serif": "Georgia, 'Times New Roman', serif",
    },
    "layout": "split",
}
