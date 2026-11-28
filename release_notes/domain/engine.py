"""发版说明：去重来源、分类、兼容提醒。"""
from __future__ import annotations

from typing import Any

from ._base import DomainError, finish, list_section, rows, table_section


def run(fields: dict[str, Any]) -> dict[str, Any]:
    changes = rows(str(fields.get("changes", "")), ("id", "title", "kind", "compat", "pr"), "改动")
    version = str(fields.get("version", "")).strip()
    if not version:
        raise DomainError("请填写版本号")
    seen: dict[str, dict[str, str]] = {}
    dup = []
    for c in changes:
        if c["id"] in seen:
            dup.append(c["id"])
            continue
        seen[c["id"]] = c
    compat = [c for c in seen.values() if c["compat"].lower() in {"yes", "y", "true"}]
    out, notes = [], []
    for c in seen.values():
        if c["compat"].lower() in {"yes", "y", "true"}:
            notes.append(f"{c['id']}：{c['title']}（升级前确认）")
        out.append([c["id"], c["title"], c["kind"], "是" if c["compat"].lower() in {"yes", "y", "true"} else "否", c["pr"] or "无来源"])
    status = "ok"
    summary = f"{len(seen)} 条改动，{len(compat)} 条兼容提醒，{len(dup)} 条重复已合并。"
    sections = [table_section("逐条改动", ["ID", "标题", "类型", "兼容", "来源"], out),
                list_section("兼容提醒", notes or ["没有兼容变更。"])]
    return finish(status, f"发版说明 · {version}", summary,
                  [{"label": "改动", "value": str(len(seen))}, {"label": "兼容", "value": str(len(compat)), "tone": "warn" if compat else "good"},
                   {"label": "合并重复", "value": str(len(dup))}],
                  sections, "发版说明.csv", ["id", "title", "kind", "compat", "source"], out)
