import io
import zipfile

from fastapi.testclient import TestClient

from release_notes.adapters.db import store
from release_notes.iface import web
from release_notes.iface.config import PRODUCT
from release_notes.iface.settings_store import SettingsStore


def _client():
    return TestClient(web.app)


def _release():
    release = store.current_release()
    assert release is not None
    return release


def _change(release, key):
    return next(change for change in release["changes"] if change["change_key"] == key)


def _edit_payload(change, **overrides):
    payload = {
        "title": change["title"],
        "description": change["description"],
        "category": change["category"],
        "impact": change["impact"],
        "compat": change["compat"],
        "compat_note": change["compat_note"],
        "user_text": change["user_text"],
        "maintainer_text": change["maintainer_text"],
        "status": "included",
        "base_revision": "4",
    }
    payload.update(overrides)
    return payload


def test_landing_release_list_and_workbench():
    client = _client()
    home = client.get("/")
    assert home.status_code == 200
    assert "每条改动，都能点回它从哪来" in home.text
    assert "14 条原始记录合并为 12 条改动" in home.text
    assert client.get("/app").status_code == 200
    assert "发布检查" in client.get("/app").text
    assert "C-07" in client.get("/app").text
    assert client.get("/app/releases").status_code == 200
    assert "v0.2.4" in client.get("/app/releases").text


def test_change_page_and_valid_update():
    client = _client()
    release = _release()
    change = _change(release, "C-01")
    page = client.get(f"/app/releases/{release['id']}/changes/{change['id']}")
    assert page.status_code == 200
    assert "可追溯来源" in page.text
    response = client.post(
        f"/app/releases/{release['id']}/changes/{change['id']}",
        data=_edit_payload(change, title="批量筛选后一次导出（已核对）"),
        follow_redirects=False,
    )
    assert response.status_code == 303
    updated = store.get_release(release["id"])
    assert updated["revision"] == 5
    assert _change(updated, "C-01")["title"].endswith("（已核对）")


def test_stale_update_returns_409_without_overwriting():
    client = _client()
    release = _release()
    change = _change(release, "C-01")
    client.post(
        f"/app/releases/{release['id']}/changes/{change['id']}",
        data=_edit_payload(change, title="第一次保存"),
        follow_redirects=False,
    )
    stale = client.post(
        f"/app/releases/{release['id']}/changes/{change['id']}",
        data=_edit_payload(change, title="旧页面覆盖"),
        follow_redirects=False,
    )
    assert stale.status_code == 409
    assert "没有覆盖任何已保存的数据" in stale.text
    assert store.get_release(release["id"])["revision"] == 5
    assert _change(store.get_release(release["id"]), "C-01")["title"] == "第一次保存"


def test_bad_change_form_is_400():
    client = _client()
    release = _release()
    change = _change(release, "C-01")
    response = client.post(
        f"/app/releases/{release['id']}/changes/{change['id']}",
        data=_edit_payload(change, description="", status="included"),
    )
    assert response.status_code == 400
    assert "原始说明" in response.text


def test_confirm_blocked_then_fixed_then_locked():
    client = _client()
    release = _release()
    blocked = client.post(f"/app/releases/{release['id']}/confirm", data={"base_revision": "4"})
    assert blocked.status_code == 400
    assert "发布前还有未处理项" in blocked.text
    assert "C-07" in blocked.text

    missing = _change(release, "C-07")
    fixed = client.post(
        f"/app/releases/{release['id']}/changes/{missing['id']}",
        data={
            "title": missing["title"],
            "description": "补充 Docker 安装步骤、端口映射示例和常见错误。",
            "category": "docs",
            "impact": "self_hosted",
            "compat": "none",
            "compat_note": "",
            "user_text": "Docker 安装说明补了端口映射和常见错误处理。",
            "maintainer_text": "新增 docker run 示例和端口占用排查。",
            "status": "included",
            "base_revision": "4",
        },
        follow_redirects=False,
    )
    assert fixed.status_code == 303
    confirmed = client.post(f"/app/releases/{release['id']}/confirm", data={"base_revision": "5"}, follow_redirects=False)
    assert confirmed.status_code == 303
    final = store.get_release(release["id"])
    assert final["status"] == "confirmed"
    assert final["revision"] == 6
    assert "已确认" in client.get(f"/app/releases/{release['id']}").text
    locked_change = _change(final, "C-07")
    locked = client.post(
        f"/app/releases/{release['id']}/changes/{missing['id']}",
        data={"base_revision": "6", **{k: v for k, v in _edit_payload(locked_change).items() if k != "base_revision"}},
    )
    assert locked.status_code == 409
    assert "只读" in locked.text


def test_import_sample_and_duplicate_version():
    client = _client()
    sample = dict(PRODUCT["sample"])
    sample["version"] = "v0.3.1"
    response = client.post("/app/import", data=sample, follow_redirects=False)
    assert response.status_code == 303
    location = response.headers["location"]
    assert "/app/releases/" in location
    imported = store.get_release(location.split("/app/releases/")[1].split("?")[0])
    assert imported["stats"]["total"] == 12
    duplicate = client.post("/app/import", data=sample)
    assert duplicate.status_code == 400
    assert "已存在" in duplicate.text


