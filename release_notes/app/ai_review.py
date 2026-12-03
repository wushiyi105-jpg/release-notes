"""AI 发版稿复核：判断、解释、处置备忘录，以及读取工具结果的有限规划。

模型只读应用层整理过的发版稿、改动清单、兼容/待复核统计和工具返回。
模型 Key、设置和原始表单不进模型；能否确认发版由领域规则按阻断项、兼容项
和前置条件判定，工具不接受任意改动键、文件路径、SQL 或网络地址。
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Callable, Literal

from pydantic import BaseModel, Field, ValidationError

from release_notes.ports.model_client import ModelClient, ModelError

MAX_STEPS = 5
MAX_TEXT = 6000
LIMITS = (
    "只核对本次发版稿的改动分类、影响范围、兼容说明、来源引用和待复核项；"
    "不核对隐私合规与对外宣传口径，也不替已确认版本补录未录入的口头改动。"
)
ALLOWED_TOOLS = {
    "release_context": "读取发版稿版本、标题、状态、修订号和整体统计；无参数。",
    "pending_changes": "读取待复核、缺说明或缺来源的改动及原因；无参数。",
    "change_context": "读取一条改动的公开信息、分类、兼容说明和来源引用；参数只能是本稿内的改动键。",
    "release_basis": "按领域规则汇总纳入前置条件、阻断原因和可确认条件；无参数。",
}


class ReviewError(ValueError):
    """用户可读的复核失败；页面保留当前发版稿并给重试/手工处理入口。"""


class Citation(BaseModel):
    source: str = Field(default="", max_length=120)
    label: str = Field(default="", max_length=160)
    value: str = Field(default="", max_length=240)


class Judgment(BaseModel):
    severity: Literal["none", "low", "medium", "high"]
    categories: list[str] = Field(default_factory=list, max_length=8)
    rationale: str = Field(min_length=1, max_length=2000)
    citations: list[Citation] = Field(default_factory=list, max_length=12)
    uncertainties: list[str] = Field(default_factory=list, max_length=8)


class Explanation(BaseModel):
    summary: str = Field(min_length=1, max_length=2000)
    points: list[str] = Field(default_factory=list, max_length=8)
    citations: list[Citation] = Field(default_factory=list, max_length=12)
    uncertainty: str = Field(default="", max_length=600)


class Memo(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    body: str = Field(min_length=1, max_length=MAX_TEXT)
    citations: list[Citation] = Field(default_factory=list, max_length=12)


class PlanDecision(BaseModel):
    action: str = Field(min_length=1, max_length=40)
    args: dict[str, Any] = Field(default_factory=dict)
    reason: str = Field(default="", max_length=600)


def _text(value: Any, limit: int = 240) -> str:
    return str(value if value is not None else "")[:limit]


def _public_change(change: dict[str, Any]) -> dict[str, Any]:
    return {
        "change_key": _text(change.get("change_key"), 24),
        "title": _text(change.get("title"), 120),
        "description": _text(change.get("description"), 400),
        "category": _text(change.get("category"), 16),
        "impact": _text(change.get("impact"), 16),
        "compat": _text(change.get("compat"), 16),
        "compat_note": _text(change.get("compat_note"), 300),
        "user_text": _text(change.get("user_text"), 300),
        "maintainer_text": _text(change.get("maintainer_text"), 300),
        "status": _text(change.get("status"), 16),
        "refs": [
            {
                "kind": _text(ref.get("kind"), 16),
                "source_id": _text(ref.get("source_id"), 40),
                "url": _text(ref.get("url"), 200),
                "title": _text(ref.get("title"), 120),
                "author": _text(ref.get("author"), 60),
                "source_date": _text(ref.get("source_date"), 12),
            }
            for ref in change.get("refs", [])
        ],
    }


def build_context(bundle: dict[str, Any]) -> dict[str, Any]:
    """只发送复核所需的公开业务字段；模型 Key、设置和原始表单不进模型。"""
    stats = bundle.get("stats") or {}
    raw_blockers = stats.get("blockers")
    blocker_items = raw_blockers if isinstance(raw_blockers, list) else []
    blocker_count = len(blocker_items) if isinstance(raw_blockers, list) else int(raw_blockers or 0)
    raw_changes = bundle.get("changes") or []
    changes = [_public_change(row) for row in raw_changes]
    metrics = [
        {"label": "改动总数", "value": str(stats.get("total", len(changes)))},
        {"label": "引用来源", "value": str(stats.get("source_count", 0))},
        {"label": "已合并", "value": str(stats.get("merged_count", 0))},
        {"label": "已纳入", "value": str(stats.get("included", 0))},
        {"label": "可展示", "value": str(stats.get("visible", 0))},
        {"label": "需兼容提醒", "value": str(stats.get("compat", 0))},
        {"label": "待复核", "value": str(stats.get("needs_review", 0))},
        {"label": "内部项", "value": str(stats.get("internal", 0))},
        {"label": "阻断", "value": str(blocker_count)},
        {"label": "可确认", "value": str(stats.get("can_confirm", False))},
        {"label": "只读", "value": str(stats.get("readonly", False))},
    ]
    return {
        "release": {
            "id": _text(bundle.get("id"), 24),
            "version": _text(bundle.get("version"), 24),
            "title": _text(bundle.get("title"), 120),
            "status": _text(bundle.get("status"), 16),
            "revision": bundle.get("revision"),
            "previous_version": _text(bundle.get("previous_version"), 24),
            "planned_date": _text(bundle.get("planned_date"), 12),
            "source_range": _text(bundle.get("source_range"), 120),
        },
        "changes": changes,
        "stats": {
            "total": int(stats.get("total", len(changes))),
            "source_count": int(stats.get("source_count", 0)),
            "merged_count": int(stats.get("merged_count", 0)),
            "included": int(stats.get("included", 0)),
            "visible": int(stats.get("visible", 0)),
            "compat": int(stats.get("compat", 0)),
            "needs_review": int(stats.get("needs_review", 0)),
            "internal": int(stats.get("internal", 0)),
            "blockers": blocker_count,
            "blocker_items": blocker_items,
            "can_confirm": bool(stats.get("can_confirm", False)),
            "readonly": bool(stats.get("readonly", False)),
        },
        "metrics": metrics,
        "allowed_tools": ALLOWED_TOOLS,
        "limits": LIMITS,
    }


def _tool_release_context(context: dict[str, Any]) -> dict[str, Any]:
    release = context["release"]
    stats = context["stats"]
    return {
        "release": release,
        "stats": stats,
        "metrics": context["metrics"],
        "quick_summary": (
            f"发版稿 {release['version']}（{release['title']}）状态 {release['status']}，"
            f"修订号 r{release['revision']}；共 {stats['total']} 条改动，"
            f"待复核 {stats['needs_review']}、需兼容提醒 {stats['compat']}、阻断 {stats['blockers']}。"
        ),
    }


def _tool_pending_changes(context: dict[str, Any]) -> dict[str, Any]:
    pending = [
        change
        for change in context["changes"]
        if change["status"] != "included" or not change["refs"] or not change["description"]
    ]
    return {
        "pending": pending,
        "count": len(pending),
        "summary": f"{len(pending)} 条改动待复核或缺说明/来源。" if pending else "没有待复核改动。",
    }


def _tool_change_context(context: dict[str, Any], args: dict[str, Any]) -> dict[str, Any]:
    if set(args) - {"change_key"}:
        raise ReviewError("change_context 只接受 change_key 参数")
    change_key = _text(args.get("change_key"), 60).strip()
    if not change_key:
        raise ReviewError("change_context 需要本稿内的改动键")
    item = next((row for row in context["changes"] if row["change_key"] == change_key), None)
    if item is None:
        raise ReviewError("该改动不在本次发版稿中，不能读取任意改动")
    return {
        **item,
        "summary": (
            f"{item['change_key']} {item['title']}（{item['category']}，影响 {item['impact']}，"
            f"兼容 {item['compat']}）；状态 {item['status']}，来源 {len(item['refs'])} 条。"
        ),
    }


def _tool_release_basis(context: dict[str, Any]) -> dict[str, Any]:
    stats = context["stats"]
    actions: list[str] = []
    if stats["blockers"]:
        actions.append("存在阻断项：必须先补齐缺失说明、兼容备注或来源引用，否则不能确认发版。")
    if stats["compat"]:
        actions.append("存在需要兼容提醒的改动：确认已在用户说明和维护者说明中写清升级/兼容路径。")
    if stats["needs_review"]:
        actions.append("有待复核改动：逐条核对分类、影响范围和兼容结论后再纳入。")
    if stats["blockers"] == 0 and stats["needs_review"] == 0:
        actions.append("无阻断且无待复核；仍需按纳入前置条件核对改动清单和导出内容。")
    return {
        "can_confirm": stats["can_confirm"] and stats["blockers"] == 0,
        "blocker_count": stats["blockers"],
        "compat_count": stats["compat"],
        "actions": actions,
        "limits": LIMITS,
        "summary": (
            f"还有 {stats['blockers']} 个阻断、{stats['needs_review']} 个待复核、"
            f"{stats['compat']} 个兼容提醒；不能直接确认发版。"
            if stats["blockers"] or stats["needs_review"]
            else "无阻断且无待复核；可进入确认前置条件复核。"
        ),
        "note": "能否确认发版由领域规则按阻断项、兼容项和前置条件计算；模型只解释和起草建议。",
    }


def execute_tool(name: str, args: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    if name not in ALLOWED_TOOLS:
        raise ReviewError(f"未登记的工具：{name}")
    if not isinstance(args, dict):
        raise ReviewError("工具参数必须是对象")
    if name != "change_context" and args:
        raise ReviewError(f"{name} 不接受参数")
    if name == "release_context":
        return _tool_release_context(context)
    if name == "pending_changes":
        return _tool_pending_changes(context)
    if name == "change_context":
        return _tool_change_context(context, args)
    if name == "release_basis":
        return _tool_release_basis(context)
    raise ReviewError(f"未登记的工具：{name}")


def _resolve_source(
    context: dict[str, Any],
    history: list[dict[str, Any]],
    source: str,
) -> tuple[str, str] | None:
    source = source.strip()
    if source == "summary":
        return "发版稿摘要", context["release"]["version"]
    if source.startswith("metric:"):
        label = source.split(":", 1)[1]
        metric = next((item for item in context["metrics"] if item["label"] == label), None)
        if metric is None:
            return None
        return f"指标 · {label}", metric["value"]
    if source.startswith("change:"):
        rest = source.split(":", 1)[1]
        if "." not in rest:
            return None
        change_key, field = rest.split(".", 1)
        item = next((row for row in context["changes"] if row["change_key"] == change_key), None)
        if item is None or field not in item:
            return None
        return f"改动 {item['change_key']} · {field}", str(item[field])
    if source.startswith("tool:"):
        try:
            step_no = int(source.split(":", 1)[1])
        except ValueError:
            return None
        step = next((item for item in history if int(item.get("step", 0)) == step_no), None)
        if step is None or step.get("error"):
            return None
        return f"工具 {step['tool']} 第 {step_no} 步", str(step.get("summary") or "")[:200]
    return None


def _normalize_citations(
    context: dict[str, Any],
    history: list[dict[str, Any]],
    raw: list[Citation],
) -> tuple[list[dict[str, str]], list[str]]:
    citations: list[dict[str, str]] = []
    dropped: list[str] = []
    seen: set[str] = set()
    for citation in raw:
        source = citation.source.strip()
        if not source or source in seen:
            continue
        resolved = _resolve_source(context, history, source)
        if resolved is None:
            dropped.append(source)
            continue
        label, value = resolved
        citations.append({"source": source, "label": label, "value": value})
        seen.add(source)
    return citations, dropped


SEVERITY_RANK = {"none": 0, "low": 1, "medium": 2, "high": 3}
AFFIRMATIVE_PHRASES = (
    "可以确认",
    "可直接确认",
    "可以直接确认发版",
    "可以发版",
    "可以直接发版",
    "无阻断",
    "没有阻断",
    "没有问题",
)


def _claims_ready(text: str) -> bool:
    return any(phrase in text for phrase in AFFIRMATIVE_PHRASES)


def _floor_severity(stats: dict[str, Any]) -> str:
    if stats["blockers"]:
        return "high"
    if stats["compat"]:
        return "medium"
    return "none"


def _parse_judgment(
    payload: dict[str, Any],
    context: dict[str, Any],
    history: list[dict[str, Any]],
) -> dict[str, Any]:
    try:
        judgment = Judgment.model_validate(payload)
    except ValidationError as exc:
        raise ReviewError(f"模型判断字段不符合约定：{exc.errors()[0].get('msg', '校验失败')}") from None
    citations, dropped = _normalize_citations(context, history, judgment.citations)
    stats = context["stats"]
    floor = _floor_severity(stats)
    severity: str = judgment.severity
    if stats["blockers"] or stats["compat"]:
        if SEVERITY_RANK[severity] < SEVERITY_RANK[floor]:
            severity = floor
    uncertainties = [str(item)[:400] for item in judgment.uncertainties] + [f"来源未定位：{item}" for item in dropped]
    if stats["blockers"]:
        note = f"本次有 {stats['blockers']} 个阻断、{stats['needs_review']} 个待复核"
        if not any("阻断" in item or "待复核" in item for item in uncertainties):
            uncertainties.append(note)
    if not any("隐私" in item or "宣传口径" in item or "口头改动" in item for item in uncertainties):
        uncertainties.append(LIMITS)
    rationale = judgment.rationale
    rationale_conflict = bool(stats["blockers"] or not stats["can_confirm"]) and _claims_ready(rationale)
    if rationale_conflict:
        rationale = (
            f"【与领域状态冲突，未采信】模型理由称可以确认，但领域层有 {stats['blockers']} 个阻断、"
            f"{stats['needs_review']} 个待复核；需修订后再确认。模型原文：{judgment.rationale[:600]}"
        )
    return {
        "severity": severity,
        "categories": [str(item)[:60] for item in judgment.categories],
        "rationale": rationale,
        "model_rationale": judgment.rationale,
        "rationale_conflict": rationale_conflict,
        "citations": citations,
        "uncertainties": uncertainties,
    }


def _parse_explanation(
    payload: dict[str, Any],
    context: dict[str, Any],
    history: list[dict[str, Any]],
) -> dict[str, Any]:
    try:
        explanation = Explanation.model_validate(payload)
    except ValidationError as exc:
        raise ReviewError(f"模型解释字段不符合约定：{exc.errors()[0].get('msg', '校验失败')}") from None
    citations, dropped = _normalize_citations(context, history, explanation.citations)
    stats = context["stats"]
    fact = (
        f"领域层结果：共 {stats['total']} 条改动，待复核 {stats['needs_review']}、"
        f"需兼容提醒 {stats['compat']}、阻断 {stats['blockers']}，"
        f"可确认 {stats['can_confirm']}。"
    )
    points = [fact] + [str(item)[:500] for item in explanation.points]
    uncertainty = explanation.uncertainty
    if dropped:
        uncertainty = (uncertainty + "；" if uncertainty else "") + f"来源未定位：{', '.join(dropped)}"
    if not uncertainty:
        uncertainty = LIMITS
    summary = explanation.summary
    summary_conflict = bool(stats["blockers"] or not stats["can_confirm"]) and _claims_ready(summary)
    if summary_conflict:
        summary = (
            f"【与领域状态冲突，未采信】{summary}（领域层：阻断 {stats['blockers']}、待复核 {stats['needs_review']}）"
        )
    return {
        "summary": summary,
        "model_summary": explanation.summary,
        "summary_conflict": summary_conflict,
        "points": points,
        "citations": citations,
        "uncertainty": uncertainty,
    }


def _parse_memo(
    payload: dict[str, Any],
    context: dict[str, Any],
    history: list[dict[str, Any]],
) -> dict[str, Any]:
    try:
        memo = Memo.model_validate(payload)
    except ValidationError as exc:
        raise ReviewError(f"模型生成字段不符合约定：{exc.errors()[0].get('msg', '校验失败')}") from None
    citations, dropped = _normalize_citations(context, history, memo.citations)
    body = memo.body.strip()
    if not body:
        raise ReviewError("模型没有生成可保存的发版复核备忘录")
    stats = context["stats"]
    memo_conflict = bool(stats["blockers"] or not stats["can_confirm"]) and _claims_ready(body)
    if memo_conflict:
        banner = (
            f"【处置状态：不可确认】领域层有 {stats['blockers']} 个阻断、{stats['needs_review']} 个待复核，"
            "模型正文却称可以确认；该结论未采信，请修订后再提交。\n\n模型原文（仅存档）：\n"
        )
        body = (banner + body)[:MAX_TEXT]
    pending_notice = ""
    if stats["blockers"] or stats["needs_review"]:
        pending_notice = (
            f"待核实：{stats['blockers']} 个阻断、{stats['needs_review']} 个待复核；未处理前不要确认本次发版。"
        )
        if pending_notice not in body:
            body = (body[: MAX_TEXT - len(pending_notice) - 2].rstrip() + "\n\n" + pending_notice).strip()
    boundary = f"复核边界：{LIMITS}"
    if boundary not in body:
        body = (body[: MAX_TEXT - len(boundary) - 2].rstrip() + "\n\n" + boundary).strip()
    return {
        "title": memo.title,
        "body": body,
        "memo_conflict": memo_conflict,
        "citations": citations,
        "dropped_sources": dropped,
        "pending_notice": pending_notice,
        "saved_at": "",
        "edited_at": "",
    }


def run_review(
    bundle: dict[str, Any], client: ModelClient, model_label: str = "", tool_executor: Callable[..., Any] | None = None
) -> dict[str, Any]:
    tool_call = tool_executor or execute_tool

    context = build_context(bundle)
    first = tool_call("release_context", {}, context)
    history: list[dict[str, Any]] = [
        {
            "step": 1,
            "tool": "release_context",
            "args": {},
            "summary": first["quick_summary"],
            "result": first,
        }
    ]
    stop_reason = "step_limit"
    for step_no in range(2, MAX_STEPS + 1):
        try:
            raw = client.plan_trace(context, history)
            decision = PlanDecision.model_validate(raw)
        except ModelError:
            raise
        except ValidationError:
            stop_reason = "invalid_action"
            break
        if decision.action == "finish":
            stop_reason = "finished"
            history.append(
                {
                    "step": step_no,
                    "tool": "finish",
                    "args": {},
                    "summary": decision.reason or "模型判断资料已足够，结束规划",
                    "result": {},
                }
            )
            break
        key = (decision.action, json.dumps(decision.args, ensure_ascii=False, sort_keys=True))
        if any(
            item["tool"] == decision.action
            and json.dumps(item.get("args", {}), ensure_ascii=False, sort_keys=True) == key[1]
            for item in history
        ):
            stop_reason = "duplicate_action"
            history.append(
                {
                    "step": step_no,
                    "tool": decision.action,
                    "args": decision.args,
                    "error": "重复调用同一工具和参数，已停止",
                    "summary": "重复动作，已停止",
                }
            )
            break
        try:
            tool_result = tool_call(decision.action, decision.args, context)
        except ReviewError as exc:
            stop_reason = "tool_error"
            history.append(
                {
                    "step": step_no,
                    "tool": decision.action,
                    "args": decision.args,
                    "error": str(exc),
                    "summary": f"工具失败：{exc}",
                }
            )
            continue
        history.append(
            {
                "step": step_no,
                "tool": decision.action,
                "args": decision.args,
                "summary": str(tool_result.get("summary") or "工具返回结果"),
                "result": tool_result,
            }
        )
        stop_reason = "max_steps"
    if stop_reason == "step_limit":
        stop_reason = "max_steps"

    judgment = _parse_judgment(client.judge_trace(context, history), context, history)
    explanation = _parse_explanation(client.explain_trace(context, history, judgment), context, history)
    memo = _parse_memo(client.generate_memo(context, history, judgment, explanation), context, history)
    severity_label = {
        "none": "无风险",
        "low": "低风险",
        "medium": "中风险",
        "high": "高风险",
    }.get(judgment["severity"], judgment["severity"])
    stats = context["stats"]
    return {
        "mode": "release-review",
        "source_release_id": context["release"]["id"],
        "release": context["release"],
        "title": f"发版稿复核 · {context['release']['version']}",
        "status": context["release"]["status"],
        "revision": 1,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "model_label": model_label,
        "sent_scope": {
            "fields": "发版稿版本/标题/状态/修订号、改动分类/影响/兼容/来源、统计和工具返回",
            "excluded": "模型 Key、设置、原始表单和已确认版本的私有备注",
        },
        "judgment": judgment,
        "explanation": explanation,
        "memo": memo,
        "decision": {
            "can_confirm": bool(stats["can_confirm"]) and stats["blockers"] == 0 and stats["needs_review"] == 0,
            "blockers": stats["blockers"],
            "needs_review": stats["needs_review"],
            "compat": stats["compat"],
            "conflict": bool(
                memo.get("memo_conflict") or judgment.get("rationale_conflict") or explanation.get("summary_conflict")
            ),
            "status": _decision_status(stats, memo, judgment, explanation),
        },
        "tool_trace": history,
        "stop_reason": stop_reason,
        "severity_label": severity_label,
        "counts": stats,
        "summary": _decision_summary(stats, memo, judgment, explanation),
    }


def _decision_status(
    stats: dict[str, Any], memo: dict[str, Any], judgment: dict[str, Any], explanation: dict[str, Any]
) -> str:
    if memo.get("memo_conflict") or judgment.get("rationale_conflict") or explanation.get("summary_conflict"):
        return "conflict"
    if stats["blockers"] or stats["needs_review"] or not stats["can_confirm"]:
        return "blocked"
    return "ready"


def _decision_summary(
    stats: dict[str, Any], memo: dict[str, Any], judgment: dict[str, Any], explanation: dict[str, Any]
) -> str:
    status = _decision_status(stats, memo, judgment, explanation)
    if status == "conflict":
        return "判断冲突：模型文案与可核对的放行条件不一致，需人工复核"
    if status == "blocked":
        return f"不可确认发版：阻断 {stats['blockers']} 项、待复核 {stats['needs_review']} 项"
    return "可以确认发版：阻断 0 项、待复核 0 项"


def review_markdown(review: dict[str, Any]) -> str:
    result = review.get("result") or {}
    memo = result.get("memo") or {}
    judgment = result.get("judgment") or {}
    explanation = result.get("explanation") or {}
    decision = result.get("decision") or {}
    decision_status = decision.get("status") or ("ready" if decision.get("can_confirm") else "blocked")
    decision_text = {
        "ready": "可以确认发版",
        "blocked": "不可确认发版",
        "conflict": "判断冲突，需人工复核",
    }.get(decision_status, decision_status)
    lines = [
        f"# {memo.get('title', '发版复核备忘录')}",
        "",
        f"- 发版稿：{result.get('source_release_id', '')}",
        f"- 稿件状态：{result.get('status', '')}",
        "",
        "## 系统放行状态",
        "",
        f"- 结论：{decision_text}",
        f"- 阻断：{decision.get('blockers', 0)} 项 · 待复核：{decision.get('needs_review', 0)} 项",
        "",
        "## 未核对的模型草稿（只供人工参考，不作为放行依据）",
        "",
        f"- 模型自评风险：{result.get('severity_label', '')}",
        "",
        str(judgment.get("rationale", "")),
        "",
    ]
    for item in judgment.get("uncertainties", []):
        lines.append(f"- 待核实：{item}")
    lines += ["", "### 判断引用", ""]
    for item in judgment.get("citations", []):
        lines.append(f"- `{item['source']}` · {item['label']}：{item['value']}")
    lines += ["", "## 解释", "", str(explanation.get("summary", "")), ""]
    for item in explanation.get("points", []):
        lines.append(f"- {item}")
    if explanation.get("uncertainty"):
        lines += ["", f"待核实：{explanation['uncertainty']}"]
    lines += ["", "## 工具轨迹", "", "| 步 | 工具 | 返回摘要 | 错误 |", "| --- | --- | --- | --- |"]
    for step in result.get("tool_trace", []):
        lines.append(
            f"| {step.get('step', '')} | `{step.get('tool', '')}` | "
            f"{str(step.get('summary', '')).replace('|', '/')} | {str(step.get('error', '') or '').replace('|', '/')} |"
        )
    lines += ["", "## 未核对的模型备忘录草稿", "", str(memo.get("body", "")), ""]
    if memo.get("edited_at"):
        lines.append(f"最后编辑：{memo['edited_at']}")
    return "\n".join(lines).rstrip() + "\n"


__all__ = [
    "ALLOWED_TOOLS",
    "Citation",
    "Explanation",
    "Judgment",
    "Memo",
    "PlanDecision",
    "ReviewError",
    "build_context",
    "execute_tool",
    "review_markdown",
    "run_review",
]
