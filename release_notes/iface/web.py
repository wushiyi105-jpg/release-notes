"""FastAPI + Jinja 页面装配：发版台、导入、编辑、确认和导出。"""
from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from release_notes.adapters.db import (
    DuplicateVersion,
    LockedRelease,
    NotFound,
    ReleaseBlocked,
    ReviewConflict,
    StaleRevision,
    StoreError,
    init_db,
    store,
)
from release_notes.adapters.model_api import OpenAICompatibleClient
from release_notes.app import review_task
from release_notes.app.ai_review import ReviewError, review_markdown
from release_notes.app.assistant import generate_draft
from release_notes.app.release_service import (
    confirm_release,
    create_release,
    export_payload,
    sample_bundle,
    update_change,
)
from release_notes.app.service import execute as execute_legacy
from release_notes.domain.reconcile import DomainError as LegacyDomainError
from release_notes.domain.release import (
    DomainError,
    category_label,
    compat_label,
    compatibility_changes,
    grouped_changes,
    impact_label,
    sha256_text,
    source_label,
    status_label,
)
from release_notes.iface.config import PRODUCT
from release_notes.iface.settings_store import SettingsError, SettingsStore
from release_notes.ports.model_client import ModelClient, ModelError

ROOT = Path(__file__).resolve().parents[2]
SETTINGS_PATH = Path(os.getenv("RELEASE_NOTES_SETTINGS", str(ROOT / "data" / "settings.json")))
SLUG = PRODUCT.get("slug") or PRODUCT.get("repo") or "release-notes"
settings_store = SettingsStore(SETTINGS_PATH, default_unit="条")
TEMPLATES = Jinja2Templates(directory=str(ROOT / "templates"))
TEMPLATES.env.globals["config_fingerprint"] = (
    lambda: review_task.config_fingerprint(settings_store.ai_config() or {})
)
TEMPLATES.env.globals["current_destination"] = lambda: review_task.destination_label(settings_store.ai_config() or {})
TEMPLATES.env.globals["current_model"] = lambda: (settings_store.ai_config() or {}).get("model", "")
TEMPLATES.env.globals["p"] = PRODUCT
try:
    _dist_version = __import__("importlib.metadata", fromlist=["version"]).version
    PRODUCT["version"] = _dist_version(PRODUCT.get("slug") or PRODUCT["name"].lower())
except Exception:
    pass
TEMPLATES.env.filters["cat"] = category_label
TEMPLATES.env.filters["impact"] = impact_label
TEMPLATES.env.filters["compat"] = compat_label
TEMPLATES.env.filters["status"] = status_label
TEMPLATES.env.filters["sources"] = source_label

app = FastAPI(title=PRODUCT["name"])
app.mount("/static", StaticFiles(directory=str(ROOT / "static")), name="static")
init_db()


def build_model_client(config: dict[str, str]) -> ModelClient:
    return OpenAICompatibleClient(
        config["base_url"],
        config["model"],
        config["api_key"],
        ROOT / "prompts" / f"{SLUG}_extract.md",
    )


def _load_settings() -> dict[str, Any]:
    return settings_store.read()


def _draft_context(draft_id: str = "") -> tuple[dict[str, str], dict[str, Any] | None]:
    if not draft_id:
        return {}, None
    record = store.get_draft(draft_id)
    if not record:
        return {}, None
    return {str(k): str(v) for k, v in record["fields"].items()}, record


def _error(
    request: Request,
    status_code: int,
    title: str,
    message: str,
    detail: str = "",
    release: dict[str, Any] | None = None,
) -> HTMLResponse:
    return TEMPLATES.TemplateResponse(
        request,
        "error.html",
        {"title": title, "message": message, "detail": detail, "status_code": status_code, "release": release},
        status_code=status_code,
    )


def _release_or_404(request: Request, release_id: str) -> tuple[dict[str, Any] | None, HTMLResponse | None]:
    release = store.get_release(release_id)
    if release is None:
        return None, _error(request, 404, "找不到这份发版稿", "记录不存在，可能已删除或链接写错。")
    return release, None


def _form_values(form: Any) -> dict[str, str]:
    return {name: str(form.get(name, "")) for name in ("version", "title", "previous_version", "planned_date", "source_range", "changes")}