def test_import_upload_and_bad_csv():
    client = _client()
    sample = dict(PRODUCT["sample"])
    sample["version"] = "v0.3.2"
    sample["changes"] = ""
    upload = client.post(
        "/app/import",
        data={key: value for key, value in sample.items() if key != "changes"},
        files={"changes_file": ("sources.csv", sample["changes"].encode("utf-8"), "text/csv")},
        follow_redirects=False,
    )
    # sample["changes"] 置空后不能解析，先验证错误路径
    assert upload.status_code == 400
    assert "改动来源为空" in upload.text

    sample2 = dict(PRODUCT["sample"])
    sample2["version"] = "v0.3.3"
    good = client.post(
        "/app/import",
        data={key: value for key, value in sample2.items() if key != "changes"},
        files={"changes_file": ("sources.csv", PRODUCT["sample"]["changes"].encode("utf-8"), "text/csv")},
        follow_redirects=False,
    )
    assert good.status_code == 303


def test_import_rejects_impossible_date_and_duplicate_source():
    client = _client()
    bad_date = dict(PRODUCT["sample"])
    bad_date["version"] = "v0.3.4"
    bad_date["planned_date"] = "2026-02-30"
    response = client.post("/app/import", data=bad_date)
    assert response.status_code == 400
    assert "计划发布日期不存在" in response.text

    duplicate = dict(PRODUCT["sample"])
    duplicate["version"] = "v0.3.5"
    duplicate["changes"] = (
        "change_id,source_kind,source_id,title,description,category,impact,compat,url\n"
        "C-1,PR,#1,同一改动,说明,fix,all,none,https://example.com/1\n"
        "C-1,PR,#1,同一改动,说明,fix,all,none,https://example.com/1\n"
    )
    response = client.post("/app/import", data=duplicate)
    assert response.status_code == 400
    assert "重复来源" in response.text


def test_export_page_and_downloads_are_real():
    client = _client()
    release = _release()
    page = client.get(f"/app/releases/{release['id']}/export")
    assert page.status_code == 200
    assert "双版本导出" in page.text
    assert "user-notes.md" in page.text
    assert "SHA-256" in page.text
    pack = client.get(f"/app/releases/{release['id']}/export/release-pack.zip")
    assert pack.status_code == 200
    assert pack.headers["content-type"].startswith("application/zip")
    with zipfile.ZipFile(io.BytesIO(pack.content)) as archive:
        names = sorted(archive.namelist())
    assert names == sorted(["user-notes.md", "maintainer-notes.md", "changes.csv", "source-changes.csv", "manifest.json", "SHA256SUMS.txt"])
    user = client.get(f"/app/releases/{release['id']}/export/user.md")
    assert user.status_code == 200
    assert "升级前请确认" in user.text
    assert client.get(f"/app/releases/{release['id']}/export/manifest.json").status_code == 200


def test_legacy_entry_still_works():
    client = _client()
    old = {
        "version": "v0.1.1",
        "changes": "id,title,kind,compat,pr\nA,接口调整,interface,yes,#1\nB,修复,bug,no,#2\nA,重复,interface,yes,#3",
    }
    response = client.post("/app/run", data=old, follow_redirects=False)
    assert response.status_code == 303
    location = response.headers["location"]
    detail = client.get(location)
    assert detail.status_code == 200
    assert "2 条改动" in detail.text
    assert "1 条兼容提醒" in detail.text
    assert client.get(location + ".csv").status_code == 200
    assert client.get(location + ".md").status_code == 200
    assert client.get("/app/records").status_code == 200


def test_settings_pages_and_404_health():
    client = _client()
    assert client.get("/app/me").status_code == 200
    assert client.get("/app/settings").status_code == 200
    assert client.get("/app/settings/ai").status_code == 200
    assert client.get("/help").status_code == 200
    assert client.get("/does-not-exist").status_code == 404
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["version"] == "0.1.15"
    assert health.json()["changes"] == 12


def test_settings_save_banner_and_refresh(tmp_path, monkeypatch):
    settings = SettingsStore(tmp_path / "settings.json", secret_path=tmp_path / ".key", default_unit="条")
    monkeypatch.setattr(web, "settings_store", settings)
    client = _client()

    response = client.post("/app/settings", data={"display_name": "手机发版", "unit": "版"}, follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/app/settings?saved=1"

    saved = client.get("/app/settings?saved=1")
    assert saved.status_code == 200
    assert 'role="status"' in saved.text
    assert "设置已保存。" in saved.text
    assert 'value="手机发版"' in saved.text
    assert 'value="版"' in saved.text

    refreshed = client.get("/app/settings")
    assert refreshed.status_code == 200
    assert "设置已保存。" not in refreshed.text
    assert 'value="手机发版"' in refreshed.text
    assert 'value="版"' in refreshed.text


def test_ai_draft_can_be_applied_to_import_page(tmp_path, monkeypatch):
    class FakeModel:
        def propose_fields(self, text):
            return {"fields": {k: str(v) for k, v in PRODUCT["sample"].items()}, "missing": [], "notes": []}

        def test_connection(self):
            return None

    settings = SettingsStore(tmp_path / "settings.json", secret_path=tmp_path / ".key", default_unit="条")
    settings.save_ai("https://example.com/v1", "fake-model", "sk-test-1234")
    monkeypatch.setattr(web, "settings_store", settings)
    monkeypatch.setattr(web, "build_model_client", lambda config: FakeModel())
    client = _client()
    response = client.post("/app/assistant", data={"text": "样例原文"})
    assert response.status_code == 200
    assert "待核对" in response.text
    match = __import__("re").search(r"draft=([0-9a-f]+)", response.text)
    assert match, response.text
    filled = client.get(f"/app/import?draft={match.group(1)}")
    assert filled.status_code == 200
    assert "v0.3.0" in filled.text
    assert "C-01" in filled.text

