"""发版说明领域规则：来源消歧、分类、兼容提醒与可追溯导出。

这个模块只依赖标准库。页面、CLI、导出和测试都调用同一组纯函数，
保证“页面上看到的”和“文件里带走的”来自同一份计算结果。
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import zipfile
from collections import OrderedDict
from datetime import date
from typing import Any

CATEGORY_LABELS = {
    "breaking": "不兼容变更",
    "feature": "新功能",
    "fix": "修复",
    "perf": "性能",
    "docs": "文档",
    "internal": "维护者改动",
}
CATEGORY_ORDER = ("breaking", "feature", "fix", "perf", "docs", "internal")
IMPACT_LABELS = {
    "all": "全体用户",
    "api": "API 调用方",
    "self_hosted": "自部署用户",
    "internal": "维护者",
}
COMPAT_LABELS = {
    "none": "无兼容影响",
    "breaking": "需要升级前处理",
    "deprecated": "即将废弃",
}
STATUS_LABELS = {
    "included": "已纳入",
    "needs_review": "待补说明",
}
REQUIRED_COLUMNS = (
    "change_id",
    "source_kind",
    "source_id",
    "title",
    "description",
    "category",
    "impact",
    "compat",
    "url",
)
OPTIONAL_COLUMNS = ("compat_note", "author", "source_date")


class DomainError(ValueError):
    """用户可纠正的业务错误。"""


def _clean(value: Any) -> str:
    return str(value or "").strip()


def normalize_category(raw: str) -> str:
    value = _clean(raw).lower()
    aliases = {"feat": "feature", "bugfix": "fix", "bug": "fix", "doc": "docs", "chore": "internal", "breaking_change": "breaking"}
    value = aliases.get(value, value)
    if value not in CATEGORY_LABELS:
        raise DomainError(f"未知分类：{raw}；可用：{', '.join(CATEGORY_LABELS)}")
    return value


def normalize_impact(raw: str) -> str:
    value = _clean(raw).lower()
    aliases = {"everyone": "all", "public": "all", "self-hosted": "self_hosted", "selfhosted": "self_hosted", "maintainers": "internal"}
    value = aliases.get(value, value)
    if value not in IMPACT_LABELS:
        raise DomainError(f"未知影响范围：{raw}；可用：{', '.join(IMPACT_LABELS)}")
    return value


def normalize_compat(raw: str) -> str:
    value = _clean(raw).lower()
    if value in {"", "no", "none", "false", "0", "n"}:
        return "none"
    if value in {"yes", "y", "true", "1", "breaking", "break"}:
        return "breaking"
    if value in {"deprecated", "deprecation", "warn"}:
        return "deprecated"
    raise DomainError(f"未知兼容标记：{raw}；可用：none / breaking / deprecated")


def parse_sources(text: str) -> list[dict[str, Any]]:
    """把 PR/提交 CSV 逐条解析，重复 change_id 合并但保留每个来源。"""
    cleaned = _clean(text).lstrip("\ufeff")
    if not cleaned:
        raise DomainError("改动来源为空；请粘贴 CSV 或选择文件。")
    reader = csv.DictReader(io.StringIO(cleaned))
    if not reader.fieldnames:
        raise DomainError("改动来源缺少表头。")
    headers = {(_clean(name).lower().lstrip("\ufeff")) for name in reader.fieldnames if name}
    missing = [name for name in REQUIRED_COLUMNS if name not in headers]
    if missing:
        raise DomainError(f"改动来源缺少列：{', '.join(missing)}")

    grouped: OrderedDict[str, dict[str, Any]] = OrderedDict()
    seen_refs: set[tuple[str, str, str]] = set()
    for line_no, raw in enumerate(reader, start=2):
        row = {(_clean(k).lower().lstrip("\ufeff")): _clean(v) for k, v in raw.items() if k is not None}
        if not any(row.values()):
            continue
        change_id = row.get("change_id", "")
        if not change_id:
            raise DomainError(f"第 {line_no} 行缺少 change_id。")
        source_id = row.get("source_id", "")
        if not source_id:
            raise DomainError(f"第 {line_no} 行（{change_id}）缺少 source_id。")
        title = row.get("title", "")
        if not title:
            raise DomainError(f"第 {line_no} 行（{change_id}）缺少 title。")
        source_kind = row.get("source_kind", "") or "source"
        ref_key = (change_id, source_kind.lower(), source_id)
        if ref_key in seen_refs:
            raise DomainError(f"第 {line_no} 行（{change_id}）重复来源：{source_kind} {source_id}。")
        seen_refs.add(ref_key)
        source_date = row.get("source_date", "")
        if source_date:
            try:
                date.fromisoformat(source_date)
            except ValueError as exc:
                raise DomainError(f"第 {line_no} 行（{change_id}）来源日期不是 YYYY-MM-DD：{source_date}") from exc
        category = normalize_category(row.get("category", ""))
        impact = normalize_impact(row.get("impact", ""))
        compat = normalize_compat(row.get("compat", ""))
        if category == "breaking" and compat == "none":
            raise DomainError(f"第 {line_no} 行（{change_id}）分类为 breaking，但 compat 不是 breaking。")
        description = row.get("description", "")
        compat_note = row.get("compat_note", "")
        ref = {
            "kind": source_kind,
            "source_id": source_id,
            "url": row.get("url", ""),
            "title": title,
            "author": row.get("author", ""),
            "source_date": source_date,
        }
        if change_id not in grouped:
            grouped[change_id] = {
                "change_key": change_id,
                "title": title,
                "description": description,
                "category": category,
                "impact": impact,
                "compat": compat,
                "compat_note": compat_note,
                "user_text": description,
                "maintainer_text": description,
                "status": "needs_review" if not description or (compat != "none" and not compat_note) else "included",
                "sort_order": len(grouped) + 1,
                "refs": [ref],
            }
            continue

        change = grouped[change_id]
        for name in ("category", "impact", "compat"):
            if change[name] != {"category": category, "impact": impact, "compat": compat}[name]:
                raise DomainError(f"第 {line_no} 行（{change_id}）的 {name} 与同组其他来源不一致。")
        if len(description) > len(change["description"]):
            change["description"] = description
            change["user_text"] = description
            change["maintainer_text"] = description
        if compat_note and not change["compat_note"]:
            change["compat_note"] = compat_note
        change["refs"].append(ref)

    changes = list(grouped.values())
    for change in changes:
        if change["compat"] != "none" and change["compat_note"]:
            # 兼容标记有明确说明后才允许进入正式稿。
            if change["description"]:
                change["status"] = "included"
    return changes


def validate_change(values: dict[str, Any]) -> dict[str, Any]:
    """校验编辑表单；返回可直接写入数据库的规范字段。"""
    title = _clean(values.get("title"))
    if len(title) < 2:
        raise DomainError("改动标题至少 2 个字。")
    description = _clean(values.get("description"))
    category = normalize_category(_clean(values.get("category")))
    impact = normalize_impact(_clean(values.get("impact")))
    compat = normalize_compat(_clean(values.get("compat")))
    compat_note = _clean(values.get("compat_note"))
    status = _clean(values.get("status")) or "included"
    if status not in STATUS_LABELS:
        raise DomainError("状态只能是 included 或 needs_review。")
    if category == "breaking" and compat == "none":
        raise DomainError("分类为 breaking 时，兼容标记必须为 breaking。")
    user_text = _clean(values.get("user_text")) or description
    maintainer_text = _clean(values.get("maintainer_text")) or description
    if status == "included":
        if not description:
            raise DomainError("纳入发版前必须补原始说明；可先保存为待补说明。")
        if compat != "none" and not compat_note:
            raise DomainError("兼容变更必须写清升级前要做什么。")
        if not user_text:
            raise DomainError("纳入发版前必须写用户版说明。")
    return {
        "title": title,
        "description": description,
        "category": category,
        "impact": impact,
        "compat": compat,
        "compat_note": compat_note,
        "user_text": user_text,
        "maintainer_text": maintainer_text,
        "status": status,
    }


def source_label(change: dict[str, Any], markdown: bool = False) -> str:
    parts: list[str] = []
    for ref in change.get("refs", []):
        kind = _clean(ref.get("kind")).upper() or "SOURCE"
        source_id = _clean(ref.get("source_id"))
        text = f"{kind} {source_id}"
        url = _clean(ref.get("url"))
        if markdown and url:
            parts.append(f"[{text}]({url})")
        else:
            parts.append(text)
    return " / ".join(parts) or "未登记来源"


def release_stats(release: dict[str, Any], changes: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(changes)
    source_count = sum(len(change.get("refs", [])) for change in changes)
    included = [change for change in changes if change.get("status") == "included"]
    compat = [change for change in included if change.get("compat") != "none"]
    needs_review = [change for change in changes if change.get("status") == "needs_review"]
    internal = [change for change in included if change.get("category") == "internal"]
    visible = [change for change in included if change.get("category") != "internal"]
    blockers: list[str] = []
    for change in needs_review:
        blockers.append(f"{change['change_key']} 缺原始说明或兼容说明")
    for change in changes:
        if not change.get("refs"):
            blockers.append(f"{change['change_key']} 没有来源引用")
        if change.get("status") == "included" and change.get("compat") != "none" and not _clean(change.get("compat_note")):
            blockers.append(f"{change['change_key']} 兼容提醒为空")
    return {
        "total": total,
        "source_count": source_count,
        "merged_count": max(0, source_count - total),
        "included": len(included),
        "visible": len(visible),
        "compat": len(compat),
        "needs_review": len(needs_review),
        "internal": len(internal),
        "blockers": blockers,
        "can_confirm": release.get("status") == "draft" and total > 0 and not blockers,
        "readonly": release.get("status") == "confirmed",
    }


def status_label(status: str) -> str:
    return {"draft": "发版稿", "confirmed": "已确认"}.get(status, status)


def category_label(category: str) -> str:
    return CATEGORY_LABELS.get(category, category)


def impact_label(impact: str) -> str:
    return IMPACT_LABELS.get(impact, impact)


def compat_label(compat: str) -> str:
    return COMPAT_LABELS.get(compat, compat)


def _grouped(changes: list[dict[str, Any]]) -> list[tuple[str, list[dict[str, Any]]]]:
    groups: list[tuple[str, list[dict[str, Any]]]] = []
    for category in CATEGORY_ORDER:
        items = [c for c in changes if c.get("category") == category]
        if items:
            groups.append((category, items))
    return groups


def grouped_changes(changes: list[dict[str, Any]]) -> list[tuple[str, list[dict[str, Any]]]]:
    """按固定顺序分组；只返回已纳入且面向用户的改动。"""
    visible = [c for c in changes if c.get("status") == "included" and c.get("category") != "internal"]
    return _grouped(visible)


def compatibility_changes(changes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        c for c in changes
        if c.get("status") == "included" and c.get("compat") != "none"
    ]



def user_markdown(release: dict[str, Any], changes: list[dict[str, Any]]) -> str:
    stats = release_stats(release, changes)
    visible = [c for c in changes if c.get("status") == "included" and c.get("category") != "internal"]
    lines = [
        f"# {release['version']} · {release['title']}",
        "",
        f"- 发布日期：{release.get('planned_date') or '待定'}",
        f"- 上一版本：{release.get('previous_version') or '未登记'}",
        f"- 来源区间：{release.get('source_range') or '未登记'}",
        "",
        f"本版共核对 {stats['total']} 条改动，面向用户 {stats['visible']} 条，需要升级前处理 {stats['compat']} 条。",
        "",
    ]
    compat = [c for c in visible if c.get("compat") != "none"]
    if compat:
        lines += ["## 升级前请确认", ""]
        for change in compat:
            lines += [f"- **{change['title']}**：{change['compat_note']}", f"  来源：{source_label(change, markdown=True)}"]
        lines.append("")
    for category, items in _grouped(visible):
        lines += [f"## {category_label(category)}", ""]
        for change in items:
            lines += [f"### {change['title']}", "", change.get("user_text") or change.get("description") or "", "", f"来源：{source_label(change, markdown=True)}", ""]
    if not visible:
        lines += ["这一版还没有面向用户的改动。", ""]
    return "\n".join(lines).rstrip() + "\n"


def maintainer_markdown(release: dict[str, Any], changes: list[dict[str, Any]]) -> str:
    stats = release_stats(release, changes)
    lines = [
        f"# {release['version']} · 维护者发版底稿",
        "",
        f"- 状态：{status_label(str(release.get('status')))} · revision {release.get('revision')}",
        f"- 来源：{stats['source_count']} 条原始记录 → {stats['total']} 条改动（合并 {stats['merged_count']} 条）",
        f"- 兼容提醒：{stats['compat']} 条；待补：{stats['needs_review']} 条；仅维护者：{stats['internal']} 条",
        "",
        "| 编号 | 分类 | 影响 | 兼容 | 状态 | 标题 | 来源 |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for change in changes:
        lines.append(
            "| {key} | {cat} | {impact} | {compat} | {status} | {title} | {source} |".format(
                key=change.get("change_key", ""),
                cat=category_label(str(change.get("category"))),
                impact=impact_label(str(change.get("impact"))),
                compat=compat_label(str(change.get("compat"))),
                status=STATUS_LABELS.get(str(change.get("status")), str(change.get("status"))),
                title=str(change.get("title", "")).replace("|", "\\|"),
                source=source_label(change, markdown=True).replace("|", "\\|"),
            )
        )
    lines += ["", "## 原始说明", ""]
    for change in changes:
        lines += [f"### {change['change_key']} · {change['title']}", "", change.get("maintainer_text") or change.get("description") or "（缺说明）", ""]
        if change.get("compat_note"):
            lines += [f"兼容提醒：{change['compat_note']}", ""]
        for ref in change.get("refs", []):
            lines.append(f"- {ref.get('kind', 'source').upper()} {ref.get('source_id')} · {ref.get('author') or '未署名'} · {ref.get('source_date') or '日期未知'} · {ref.get('url') or '无链接'}")
        lines.append("")
    if stats["blockers"]:
        lines += ["## 发布前阻塞", ""] + [f"- {item}" for item in stats["blockers"]] + [""]
    return "\n".join(lines).rstrip() + "\n"


def changes_csv(changes: list[dict[str, Any]]) -> str:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["change_key", "title", "category", "impact", "compat", "status", "compat_note", "user_text", "sources"])
    for change in changes:
        writer.writerow([
            change.get("change_key", ""),
            change.get("title", ""),
            change.get("category", ""),
            change.get("impact", ""),
            change.get("compat", ""),
            change.get("status", ""),
            change.get("compat_note", ""),
            change.get("user_text", ""),
            source_label(change),
        ])
    return out.getvalue()


def source_changes_csv(changes: list[dict[str, Any]]) -> str:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["change_id", "source_kind", "source_id", "title", "description", "category", "impact", "compat", "compat_note", "url", "author", "source_date"])
    for change in changes:
        for ref in change.get("refs", []):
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
    return out.getvalue()


def manifest(release: dict[str, Any], changes: list[dict[str, Any]], product: str = "Release Notes") -> str:
    stats = release_stats(release, changes)
    payload = {
        "product": product,
        "product_version": release.get("product_version", "0.1.5"),
        "release": {
            "id": release.get("id"),
            "version": release.get("version"),
            "title": release.get("title"),
            "status": release.get("status"),
            "revision": release.get("revision"),
            "previous_version": release.get("previous_version"),
            "planned_date": release.get("planned_date"),
            "source_range": release.get("source_range"),
        },
        "counts": {key: stats[key] for key in ("total", "source_count", "merged_count", "visible", "compat", "needs_review", "internal")},
        "blockers": stats["blockers"],
        "changes": [
            {
                "key": change.get("change_key"),
                "title": change.get("title"),
                "category": change.get("category"),
                "impact": change.get("impact"),
                "compat": change.get("compat"),
                "status": change.get("status"),
                "compat_note": change.get("compat_note"),
                "sources": change.get("refs", []),
            }
            for change in changes
        ],
    }
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n"


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def export_files(release: dict[str, Any], changes: list[dict[str, Any]], product: str = "Release Notes") -> dict[str, str]:
    """返回文件名 → 文本内容。ZIP 由调用方用固定时间戳打包。"""
    files = {
        "user-notes.md": user_markdown(release, changes),
        "maintainer-notes.md": maintainer_markdown(release, changes),
        "changes.csv": changes_csv(changes),
        "source-changes.csv": source_changes_csv(changes),
        "manifest.json": manifest(release, changes, product),
    }
    lines = [f"{sha256_text(content)}  {name}" for name, content in sorted(files.items())]
    files["SHA256SUMS.txt"] = "\n".join(lines) + "\n"
    return files


def zip_files(files: dict[str, str]) -> bytes:
    """固定时间戳与排序，保证同一数据库状态两次导出字节一致。"""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(files):
            info = zipfile.ZipInfo(name, date_time=(2020, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, files[name].encode("utf-8"))
    return buffer.getvalue()


def export_pack(release: dict[str, Any], changes: list[dict[str, Any]], product: str = "Release Notes") -> tuple[dict[str, str], bytes]:
    files = export_files(release, changes, product)
    return files, zip_files(files)


__all__ = [
    "CATEGORY_LABELS",
    "COMPAT_LABELS",
    "IMPACT_LABELS",
    "STATUS_LABELS",
    "DomainError",
    "category_label",
    "changes_csv",
    "compat_label",
    "compatibility_changes",
    "export_files",
    "export_pack",
    "grouped_changes",
    "impact_label",
    "maintainer_markdown",
    "manifest",
    "normalize_category",
    "normalize_compat",
    "normalize_impact",
    "parse_sources",
    "release_stats",
    "sha256_text",
    "source_changes_csv",
    "source_label",
    "status_label",
    "user_markdown",
    "validate_change",
    "zip_files",
]
