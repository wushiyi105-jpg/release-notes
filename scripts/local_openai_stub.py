"""Local OpenAI-compatible test double for Release Notes v0.1.5 evidence only.

It is NOT a language model. It exercises the real HTTP adapter, tool planning,
judgment, explanation, memo save and revision-conflict paths without a key.
"""

from __future__ import annotations

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def _pending_changes(context: dict) -> list[dict]:
    return [
        change
        for change in context.get("changes", [])
        if change.get("status") != "included" or not change.get("refs") or not change.get("description")
    ]


def _review_response(system: str, payload: dict) -> dict | None:
    if "Release Notes 复核规划" in system:
        history = payload.get("history") or []
        context = payload.get("context") or {}
        stats = context.get("stats") or {}
        tools = [step.get("tool") for step in history]
        pending = _pending_changes(context)
        if "pending_changes" not in tools and pending:
            action = "pending_changes"
            args: dict[str, object] = {}
        elif "change_context" not in tools and pending:
            first = pending[0]
            action = "change_context"
            args = {"change_key": first["change_key"]}
        elif "release_basis" not in tools:
            action = "release_basis"
            args = {}
        else:
            action = "finish"
            args = {}
        return {"action": action, "args": args, "reason": "根据上一步真实返回继续"}

    if "Release Notes 复核判断" in system:
        context = payload.get("context") or {}
        stats = context.get("stats") or {}
        if stats.get("blockers"):
            severity = "high"
        elif stats.get("compat"):
            severity = "medium"
        else:
            severity = "none"
        return {
            "severity": severity,
            "categories": ["发版复核"],
            "rationale": (
                f"改动共 {stats.get('total', 0)} 条，待复核 {stats.get('needs_review', 0)}，"
                f"需兼容提醒 {stats.get('compat', 0)}，阻断 {stats.get('blockers', 0)}。"
                + (
                    "存在阻断或待复核改动，未处理前不要确认本次发版。"
                    if stats.get("blockers") or stats.get("needs_review")
                    else "无阻断且无待复核，可进入确认前置条件复核。"
                )
            ),
            "citations": [
                {"source": "summary", "label": "发版稿摘要", "value": context.get("release", {}).get("version", "")},
                {"source": "metric:阻断", "label": "阻断", "value": str(stats.get("blockers", 0))},
                {"source": "tool:2", "label": "待复核改动工具"},
            ],
            "uncertainties": ["隐私合规与对外宣传口径不在本次复核范围内"],
        }

    if "Release Notes 复核解释" in system:
        context = payload.get("context") or {}
        stats = context.get("stats") or {}
        return {
            "summary": "稿件状态由领域层按改动分类、兼容说明、来源引用和待复核项计算；阻断与待复核改动先补齐再确认。",
            "points": [
                f"改动 {stats.get('total', 0)} 条，待复核 {stats.get('needs_review', 0)}，"
                f"需兼容提醒 {stats.get('compat', 0)}，阻断 {stats.get('blockers', 0)}。",
                "确认前先处理阻断与待复核改动；通过纳入前置条件核对后再导出双版本。",
            ],
            "citations": [{"source": "summary", "label": "发版稿摘要", "value": context.get("release", {}).get("version", "")}],
            "uncertainty": "",
        }

    if "Release Notes 复核备忘录生成" in system:
        context = payload.get("context") or {}
        stats = context.get("stats") or {}
        return {
            "title": "发版复核备忘录（草稿）",
            "body": (
                f"一、当前发版状态：版本 {context.get('release', {}).get('version', '')}，"
                f"改动 {stats.get('total', 0)} 条，待复核 {stats.get('needs_review', 0)}，"
                f"需兼容提醒 {stats.get('compat', 0)}。\n"
                "二、确认前必须先处理：阻断项补齐缺失说明、兼容备注或来源引用；待复核改动逐条核对分类、影响范围和兼容结论。\n"
                "三、交接给下一班：发版前逐条核对改动分类、来源引用和导出的用户/维护者双版本说明。\n"
                "四、边界：只核对本次公开业务字段，不包含隐私合规核验和对外宣传承诺。"
            ),
            "citations": [{"source": "metric:阻断", "label": "阻断"}],
        }
    return None


class Handler(BaseHTTPRequestHandler):
    server_version = "ReleaseNotesLocalStub/0.0"
    log_path: Path | None = None

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw.decode("utf-8"))
            messages = payload.get("messages") or []
            system = next((m.get("content", "") for m in messages if m.get("role") == "system"), "")
            user = next((m.get("content", "") for m in reversed(messages) if m.get("role") == "user"), "")
        except (json.JSONDecodeError, AttributeError):
            self.send_error(400, "bad json")
            return
        if "只回复 ok" in user:
            content = "ok"
        else:
            try:
                review = _review_response(system, json.loads(user))
            except (json.JSONDecodeError, AttributeError):
                review = None
            content = json.dumps(
                review if review is not None else {"fields": {}, "missing": [], "notes": []},
                ensure_ascii=False,
            )
        body = json.dumps({"choices": [{"message": {"content": content}}]}, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        if self.log_path:
            with self.log_path.open("a", encoding="utf-8") as out:
                out.write(json.dumps({"user": user, "returned": json.loads(content)}, ensure_ascii=False) + "\n")

    def log_message(self, format: str, *args: object) -> None:
        return


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8799)
    parser.add_argument("--log", default="")
    args = parser.parse_args()
    Handler.log_path = Path(args.log) if args.log else None
    if Handler.log_path:
        Handler.log_path.parent.mkdir(parents=True, exist_ok=True)
        Handler.log_path.write_text("", encoding="utf-8")
    ThreadingHTTPServer(("127.0.0.1", args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