def _release_context(
    release: dict[str, Any] | None,
    saved: str = "",
    error: str = "",
    blockers: list[str] | None = None,
) -> dict[str, Any]:
    if release is None:
        return {"release": None, "saved": saved, "error": error, "blockers": blockers or []}
    return {
        "release": release,
        "saved": saved,
        "releases": store.list_releases(8),
        "groups": grouped_changes(release["changes"]),
        "compat_changes": compatibility_changes(release["changes"]),
        "error": error,
        "blockers": blockers or [],
    }


@app.get("/", response_class=HTMLResponse)
def landing(request: Request):
    release = store.current_release() or sample_bundle(PRODUCT["sample"])
    return TEMPLATES.TemplateResponse(request, "landing.html", {"release": release})


@app.get("/app", response_class=HTMLResponse)
def workbench(request: Request, saved: str = ""):
    return TEMPLATES.TemplateResponse(request, "workbench.html", _release_context(store.current_release(), saved))


@app.get("/app/releases", response_class=HTMLResponse)
def release_list(request: Request):
    return TEMPLATES.TemplateResponse(request, "release_list.html", {"releases": store.list_releases(40)})


@app.get("/app/releases/{release_id}", response_class=HTMLResponse)
def release_detail(request: Request, release_id: str, saved: str = ""):
    release, error = _release_or_404(request, release_id)
    if error:
        return error
    return TEMPLATES.TemplateResponse(request, "workbench.html", _release_context(release, saved))


@app.get("/app/import", response_class=HTMLResponse)
def import_page(request: Request, draft: str = ""):
    values, draft_record = _draft_context(draft)
    if not values:
        values = {field["name"]: "" for field in PRODUCT["fields"]}
    return TEMPLATES.TemplateResponse(
        request,
        "import.html",
        {"values": values, "draft": draft_record, "error": "", "source_text": values.get("changes", "")},
    )


@app.post("/app/import", response_class=HTMLResponse)
async def import_submit(request: Request):
    form = await request.form()
    values = _form_values(form)
    source_text = values.get("changes", "")
    upload: Any = form.get("changes_file")
    filename = getattr(upload, "filename", None) if upload is not None else None
    if upload is not None and filename and hasattr(upload, "read"):
        raw = await upload.read()
        if len(raw) > 1_000_000:
            return TEMPLATES.TemplateResponse(
                request,
                "import.html",
                {"values": values, "draft": None, "error": "CSV 文件超过 1 MB；请拆分后再导入。", "source_text": source_text},
                status_code=400,
            )
        try:
            source_text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            return TEMPLATES.TemplateResponse(
                request,
                "import.html",
                {"values": values, "draft": None, "error": "CSV 必须是 UTF-8 文本。", "source_text": source_text},
                status_code=400,
            )
        values["changes"] = source_text
    try:
        release_id = create_release(values, source_text)
    except (DomainError, DuplicateVersion, StoreError) as exc:
        return TEMPLATES.TemplateResponse(
            request,
            "import.html",
            {"values": values, "draft": None, "error": str(exc), "source_text": source_text},
            status_code=400,
        )
    return RedirectResponse(f"/app/releases/{release_id}?saved=imported", status_code=303)


@app.get("/app/releases/{release_id}/changes/{change_id}", response_class=HTMLResponse)
def change_page(request: Request, release_id: str, change_id: str, error: str = ""):
    release, release_error = _release_or_404(request, release_id)
    if release_error:
        return release_error
    change = store.get_change(release_id, change_id)
    if change is None:
        return _error(request, 404, "找不到这条改动", "改动 ID 不在当前发版稿里。", release=release)
    return TEMPLATES.TemplateResponse(
        request,
        "change_form.html",
        {"release": release, "change": change, "error": error},
    )


