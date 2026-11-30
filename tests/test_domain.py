import json

import pytest

from release_notes.domain.release import (
    DomainError,
    export_pack,
    grouped_changes,
    parse_sources,
    release_stats,
    validate_change,
)


def _seed_catalog():
    path = __import__("pathlib").Path(__file__).resolve().parents[1] / "data" / "seed.json"
    return json.loads(path.read_text("utf-8"))


def _seed_csv():
    payload = _seed_catalog()
    rows = ["change_id,source_kind,source_id,title,description,category,impact,compat,compat_note,url,author,source_date"]
    for change in payload["releases"][0]["changes"]:
        for ref in change["refs"]:
            rows.append(
                ",".join([
                    change["change_key"], ref["kind"], ref["source_id"], change["title"],
                    change.get("description", ""), change["category"], change["impact"],
                    change["compat"], change.get("compat_note", ""), ref["url"],
                    ref.get("author", ""), ref.get("source_date", ""),
                ])
            )
    return "\n".join(rows)


def test_seed_merges_sources_and_marks_missing_description():
    changes = parse_sources(_seed_csv())
    assert len(changes) == 12
    assert sum(len(change["refs"]) for change in changes) == 14
    assert sum(1 for c in changes if c["status"] == "needs_review") == 1
    assert sum(1 for c in changes if c["compat"] == "breaking") == 3
    assert next(c for c in changes if c["change_key"] == "C-07")["status"] == "needs_review"
    assert next(c for c in changes if c["change_key"] == "C-02")["title"] == "修复登录超时后的重复提示"


def test_duplicate_source_fields_must_agree():
    text = "change_id,source_kind,source_id,title,description,category,impact,compat,url\nC-1,PR,#1,t,d,fix,all,none,u\nC-1,commit,abc,t,d,feature,all,none,u"
    with pytest.raises(DomainError, match="category"):
        parse_sources(text)


def test_duplicate_source_in_same_change_is_rejected():
    text = "change_id,source_kind,source_id,title,description,category,impact,compat,url\nC-1,PR,#1,t,d,fix,all,none,u\nC-1,PR,#1,t,d,fix,all,none,u"
    with pytest.raises(DomainError, match="重复来源"):
        parse_sources(text)


def test_bad_source_date_is_rejected():
    text = "change_id,source_kind,source_id,title,description,category,impact,compat,url,source_date\nC-1,PR,#1,t,d,fix,all,none,u,2026-13-40"
    with pytest.raises(DomainError, match="来源日期"):
        parse_sources(text)


def test_missing_required_column_is_explained():
    with pytest.raises(DomainError, match="缺少列"):
        parse_sources("change_id,title\nC-1,hi")


def test_included_change_requires_description_and_compat_note():
    with pytest.raises(DomainError, match="原始说明"):
        validate_change({"title": "修复", "description": "", "category": "fix", "impact": "all", "compat": "none", "status": "included"})
    with pytest.raises(DomainError, match="兼容"):
        validate_change({"title": "移除接口", "description": "已移除", "category": "breaking", "impact": "api", "compat": "breaking", "compat_note": "", "status": "included"})


def test_stats_identify_blockers_and_grouping():
    changes = parse_sources(_seed_csv())
    release = {"status": "draft"}
    stats = release_stats(release, changes)
    assert stats["source_count"] == 14
    assert stats["merged_count"] == 2
    assert stats["needs_review"] == 1
    assert stats["can_confirm"] is False
    assert any("C-07" in item for item in stats["blockers"])
    groups = grouped_changes(changes)
    assert groups[0][0] == "breaking"
    assert all(change["category"] != "internal" for _, items in groups for change in items)


def test_export_is_deterministic_and_has_all_files():
    changes = parse_sources(_seed_csv())
    release = {"version": "v0.3.0", "title": "样例", "status": "draft", "revision": 4, "previous_version": "v0.2.4", "planned_date": "2026-12-05", "source_range": "2026-11-18..2026-12-01"}
    files, pack = export_pack(release, changes)
    assert set(files) == {"user-notes.md", "maintainer-notes.md", "changes.csv", "source-changes.csv", "manifest.json", "SHA256SUMS.txt"}
    assert "升级前请确认" in files["user-notes.md"]
    assert "维护者发版底稿" in files["maintainer-notes.md"]
    assert "仅维护者" in files["maintainer-notes.md"]
    assert "C-07" in files["maintainer-notes.md"]
    _, pack_again = export_pack(release, changes)
    assert pack == pack_again
    import io
    import zipfile

    with zipfile.ZipFile(io.BytesIO(pack)) as archive:
        assert sorted(archive.namelist()) == sorted(files)
