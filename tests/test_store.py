from concurrent.futures import ThreadPoolExecutor

import pytest

from release_notes.adapters.db import StaleRevision, store
from release_notes.app.release_service import create_release, normalize_version, parse_import_fields
from release_notes.domain.release import DomainError, validate_change


def _release():
    release = store.current_release()
    assert release
    return release


def _change(release, key):
    return next(change for change in release["changes"] if change["change_key"] == key)


def _valid_payload(change, title="并发修改"):
    return validate_change({
        "title": title,
        "description": change["description"],
        "category": change["category"],
        "impact": change["impact"],
        "compat": change["compat"],
        "compat_note": change["compat_note"],
        "user_text": change["user_text"],
        "maintainer_text": change["maintainer_text"],
        "status": "included",
    })


def test_seed_counts_and_current_release():
    release = _release()
    assert release["version"] == "v0.3.0"
    assert release["stats"]["total"] == 12
    assert release["stats"]["source_count"] == 14
    assert release["stats"]["compat"] == 3
    assert release["status"] == "draft"


def test_version_and_import_validation():
    assert normalize_version("0.4.0") == "v0.4.0"
    with pytest.raises(DomainError):
        normalize_version("release")
    with pytest.raises(DomainError, match="版本标题"):
        parse_import_fields({"version": "v0.4.0", "title": ""}, "x")
    with pytest.raises(DomainError, match="发布日期"):
        parse_import_fields({"version": "v0.4.0", "title": "标题", "planned_date": "2026/12/05"}, "x")


def test_create_release_rejects_duplicate_version():
    from release_notes.adapters.db import DuplicateVersion

    with pytest.raises(DuplicateVersion):
        create_release({"version": "v0.3.0", "title": "重复"}, "change_id,source_kind,source_id,title,description,category,impact,compat,url\nC-1,PR,#1,t,d,fix,all,none,u")


def test_two_writers_with_same_revision_one_stale():
    release = _release()
    change = _change(release, "C-01")
    payload = _valid_payload(change)

    def write(title):
        try:
            return ("ok", store.update_change(release["id"], change["id"], payload | {"title": title}, 4))
        except StaleRevision as exc:
            return ("stale", exc.current)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(write, ["并发 A", "并发 B"]))
    assert sorted(status for status, _ in results) == ["ok", "stale"]
    current = store.get_release(release["id"])
    assert current["revision"] == 5
    assert _change(current, "C-01")["title"] in {"并发 A", "并发 B"}


def test_reset_seed_is_idempotent():
    first = store.seed(reset=True)
    second = store.seed(reset=True)
    assert first == second == 18
    assert len(store.list_releases()) == 2