@app.post("/app/releases/{release_id}/changes/{change_id}", response_class=HTMLResponse)
async def change_submit(request: Request, release_id: str, change_id: str):
    form = await request.form()
    release = store.get_release(release_id)
    if release is None:
        return _error(request, 404, "找不到这份发版稿", "记录不存在。")
    try:
        base_revision = int(str(form.get("base_revision", "")))
    except ValueError:
        return _error(request, 400, "缺少版本检查", "页面没有带 base_revision，不能保存。", release=release)
    values = {
        "title": str(form.get("title", "")),
        "description": str(form.get("description", "")),
        "category": str(form.get("category", "")),
        "impact": str(form.get("impact", "")),
        "compat": str(form.get("compat", "")),
        "compat_note": str(form.get("compat_note", "")),
        "user_text": str(form.get("user_text", "")),
        "maintainer_text": str(form.get("maintainer_text", "")),
        "status": str(form.get("status", "included")),
    }
    change = store.get_change(release_id, change_id)
    if change is None:
        return _error(request, 404, "找不到这条改动", "改动 ID 不在当前发版稿里。", release=release)
    try:
        revision = update_change(release_id, change_id, values, base_revision)
    except StaleRevision as exc:
        return _error(
            request,
            409,
            "这页放久了",
            "页面版本已经过期；没有覆盖任何已保存的数据。",
            f"{exc}；请重新打开这一条，核对当前内容后再保存。",
            release=store.get_release(release_id),
        )
    except LockedRelease as exc:
        return _error(request, 409, "这份发版稿已锁定", str(exc), release=release)
    except DomainError as exc:
        return TEMPLATES.TemplateResponse(
            request,
            "change_form.html",
            {"release": release, "change": {**change, **values}, "error": str(exc)},
            status_code=400,
        )
    return RedirectResponse(f"/app/releases/{release_id}?saved=change-r{revision}", status_code=303)


@app.post("/app/releases/{release_id}/confirm", response_class=HTMLResponse)
async def confirm_submit(request: Request, release_id: str):
    form = await request.form()
    release = store.get_release(release_id)
    if release is None:
        return _error(request, 404, "找不到这份发版稿", "记录不存在。")
    try:
        base_revision = int(str(form.get("base_revision", "")))
    except ValueError:
        return _error(request, 400, "缺少版本检查", "页面没有带 base_revision，不能确认。", release=release)
    try:
        revision = confirm_release(release_id, base_revision)
    except StaleRevision as exc:
        return _error(
            request,
            409,
            "这页放久了",
            "页面版本已经过期；没有覆盖任何已保存的数据。",
            f"{exc}；请重新打开当前发版稿再确认。",
            release=store.get_release(release_id),
        )
    except ReleaseBlocked as exc:
        return TEMPLATES.TemplateResponse(
            request,
            "workbench.html",
            _release_context(store.get_release(release_id), error=str(exc), blockers=exc.blockers),
            status_code=400,
        )
    except LockedRelease as exc:
        return _error(request, 409, "这份发版稿已锁定", str(exc), release=release)
    return RedirectResponse(f"/app/releases/{release_id}?saved=confirmed-r{revision}", status_code=303)


@app.get("/app/releases/{release_id}/export", response_class=HTMLResponse)
def export_page(request: Request, release_id: str):
    release, release_error = _release_or_404(request, release_id)
    if release_error:
        return release_error
    _, files, pack = export_payload(release_id)
    hashes = {name: sha256_text(content) for name, content in files.items()}
    sizes = {name: len(content.encode("utf-8")) for name, content in files.items()}
    return TEMPLATES.TemplateResponse(
        request,
        "exports.html",
        {"release": release, "files": files, "hashes": hashes, "sizes": sizes, "pack_size": len(pack)},
    )


def _download(release_id: str, name: str, content: bytes, media_type: str) -> Response:
    store.record_export(release_id, name, content)
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@app.get("/app/releases/{release_id}/export/user.md")
def export_user(release_id: str):
    release, files, pack = export_payload(release_id)
    del release, pack
    return _download(release_id, "user-notes.md", files["user-notes.md"].encode("utf-8"), "text/markdown; charset=utf-8")


@app.get("/app/releases/{release_id}/export/maintainer.md")
def export_maintainer(release_id: str):
    release, files, pack = export_payload(release_id)
    del release, pack
    return _download(release_id, "maintainer-notes.md", files["maintainer-notes.md"].encode("utf-8"), "text/markdown; charset=utf-8")


