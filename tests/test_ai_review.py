"""AI 发版稿复核：上下文隔离、风险下限、工具轨迹与 Web 存取/冲突/导出。"""

import json

from fastapi.testclient import TestClient

from release_notes.adapters import db
from release_notes.app.ai_review import build_context, run_review
from release_notes.iface import web
from release_notes.iface.settings_store import SettingsStore


def _fp() -> str:
    from release_notes.iface import web
    return web.review_task.config_fingerprint(web.settings_store.ai_config() or {})


class FakeReviewModel:
    """按上下文驱动规划；不触网，返回符合约定的判断/解释/备忘录。"""

    def plan_trace(self, context: dict, history: list[dict]) -> dict:
        tools = [step["tool"] for step in history]
        pending = [
            change
            for change in context["changes"]
            if change["status"] != "included" or not change["refs"] or not change["description"]
        ]
        if "pending_changes" not in tools and pending:
            return {"action": "pending_changes", "args": {}, "reason": "有待复核改动"}
        if "change_context" not in tools and pending:
            first = pending[0]
            return {
                "action": "change_context",
                "args": {"change_key": first["change_key"]},
                "reason": "核对一条改动",
            }
        if "release_basis" not in tools:
            return {"action": "release_basis", "args": {}, "reason": "核对确认依据"}
        return {"action": "finish", "args": {}, "reason": "资料足够"}

    def judge_trace(self, context: dict, history: list[dict]) -> dict:
        stats = context["stats"]
        if stats["blockers"]:
            severity = "high"
        elif stats["compat"]:
            severity = "medium"
        else:
            severity = "none"
        return {
            "severity": severity,
            "categories": ["发版复核"],
            "rationale": f"{stats['blockers']} 阻断，{stats['needs_review']} 待复核，{stats['compat']} 兼容提醒。",
            "citations": [
                {"source": "summary", "label": "发版稿摘要", "value": context["release"]["version"]},
                {"source": "metric:阻断", "label": "阻断", "value": str(stats["blockers"])},
            ],
            "uncertainties": [],
        }

    def explain_trace(self, context: dict, history: list[dict], judgment: dict) -> dict:
        return {
            "summary": "按改动分类、兼容说明和来源引用复核本次发版稿。",
            "points": ["领域层已统计改动总数、待复核、兼容提醒和阻断项。"],
            "citations": [{"source": "summary", "label": "发版稿摘要", "value": context["release"]["version"]}],
            "uncertainty": "",
        }

    def generate_memo(self, context: dict, history: list[dict], judgment: dict, explanation: dict) -> dict:
        return {
            "title": f"发版复核备忘录 · {context['release']['version']}",
            "body": "当前发版状态见改动清单。\n确认前先处理阻断与待复核改动。",
            "citations": [],
        }


def _release_id() -> str:
    release = db.store.current_release()
    assert release is not None
    return release["id"]


def test_context_excludes_secret_and_raw_form():
    bundle = db.store.get_release(_release_id())
    context = build_context(bundle)
    serialized = json.dumps(context, ensure_ascii=False)
    assert "api_key" not in serialized
    assert "settings" not in serialized
    assert context["stats"]["total"] == len(context["changes"])


def test_floor_severity_and_trace_reads_tools():
    bundle = db.store.get_release(_release_id())
    result = run_review(bundle, FakeReviewModel(), "fake-model")
    stats = result["counts"]
    if stats["blockers"]:
        assert result["judgment"]["severity"] == "high"
    elif stats["compat"]:
        assert result["judgment"]["severity"] == "medium"
    else:
        assert result["judgment"]["severity"] == "none"
    tools = [step["tool"] for step in result["tool_trace"]]
    assert tools[0] == "release_context"
    assert "release_basis" in tools
    assert result["stop_reason"] == "finished"
    assert "复核边界" in result["memo"]["body"]


def test_clean_synthetic_bundle_stays_none():
    clean_bundle = {
        "id": "REL-CLEAN",
        "version": "v0.9.0",
        "title": "干净发版稿",
        "status": "draft",
        "revision": 1,
        "previous_version": "",
        "planned_date": "",
        "source_range": "",
        "changes": [],
        "stats": {
            "total": 0,
            "source_count": 0,
            "merged_count": 0,
            "included": 0,
            "visible": 0,
            "compat": 0,
            "needs_review": 0,
            "internal": 0,
            "blockers": 0,
            "can_confirm": True,
            "readonly": False,
        },
    }
    result = run_review(clean_bundle, FakeReviewModel(), "fake-model")
    assert result["judgment"]["severity"] == "none"
    assert result["counts"]["blockers"] == 0


def _client(tmp_path, monkeypatch):
    store = SettingsStore(tmp_path / "settings.json", default_unit="条")
    store.save_ai("https://example.com/v1", "fake-model", "sk-test-1234")
    monkeypatch.setattr(web, "settings_store", store)
    monkeypatch.setattr(web, "build_model_client", lambda config: FakeReviewModel())
    return TestClient(web.app, follow_redirects=False)


