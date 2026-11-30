from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from release_notes.adapters.model_api import OpenAICompatibleClient
from release_notes.app.assistant import generate_draft
from release_notes.iface import web
from release_notes.iface.config import PRODUCT
from release_notes.iface.settings_store import SettingsStore
from release_notes.ports.model_client import ModelError


class FakeModel:
    def __init__(self, fields):
        self.fields = fields

    def propose_fields(self, text: str):
        assert text.strip()
        return {"fields": {k: str(v) for k, v in self.fields.items()}, "missing": [], "notes": []}

    def test_connection(self):
        return None


class FailingModel:
    def propose_fields(self, text: str):
        raise ModelError("timeout", "模型请求超过 20 秒")

    def test_connection(self):
        raise ModelError("http", "Key 无效或没有权限")


def test_settings_save_encrypts_key_without_calling_model(tmp_path, monkeypatch):
    store = SettingsStore(tmp_path / "settings.json", secret_path=tmp_path / ".key", default_unit="条")
    monkeypatch.setattr(web, "settings_store", store)

    def should_not_call(config):
        raise AssertionError("保存配置不应请求模型")

    monkeypatch.setattr(web, "build_model_client", should_not_call)
    client = TestClient(web.app)
    response = client.post(
        "/app/settings/ai",
        follow_redirects=False,
        data={"base_url": "https://example.com/v1", "model": "fake-model", "api_key": "sk-test-1234"},
    )
    assert response.status_code == 303
    raw = (tmp_path / "settings.json").read_text("utf-8")
    assert "sk-test-1234" not in raw
    assert store.ai_view()["key_mask"].endswith("1234")
    assert "••••1234" in client.get("/app/settings/ai").text


def test_model_failure_keeps_text_and_writes_no_draft(tmp_path, monkeypatch):
    store = SettingsStore(tmp_path / "settings.json", secret_path=tmp_path / ".key", default_unit="条")
    store.save_ai("https://example.com/v1", "fake-model", "sk-test-1234")
    monkeypatch.setattr(web, "settings_store", store)
    monkeypatch.setattr(web, "build_model_client", lambda config: FailingModel())
    client = TestClient(web.app)
    text = "这是一段不能丢的原文"
    response = client.post("/app/assistant", data={"text": text})
    assert response.status_code == 400
    assert text in response.text
    assert "模型请求超过 20 秒" in response.text


def test_unconfigured_assistant_does_not_use_local_rules(tmp_path, monkeypatch):
    store = SettingsStore(tmp_path / "settings.json", secret_path=tmp_path / ".key", default_unit="条")
    monkeypatch.setattr(web, "settings_store", store)
    client = TestClient(web.app)
    text = "没有模型也不能假装成功"
    response = client.post("/app/assistant", data={"text": text})
    assert response.status_code == 400
    assert "尚未保存完整的 Base URL" in response.text
    assert text in response.text


def test_draft_applies_to_import_form_and_can_be_saved(tmp_path, monkeypatch):
    store = SettingsStore(tmp_path / "settings.json", secret_path=tmp_path / ".key", default_unit="条")
    store.save_ai("https://example.com/v1", "fake-model", "sk-test-1234")
    monkeypatch.setattr(web, "settings_store", store)
    monkeypatch.setattr(web, "build_model_client", lambda config: FakeModel(PRODUCT["sample"]))
    client = TestClient(web.app)
    response = client.post("/app/assistant", data={"text": "样例原文"})
    assert response.status_code == 200
    assert "待核对" in response.text
    match = __import__("re").search(r"draft=([0-9a-f]+)", response.text)
    assert match, response.text
    filled = client.get(f"/app/import?draft={match.group(1)}")
    assert filled.status_code == 200
    assert str(PRODUCT["sample"]["version"]) in filled.text
    sample = dict(PRODUCT["sample"])
    sample["version"] = "v0.3.9"
    saved = client.post("/app/import", data=sample, follow_redirects=False)
    assert saved.status_code == 303


def test_generate_draft_flags_missing_and_bad_csv_header():
    class Partial:
        def propose_fields(self, text):
            return {"fields": {"version": "v0.4.0", "changes": "change_id,title\nC-1,hi"}, "missing": [{"field": "title", "reason": "原文没有"}], "notes": ["需要确认"]}

    draft = generate_draft("v0.4.0", Partial(), PRODUCT["fields"], "fake")
    assert draft["fields"]["version"] == "v0.4.0"
    assert any("缺少列" in item for item in draft["missing"])
    assert any("title" in item for item in draft["missing"])


def test_openai_client_parses_json_and_reports_http_error(monkeypatch):
    calls = []

    class Response:
        def __init__(self, status=200, payload=None):
            self.status_code = status
            self._payload = payload or {}

        def raise_for_status(self):
            if self.status_code >= 400:
                raise httpx.HTTPStatusError("bad", request=httpx.Request("POST", "https://example.com"), response=httpx.Response(self.status_code))

        def json(self):
            return self._payload

    def fake_post(*args, **kwargs):
        calls.append((args, kwargs))
        return Response(payload={"choices": [{"message": {"content": '{"fields": {"version": "v1.0.0"}, "missing": [], "notes": []}'}}]})

    monkeypatch.setattr(httpx, "post", fake_post)
    client = OpenAICompatibleClient("https://example.com/v1", "m", "k", Path("prompts/release-notes_extract.md"))
    payload = client.propose_fields("v1.0.0")
    assert payload["fields"]["version"] == "v1.0.0"
    assert calls

    def unauthorized(*args, **kwargs):
        return Response(status=401)

    monkeypatch.setattr(httpx, "post", unauthorized)
    with pytest.raises(ModelError, match="Key 无效"):
        client.propose_fields("text")