@app.get("/app/releases/{release_id}/export/changes.csv")
def export_changes(release_id: str):
    release, files, pack = export_payload(release_id)
    del release, pack
    return _download(release_id, "changes.csv", files["changes.csv"].encode("utf-8"), "text/csv; charset=utf-8")


@app.get("/app/releases/{release_id}/export/manifest.json")
def export_manifest(release_id: str):
    release, files, pack = export_payload(release_id)
    del release, pack
    return _download(release_id, "manifest.json", files["manifest.json"].encode("utf-8"), "application/json; charset=utf-8")


@app.get("/app/releases/{release_id}/export/release-pack.zip")
def export_pack(release_id: str):
    release, files, pack = export_payload(release_id)
    del release, files
    return _download(release_id, "release-pack.zip", pack, "application/zip")


def _review_page(
    request: Request,
    *,
    review: dict[str, Any] | None = None,
    bundle: dict[str, Any] | None = None,
    ai: dict[str, Any] | None = None,
    error: str = "",
    memo_body: str = "",
    conflict: dict[str, Any] | None = None,
    saved: bool = False,
    status_code: int = 200,
):
    return TEMPLATES.TemplateResponse(
        request,
        "ai_review.html",
        {
            "ai": ai or settings_store.ai_view(),
            "review": review,
            "bundle": bundle,
            "error": error,
            "memo_body": memo_body,
            "conflict": conflict,
            "saved": saved,
        },
        status_code=status_code,
    )


def _load_review(review_id: str) -> dict[str, Any]:
    record = store.get_review(review_id)
    if record is None:
        raise NotFound("复核记录不存在")
    return record


@app.get("/app/releases/{release_id}/ai-review", response_class=HTMLResponse)
def review_consent(request: Request, release_id: str):
    bundle = store.get_release(release_id)
    if bundle is None:
        return _error(request, 404, "找不到这份发版稿", "记录不存在，可能已删除或链接写错。")
    return _review_page(request, bundle=bundle)


@app.post("/app/releases/{release_id}/ai-review", response_class=HTMLResponse)
def review_run(request: Request, release_id: str, confirm: str = Form(""), config_fingerprint: str = Form("")):
    ai = settings_store.ai_view()
    bundle = store.get_release(release_id)
    if bundle is None:
        return _error(request, 404, "找不到这份发版稿", "记录不存在。")
    if confirm != "yes":
        return _review_page(
            request, bundle=bundle, ai=ai, error="请先核对发送范围并勾选确认，再发送给模型。"
        )
    config = settings_store.ai_config()
    if config is None or config_fingerprint != review_task.config_fingerprint(config):
        return PlainTextResponse("确认页已过期；请重新打开确认页后再发送。", status_code=409)
    if config is None:
        return _review_page(
            request, bundle=bundle, ai=ai, error="尚未保存完整的 Base URL、模型名和 Key。"
        )
    try:
        state = review_task.new_task(bundle, config, f"review:{release_id}", str(bundle.get("revision", 1)))
        state, _created = review_task.create_task(state)
        state = _drive_task(state, bundle, config)
        if state["status"] != "done":
            return RedirectResponse(f"/app/review-tasks/{state['task_id']}", status_code=303)
        return RedirectResponse(f"/app/reviews/{_save_completed_review(state)}", status_code=303)
    except ModelError as exc:
        return _review_page(request, bundle=bundle, ai=ai, error=exc.message)
    except ReviewError as exc:
        return _review_page(request, bundle=bundle, ai=ai, error=str(exc))


def _drive_task(state: dict[str, Any], rec: dict[str, Any], config: dict[str, str]) -> dict[str, Any]:
    def save(st: dict[str, Any], expected: int) -> None:
        review_task.save_task(st, expected)

    state = review_task.drive(state, rec, build_model_client(config), config, save)
    if state["status"] == "done" and not state.get("review_id"):
        _save_completed_review(state)
        return state
    expected = int(state["version"])
    state["version"] = expected + 1
    review_task.save_task(state, expected)
    return state


def _save_completed_review(state: dict[str, Any]) -> str:
    if state.get("review_id"):
        return str(state["review_id"])
    review = dict(state.get("result") or {})
    review["review_id"] = f"review-{state['task_id']}"
    review_id = store.save_review(review)
    expected = int(state["version"])
    state["version"] = expected + 1
    state["review_id"] = review_id
    review_task.save_task(state, expected)
    return review_id