def test_web_review_flow_save_conflict_recover_and_export(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    release_id = _release_id()

    consent = client.get(f"/app/releases/{release_id}/ai-review")
    assert consent.status_code == 200
    assert "开始 AI 复核" in consent.text

    launched = client.post(f"/app/releases/{release_id}/ai-review", data={"confirm": "yes", "config_fingerprint": _fp()})
    assert launched.status_code == 303, launched.text
    review_id = launched.headers["location"].rsplit("/", 1)[-1]

    page = client.get(f"/app/reviews/{review_id}")
    assert page.status_code == 200
    assert "发版复核备忘录" in page.text

    saved = client.post(f"/app/reviews/{review_id}/memo", data={"revision": "1", "memo_body": "已核对的备忘录正文。"})
    assert saved.status_code == 200, saved.text
    assert "备忘录已保存" in saved.text

    stale = client.post(f"/app/reviews/{review_id}/memo", data={"revision": "1", "memo_body": "保留输入的冲突正文。"})
    assert stale.status_code == 409
    assert "保留输入的冲突正文。" in stale.text
    assert "第 2 版" in stale.text

    recovered = client.post(
        f"/app/reviews/{review_id}/memo", data={"revision": "2", "memo_body": "恢复后重新保存的正文。"}
    )
    assert recovered.status_code == 200

    markdown = client.get(f"/app/reviews/{review_id}.md")
    assert markdown.status_code == 200
    assert "发版复核备忘录" in markdown.text
    assert "恢复后重新保存的正文。" in markdown.text
    assert release_id in markdown.text


class ContradictingModel(FakeReviewModel):
    def judge_trace(self, context, history):
        payload = super().judge_trace(context, history)
        payload["severity"] = "low"
        payload["rationale"] = "可以直接确认发版。"
        return payload

    def explain_trace(self, context, history, judgment):
        payload = super().explain_trace(context, history, judgment)
        payload["summary"] = "可以直接确认发版。"
        return payload

    def generate_memo(self, context, history, judgment, explanation):
        payload = super().generate_memo(context, history, judgment, explanation)
        payload["body"] = "可以直接确认发版。"
        return payload


def test_blockers_override_affirmative_model_text():
    bundle = db.store.get_release(_release_id())
    result = run_review(bundle, ContradictingModel(), "fake-model")
    assert result["counts"]["blockers"] > 0
    assert result["decision"]["can_confirm"] is False
    assert result["decision"]["status"] == "conflict"
    assert result["judgment"]["rationale_conflict"] is True
    assert result["explanation"]["summary_conflict"] is True
    assert result["memo"]["memo_conflict"] is True
    assert "不可确认" in result["memo"]["body"]
    assert "模型原文" in result["memo"]["body"]


class FeedbackModel(FakeReviewModel):
    """同一份发版稿里按上一步工具的真实返回值改选动作。"""

    def plan_trace(self, context, history):
        last = history[-1]
        if last["tool"] == "release_context":
            return {"action": "pending_changes", "args": {}, "reason": "先读待复核改动"}
        if last["tool"] == "pending_changes":
            if last.get("error"):
                return {"action": "finish", "args": {}, "reason": "待复核清单读取失败，停止并请人工确认"}
            pending = last.get("result", {}).get("pending") or []
            if pending:
                return {
                    "action": "change_context",
                    "args": {"change_key": pending[0]["change_key"]},
                    "reason": "读到待复核改动，核对第一条",
                }
            return {"action": "release_basis", "args": {}, "reason": "工具返回无待复核，改看确认依据"}
        if last["tool"] == "release_basis":
            return {"action": "finish", "args": {}, "reason": "资料足够"}
        return {"action": "finish", "args": {}, "reason": "资料足够"}


def test_same_planner_branches_on_controlled_tool_result(monkeypatch):
    import release_notes.app.ai_review as review_mod

    bundle = db.store.get_release(_release_id())
    real = review_mod.execute_tool
    mode = {"value": "dirty"}

    def controlled(name, args, context):
        if name == "pending_changes":
            if mode["value"] == "error":
                raise review_mod.ReviewError("待复核清单暂时不可读")
            if mode["value"] == "clean":
                return {"pending": [], "count": 0, "summary": "没有待复核改动。"}
        return real(name, args, context)

    monkeypatch.setattr(review_mod, "execute_tool", controlled)
    model = FeedbackModel()

    dirty = run_review(bundle, model, "fake-model")
    assert dirty["tool_trace"][1]["tool"] == "pending_changes"
    assert dirty["tool_trace"][2]["tool"] == "change_context"
    assert dirty["tool_trace"][2]["args"]["change_key"] == dirty["tool_trace"][1]["result"]["pending"][0]["change_key"]

    mode["value"] = "clean"
    clean = run_review(bundle, model, "fake-model")
    assert clean["tool_trace"][1]["result"]["count"] == 0
    assert clean["tool_trace"][2]["tool"] == "release_basis"

    mode["value"] = "error"
    failed = run_review(bundle, model, "fake-model")
    assert "不可读" in failed["tool_trace"][1]["error"]
    assert failed["tool_trace"][2]["tool"] == "finish"
    assert "读取失败" in failed["tool_trace"][2]["summary"]