@app.get("/app/review-tasks/{task_id}", response_class=HTMLResponse)
def review_task_page(request: Request, task_id: str):
    state = review_task.get_task(task_id)
    if state is None:
        return PlainTextResponse("复核任务不存在", status_code=404)
    return TEMPLATES.TemplateResponse(request, "review_task.html", {"task": state})


@app.post("/app/review-tasks/{task_id}/advance")
def review_task_advance(task_id: str):
    state = review_task.get_task(task_id)
    if state is None:
        return RedirectResponse("/app/records", status_code=303)
    rec = store.get_release(str(state["run_id"]))
    config = settings_store.ai_config()
    if rec is None or config is None:
        return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)
    if state["status"] == "done":
        return RedirectResponse(f"/app/reviews/{_save_completed_review(state)}", status_code=303)
    if state["status"] in ("paused", "failed"):
        try:
            review_task.resume_task(state)
        except review_task.TaskConflict:
            pass
        state = review_task.get_task(task_id) or state
    try:
        state = _drive_task(state, rec, config)
    except review_task.TaskConflict:
        state = review_task.get_task(task_id) or state
    if state["status"] == "done":
        return RedirectResponse(f"/app/reviews/{_save_completed_review(state)}", status_code=303)
    return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)


@app.post("/app/review-tasks/{task_id}/cancel")
def review_task_cancel(task_id: str):
    state = review_task.get_task(task_id)
    if state is not None and state["status"] in ("running", "paused", "failed"):
        try:
            review_task.cancel_task(state, int(state["version"]))
        except review_task.TaskConflict:
            pass
    return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)


@app.post("/app/review-tasks/{task_id}/reconfirm")
def review_task_reconfirm(task_id: str, config_fingerprint: str = Form("")):
    state = review_task.get_task(task_id)
    if state is None:
        return RedirectResponse("/app/records", status_code=303)
    config = settings_store.ai_config()
    if config is None:
        return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)
    if state["status"] != "config_changed":
        return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)
    if config_fingerprint != review_task.config_fingerprint(config):
        return PlainTextResponse("确认页已过期；请重新打开任务页后再确认。", status_code=409)
    expected = int(state["version"])
    state["version"] = expected + 1
    state["status"] = "running"
    state["config_fingerprint"] = review_task.config_fingerprint(config)
    state["destination"] = review_task.destination_label(config)
    state["model_label"] = config["model"]
    state["deadline_at"] = (datetime.now(timezone.utc) + review_task.TASK_TTL).isoformat()
    state["last_error"] = ""
    review_task.save_task(state, expected)
    return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)


@app.post("/app/review-tasks/{task_id}/resume")
def review_task_resume(task_id: str):
    state = review_task.get_task(task_id)
    if state is not None:
        try:
            review_task.resume_task(state)
        except review_task.TaskConflict:
            pass
    return review_task_advance(task_id)


@app.get("/app/reviews/{review_id}.md")
def review_export_md(request: Request, review_id: str):
    try:
        record = _load_review(review_id)
    except NotFound:
        return PlainTextResponse("复核记录不存在", status_code=404)
    return PlainTextResponse(review_markdown(record), media_type="text/markdown; charset=utf-8")


@app.get("/app/reviews/{review_id}", response_class=HTMLResponse)
def review_result(request: Request, review_id: str, saved: int = 0):
    try:
        record = _load_review(review_id)
    except NotFound:
        return _error(request, 404, "找不到这条复核记录", "记录可能已删除。")
    return _review_page(request, review=record, saved=bool(saved))


@app.post("/app/reviews/{review_id}/memo", response_class=HTMLResponse)
def review_save_memo(
    request: Request,
    review_id: str,
    memo_body: str = Form(""),
    revision: int = Form(0),
):
    try:
        record = _load_review(review_id)
    except NotFound:
        return _error(request, 404, "找不到这条复核记录", "记录可能已删除。")
    body = memo_body.strip()
    if not body:
        return _review_page(request, review=record, error="备忘录正文为空，未保存。", memo_body=body)
    edited_at = datetime.now(timezone.utc).isoformat()
    try:
        store.update_review(review_id, revision, body, edited_at)
    except ReviewConflict as exc:
        current = getattr(exc, "current", revision)
        fresh = store.get_review(review_id)
        return _review_page(
            request,
            review=fresh,
            error="复核备忘录已被其他会话保存，请核对后以当前版本为准。",
            memo_body=body,
            conflict={"current": current, "submitted": revision},
            status_code=409,
        )
    fresh = store.get_review(review_id)
    return _review_page(request, review=fresh, saved=True)


@app.get("/app/assistant", response_class=HTMLResponse)
def assistant_page(request: Request):
    return TEMPLATES.TemplateResponse(
        request,
        "assistant.html",
        {"ai": settings_store.ai_view(), "text": "", "proposal": None, "draft_id": "", "error": ""},
    )


@app.post("/app/assistant", response_class=HTMLResponse)
def assistant_run(request: Request, text: str = Form("")):
    ai = settings_store.ai_view()
    config = settings_store.ai_config()
    if config is None:
        return TEMPLATES.TemplateResponse(
            request,
            "assistant.html",
            {"ai": ai, "text": text, "proposal": None, "draft_id": "", "error": "尚未保存完整的 Base URL、模型名和 Key；先到模型设置，或手动填写。"},
            status_code=400,
        )
    try:
        draft = generate_draft(text, build_model_client(config), PRODUCT["fields"], config["model"])
    except (ModelError, SettingsError) as exc:
        message = exc.message if isinstance(exc, ModelError) else str(exc)
        return TEMPLATES.TemplateResponse(
            request,
            "assistant.html",
            {"ai": ai, "text": text, "proposal": None, "draft_id": "", "error": message},
            status_code=400,
        )
    draft_id = uuid4().hex[:12]
    store.save_draft(draft_id, draft["fields"], draft)
    draft["draft_id"] = draft_id
    return TEMPLATES.TemplateResponse(
        request,
        "assistant.html",
        {"ai": ai, "text": text, "proposal": draft, "draft_id": draft_id, "error": ""},
    )


@app.get("/app/me", response_class=HTMLResponse)
def me(request: Request):
    return TEMPLATES.TemplateResponse(request, "me.html", {"settings": _load_settings()})


@app.get("/app/settings", response_class=HTMLResponse)
def settings_page(request: Request, saved: str = ""):
    return TEMPLATES.TemplateResponse(
        request,
        "settings.html",
        {
            "settings": _load_settings(),
            "ai": settings_store.ai_view(),
            "notice": "设置已保存。" if saved else "",
        },
    )


@app.post("/app/settings")
def save_profile(display_name: str = Form("本机用户"), unit: str = Form("条")):
    settings_store.save_profile(display_name, unit)
    return RedirectResponse("/app/settings?saved=1", status_code=303)


@app.get("/app/settings/ai", response_class=HTMLResponse)
def ai_settings_page(request: Request, saved: int = 0):
    return TEMPLATES.TemplateResponse(
        request,
        "settings_ai.html",
        {"ai": settings_store.ai_view(), "error": "", "saved": bool(saved)},
    )


@app.post("/app/settings/ai")
def save_ai(base_url: str = Form(""), model: str = Form(""), api_key: str = Form("")):
    settings_store.save_ai(base_url, model, api_key)
    return RedirectResponse("/app/settings/ai?saved=1", status_code=303)


@app.post("/app/settings/ai/test", response_class=HTMLResponse)
def test_ai(request: Request):
    config = settings_store.ai_config()
    if config is None:
        return TEMPLATES.TemplateResponse(
            request,
            "settings_ai.html",
            {"ai": settings_store.ai_view(), "error": "先保存 Base URL、模型名和 Key，再测试", "saved": False},
            status_code=400,
        )
    try:
        build_model_client(config).test_connection()
    except (ModelError, SettingsError) as exc:
        message = exc.message if isinstance(exc, ModelError) else str(exc)
        settings_store.mark_test(False, message)
        return TEMPLATES.TemplateResponse(
            request,
            "settings_ai.html",
            {"ai": settings_store.ai_view(), "error": message, "saved": False},
            status_code=400,
        )
    settings_store.mark_test(True)
    return RedirectResponse("/app/settings/ai?saved=1", status_code=303)


@app.post("/app/settings/ai/delete-key")
def delete_ai_key():
    settings_store.delete_key()
    return RedirectResponse("/app/settings/ai?saved=1", status_code=303)


@app.get("/help", response_class=HTMLResponse)
def help_page(request: Request):
    return TEMPLATES.TemplateResponse(request, "help.html", {})


@app.get("/health")
def health():
    release = store.current_release()
    return JSONResponse({
        "status": "ok",
        "version": PRODUCT["version"],
        "release": release["version"] if release else None,
        "changes": len(release["changes"]) if release else 0,
        "needs_review": release["stats"]["needs_review"] if release else 0,
    })


# 旧版入口兼容：v0.1.1 的 /app/run 与 /app/records 仍可读。
@app.get("/app/records", response_class=HTMLResponse)
def legacy_records(request: Request):
    return TEMPLATES.TemplateResponse(request, "legacy_list.html", {"records": store.list_legacy(40)})


@app.post("/app/run", response_class=HTMLResponse)
async def legacy_run(request: Request):
    form = await request.form()
    fields = {name: str(form.get(name, "")) for name in ("changes", "version")}
    try:
        data = execute_legacy(fields)
        record_id = str(data["id"])
        store.save_legacy("release-notes", str(data["status"]), data["fields"], data["result"], record_id)
    except LegacyDomainError as exc:
        return TEMPLATES.TemplateResponse(
            request,
            "legacy_index.html",
            {"values": fields, "error": str(exc)},
            status_code=400,
        )
    return RedirectResponse(f"/app/records/{record_id}", status_code=303)


@app.get("/app/records/{record_id}.md", response_class=PlainTextResponse)
def legacy_export_md(record_id: str):
    record = store.get_legacy(record_id)
    if record is None:
        return PlainTextResponse("记录不存在", status_code=404)
    return PlainTextResponse(
        _legacy_markdown(record),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{record_id}.md"'},
    )


@app.get("/app/records/{record_id}.csv", response_class=PlainTextResponse)
def legacy_export_csv(record_id: str):
    record = store.get_legacy(record_id)
    if record is None:
        return PlainTextResponse("记录不存在", status_code=404)
    content = record["result"].get("artifact", {}).get("content", "")
    if not content:
        return PlainTextResponse("记录没有 CSV 产物", status_code=404)
    return PlainTextResponse(
        content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{record_id}.csv"'},
    )


@app.get("/app/records/{record_id}", response_class=HTMLResponse)
def legacy_record(request: Request, record_id: str):
    record = store.get_legacy(record_id)
    if record is None:
        return _error(request, 404, "找不到这条旧记录", "记录可能已删除。")
    return TEMPLATES.TemplateResponse(request, "legacy_record.html", {"rec": record})


def _legacy_markdown(record: dict[str, Any]) -> str:
    result = record["result"]
    lines = [f"# {result.get('title', '发版说明')}", "", str(result.get("summary", "")), ""]
    for metric in result.get("metrics", []):
        lines.append(f"- **{metric.get('label', '')}**：{metric.get('value', '')}")
    for section in result.get("sections", []):
        lines += ["", f"## {section.get('heading', '')}"]
        if section.get("type") == "table":
            lines.append("| " + " | ".join(str(c) for c in section.get("columns", [])) + " |")
            lines.append("| " + " | ".join("---" for _ in section.get("columns", [])) + " |")
            for row in section.get("rows", []):
                lines.append("| " + " | ".join(str(v) for v in row) + " |")
        elif section.get("type") == "list":
            for item in section.get("items", []):
                lines.append(f"- {item}")
        else:
            lines.append(str(section.get("text", "")))
    return "\n".join(lines) + "\n"


@app.get("/app/legacy", response_class=HTMLResponse)
def legacy_index(request: Request):
    return TEMPLATES.TemplateResponse(
        request,
        "legacy_index.html",
        {"values": {"version": "", "changes": ""}, "error": ""},
    )


@app.exception_handler(404)
async def not_found(request: Request, _exc: Exception):
    return _error(request, 404, "找不到这一页", "链接可能写错，或对象已经删除。")



