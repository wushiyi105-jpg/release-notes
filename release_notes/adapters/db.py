"""SQLite 适配器：发版稿、改动来源、导出记录与旧版记录。

写事务统一走 ``BEGIN IMMEDIATE`` 的独立 engine，保证 revision 校验和
写入在同一条写锁里完成；读事务使用普通 engine，不阻塞查看。
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text, create_engine, delete, event, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship, selectinload, sessionmaker

from release_notes import __version__
from release_notes.domain.release import release_stats

ROOT = Path(__file__).resolve().parents[2]
BUSINESS_TZ = timezone(timedelta(hours=8))


def _database_path() -> Path:
    raw = os.getenv("RELEASE_NOTES_DB", str(ROOT / "data" / "release-notes.db"))
    path = Path(raw)
    return path if path.is_absolute() else ROOT / path


DB_PATH = _database_path()


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _as_storage_time(value: Any) -> datetime:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    if isinstance(value, str) and value.strip():
        parsed = datetime.fromisoformat(value.strip())
        if parsed.tzinfo is not None:
            parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
        return parsed
    return utc_now().replace(tzinfo=None)


def format_time(value: datetime | None) -> str:
    if value is None:
        return ""
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(BUSINESS_TZ).strftime("%Y-%m-%d %H:%M")


class Base(DeclarativeBase):
    pass


class Release(Base):
    __tablename__ = "releases"
    id: Mapped[str] = mapped_column(String(24), primary_key=True)
    version: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(160))
    status: Mapped[str] = mapped_column(String(16), default="draft", index=True)
    revision: Mapped[int] = mapped_column(Integer, default=1)
    previous_version: Mapped[str] = mapped_column(String(32), default="")
    planned_date: Mapped[str] = mapped_column(String(20), default="")
    source_range: Mapped[str] = mapped_column(String(80), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    changes: Mapped[list["Change"]] = relationship(
        back_populates="release", cascade="all, delete-orphan", order_by="Change.sort_order"
    )


class Change(Base):
    __tablename__ = "changes"
    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    release_id: Mapped[str] = mapped_column(ForeignKey("releases.id", ondelete="CASCADE"), index=True)
    change_key: Mapped[str] = mapped_column(String(24), index=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    category: Mapped[str] = mapped_column(String(24), default="feature")
    impact: Mapped[str] = mapped_column(String(24), default="all")
    compat: Mapped[str] = mapped_column(String(16), default="none")
    compat_note: Mapped[str] = mapped_column(Text, default="")
    user_text: Mapped[str] = mapped_column(Text, default="")
    maintainer_text: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(16), default="included")
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    release: Mapped[Release] = relationship(back_populates="changes")
    refs: Mapped[list["SourceRef"]] = relationship(
        back_populates="change", cascade="all, delete-orphan", order_by="SourceRef.sort_order"
    )


class SourceRef(Base):
    __tablename__ = "source_refs"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    change_id: Mapped[str] = mapped_column(ForeignKey("changes.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(16), default="PR")
    source_id: Mapped[str] = mapped_column(String(40))
    url: Mapped[str] = mapped_column(String(400), default="")
    title: Mapped[str] = mapped_column(String(200), default="")
    author: Mapped[str] = mapped_column(String(80), default="")
    source_date: Mapped[str] = mapped_column(String(20), default="")
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    change: Mapped[Change] = relationship(back_populates="refs")


class ReleaseExport(Base):
    __tablename__ = "release_exports"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    release_id: Mapped[str] = mapped_column(ForeignKey("releases.id", ondelete="CASCADE"), index=True)
    filename: Mapped[str] = mapped_column(String(80))
    sha256: Mapped[str] = mapped_column(String(64))
    size: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


class ActivityLog(Base):
    __tablename__ = "activity_log"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    release_id: Mapped[str] = mapped_column(String(24), index=True, default="")
    action: Mapped[str] = mapped_column(String(40), index=True)
    detail: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


class AssistantDraft(Base):
    __tablename__ = "assistant_drafts"
    id: Mapped[str] = mapped_column(String(24), primary_key=True)
    fields: Mapped[dict[str, Any]] = mapped_column(JSON)
    result: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


class Record(Base):
    """v0.1.0 / v0.1.1 旧记录表。新版本只读保留，不参与新发版稿。"""

    __tablename__ = "records"
    id: Mapped[str] = mapped_column(String(24), primary_key=True)
    kind: Mapped[str] = mapped_column(String(48), index=True)
    status: Mapped[str] = mapped_column(String(16), default="ok")
    fields: Mapped[dict[str, Any]] = mapped_column(JSON)
    result: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


class StoreError(Exception):
    """存储层可展示错误。"""


class NotFound(StoreError):
    pass


class DuplicateVersion(StoreError):
    def __init__(self, version: str) -> None:
        super().__init__(f"版本 {version} 已存在")
        self.version = version


class StaleRevision(StoreError):
    def __init__(self, current: int) -> None:
        super().__init__(f"页面版本已过期；当前为 r{current}")
        self.current = current


class LockedRelease(StoreError):
    def __init__(self) -> None:
        super().__init__("已确认版本只读；请新建一个发版稿再改。")


class ReleaseBlocked(StoreError):
    def __init__(self, blockers: list[str]) -> None:
        super().__init__("发布前还有未处理项")
        self.blockers = blockers


class ReviewConflict(StoreError):
    """复核备忘录保存时乐观锁冲突；current 为库内当前 revision。"""

    def __init__(self, current: int) -> None:
        super().__init__("这份复核记录已被更新；请核对后再保存。")
        self.current = current


DB_PATH.parent.mkdir(parents=True, exist_ok=True)
engine = create_engine(f"sqlite:///{DB_PATH.as_posix()}", future=True, connect_args={"timeout": 30})
write_engine = create_engine(f"sqlite:///{DB_PATH.as_posix()}", future=True, connect_args={"timeout": 30})


@event.listens_for(write_engine, "begin")
def _begin_immediate(conn: Any) -> None:
    conn.exec_driver_sql("BEGIN IMMEDIATE")


SessionLocal = sessionmaker(bind=engine, expire_on_commit=False, class_=Session)
WriteSessionLocal = sessionmaker(bind=write_engine, expire_on_commit=False, class_=Session)


def init_db() -> None:
    Base.metadata.create_all(engine)


def _release_view(release: Release) -> dict[str, Any]:
    return {
        "id": release.id,
        "version": release.version,
        "title": release.title,
        "status": release.status,
        "revision": release.revision,
        "previous_version": release.previous_version,
        "planned_date": release.planned_date,
        "source_range": release.source_range,
        "created_at": format_time(release.created_at),
        "updated_at": format_time(release.updated_at),
        "product_version": __version__,
    }


def _change_view(change: Change) -> dict[str, Any]:
    return {
        "id": change.id,
        "change_key": change.change_key,
        "title": change.title,
        "description": change.description,
        "category": change.category,
        "impact": change.impact,
        "compat": change.compat,
        "compat_note": change.compat_note,
        "user_text": change.user_text,
        "maintainer_text": change.maintainer_text,
        "status": change.status,
        "sort_order": change.sort_order,
        "refs": [
            {
                "kind": ref.kind,
                "source_id": ref.source_id,
                "url": ref.url,
                "title": ref.title,
                "author": ref.author,
                "source_date": ref.source_date,
            }
            for ref in change.refs
        ],
    }


def _bundle(release: Release) -> dict[str, Any]:
    data = _release_view(release)
    changes = [_change_view(change) for change in release.changes]
    data["changes"] = changes
    data["stats"] = release_stats(data, changes)
    return data


class SqlStore:
    def get_release(self, release_id: str) -> dict[str, Any] | None:
        with SessionLocal() as db:
            row = db.scalar(
                select(Release)
                .where(Release.id == release_id)
                .options(selectinload(Release.changes).selectinload(Change.refs))
            )
            return _bundle(row) if row else None

    def get_change(self, release_id: str, change_id: str) -> dict[str, Any] | None:
        with SessionLocal() as db:
            row = db.scalar(
                select(Change)
                .where(Change.release_id == release_id, Change.id == change_id)
                .options(selectinload(Change.refs))
            )
            return _change_view(row) if row else None

    def current_release(self) -> dict[str, Any] | None:
        with SessionLocal() as db:
            row = db.scalar(
                select(Release)
                .where(Release.status == "draft")
                .order_by(Release.updated_at.desc(), Release.created_at.desc())
                .options(selectinload(Release.changes).selectinload(Change.refs))
            )
            if row is None:
                row = db.scalar(
                    select(Release)
                    .order_by(Release.updated_at.desc(), Release.created_at.desc())
                    .options(selectinload(Release.changes).selectinload(Change.refs))
                )
            return _bundle(row) if row else None

    def list_releases(self, limit: int = 30) -> list[dict[str, Any]]:
        with SessionLocal() as db:
            ids = list(db.scalars(
                select(Release.id).order_by(Release.updated_at.desc(), Release.created_at.desc()).limit(limit)
            ))
        result: list[dict[str, Any]] = []
        for release_id in ids:
            release = self.get_release(release_id)
            if release:
                result.append(release)
        return result

    def _require_release(self, db: Session, release_id: str) -> Release:
        row = db.scalar(
            select(Release)
            .where(Release.id == release_id)
            .options(selectinload(Release.changes).selectinload(Change.refs))
        )
        if row is None:
            raise NotFound(f"发版稿 {release_id} 不存在")
        return row

    def update_change(self, release_id: str, change_id: str, values: dict[str, Any], base_revision: int) -> int:
        with WriteSessionLocal.begin() as db:
            release = db.scalar(select(Release).where(Release.id == release_id))
            if release is None:
                raise NotFound(f"发版稿 {release_id} 不存在")
            if release.revision != base_revision:
                raise StaleRevision(release.revision)
            if release.status != "draft":
                raise LockedRelease()
            change = db.scalar(select(Change).where(Change.id == change_id, Change.release_id == release_id))
            if change is None:
                raise NotFound(f"改动 {change_id} 不存在")
            for field, value in values.items():
                setattr(change, field, value)
            change.updated_at = utc_now().replace(tzinfo=None)
            release.revision += 1
            release.updated_at = utc_now().replace(tzinfo=None)
            db.add(ActivityLog(
                id=uuid4().hex[:16],
                release_id=release_id,
                action="change.updated",
                detail=f"{change.change_key} r{release.revision}",
            ))
            db.flush()
            return release.revision

    def confirm_release(self, release_id: str, base_revision: int) -> int:
        with WriteSessionLocal.begin() as db:
            release = self._require_release(db, release_id)
            if release.revision != base_revision:
                raise StaleRevision(release.revision)
            if release.status != "draft":
                raise LockedRelease()
            changes = [_change_view(change) for change in release.changes]
            stats = release_stats(_release_view(release), changes)
            if stats["blockers"]:
                raise ReleaseBlocked(stats["blockers"])
            release.status = "confirmed"
            release.revision += 1
            release.updated_at = utc_now().replace(tzinfo=None)
            db.add(ActivityLog(
                id=uuid4().hex[:16],
                release_id=release_id,
                action="release.confirmed",
                detail=f"r{release.revision}",
            ))
            db.flush()
            return release.revision

    def create_release(self, fields: dict[str, Any], changes: list[dict[str, Any]]) -> str:
        version = str(fields.get("version", "")).strip()
        title = str(fields.get("title", "")).strip()
        if not version:
            raise StoreError("版本号不能为空")
        if not title:
            raise StoreError("版本标题不能为空")
        release_id = "REL-" + uuid4().hex[:12].upper()
        with WriteSessionLocal.begin() as db:
            if db.scalar(select(Release.id).where(Release.version == version)) is not None:
                raise DuplicateVersion(version)
            release = Release(
                id=release_id,
                version=version,
                title=title,
                status="draft",
                revision=1,
                previous_version=str(fields.get("previous_version", "")).strip(),
                planned_date=str(fields.get("planned_date", "")).strip(),
                source_range=str(fields.get("source_range", "")).strip(),
                created_at=utc_now().replace(tzinfo=None),
                updated_at=utc_now().replace(tzinfo=None),
            )
            db.add(release)
            for index, change in enumerate(changes, start=1):
                change_id = f"{release_id}-{change['change_key']}"
                row = Change(
                    id=change_id,
                    release_id=release_id,
                    change_key=change["change_key"],
                    title=change["title"],
                    description=change.get("description", ""),
                    category=change["category"],
                    impact=change["impact"],
                    compat=change["compat"],
                    compat_note=change.get("compat_note", ""),
                    user_text=change.get("user_text", ""),
                    maintainer_text=change.get("maintainer_text", ""),
                    status=change.get("status", "included"),
                    sort_order=index,
                )
                db.add(row)
                db.flush()
                for ref_index, ref in enumerate(change.get("refs", []), start=1):
                    db.add(SourceRef(
                        id=f"{change_id}-{ref_index}",
                        change_id=change_id,
                        kind=ref.get("kind", "source"),
                        source_id=ref.get("source_id", ""),
                        url=ref.get("url", ""),
                        title=ref.get("title", ""),
                        author=ref.get("author", ""),
                        source_date=ref.get("source_date", ""),
                        sort_order=ref_index,
                    ))
            db.add(ActivityLog(
                id=uuid4().hex[:16],
                release_id=release_id,
                action="release.imported",
                detail=f"{len(changes)} changes",
            ))
            db.flush()
        return release_id

    def record_export(self, release_id: str, filename: str, data: bytes) -> None:
        import hashlib

        with WriteSessionLocal.begin() as db:
            db.add(ReleaseExport(
                id=uuid4().hex[:16],
                release_id=release_id,
                filename=filename,
                sha256=hashlib.sha256(data).hexdigest(),
                size=len(data),
            ))

    def reset_business(self) -> None:
        with WriteSessionLocal.begin() as db:
            db.execute(delete(ReleaseExport))
            db.execute(delete(ActivityLog))
            db.execute(delete(SourceRef))
            db.execute(delete(Change))
            db.execute(delete(Release))
            db.execute(delete(AssistantDraft))

    def seed(self, reset: bool = True) -> int:
        if reset:
            self.reset_business()
        seed_path = ROOT / "data" / "seed.json"
        payload = json.loads(seed_path.read_text("utf-8"))
        count = 0
        with WriteSessionLocal.begin() as db:
            for item in payload.get("releases", []):
                release_id = str(item["id"])
                release = Release(
                    id=release_id,
                    version=str(item["version"]),
                    title=str(item["title"]),
                    status=str(item.get("status", "draft")),
                    revision=int(item.get("revision", 1)),
                    previous_version=str(item.get("previous_version", "")),
                    planned_date=str(item.get("planned_date", "")),
                    source_range=str(item.get("source_range", "")),
                    created_at=_as_storage_time(item.get("created_at")),
                    updated_at=_as_storage_time(item.get("updated_at")),
                )
                db.add(release)
                for change_index, change in enumerate(item.get("changes", []), start=1):
                    change_id = f"{release_id}-{change['change_key']}"
                    row = Change(
                        id=change_id,
                        release_id=release_id,
                        change_key=str(change["change_key"]),
                        title=str(change["title"]),
                        description=str(change.get("description", "")),
                        category=str(change["category"]),
                        impact=str(change["impact"]),
                        compat=str(change["compat"]),
                        compat_note=str(change.get("compat_note", "")),
                        user_text=str(change.get("user_text", "")),
                        maintainer_text=str(change.get("maintainer_text", "")),
                        status=str(change.get("status", "included")),
                        sort_order=int(change.get("sort_order", change_index)),
                        created_at=_as_storage_time(item.get("created_at")),
                        updated_at=_as_storage_time(item.get("updated_at")),
                    )
                    db.add(row)
                    db.flush()
                    for ref_index, ref in enumerate(change.get("refs", []), start=1):
                        db.add(SourceRef(
                            id=f"{change_id}-{ref_index}",
                            change_id=change_id,
                            kind=str(ref.get("kind", "PR")),
                            source_id=str(ref.get("source_id", "")),
                            url=str(ref.get("url", "")),
                            title=str(ref.get("title", "")),
                            author=str(ref.get("author", "")),
                            source_date=str(ref.get("source_date", "")),
                            sort_order=ref_index,
                        ))
                    count += 1
            db.add(ActivityLog(id=uuid4().hex[:16], release_id="", action="seed", detail=f"{count} changes"))
            db.flush()
        return count

    def seed_if_empty(self) -> int:
        with SessionLocal() as db:
            exists = db.scalar(select(Release.id).limit(1))
        return 0 if exists else self.seed(reset=False)

    def save_draft(self, draft_id: str, fields: dict[str, Any], result: dict[str, Any]) -> str:
        with WriteSessionLocal.begin() as db:
            db.add(AssistantDraft(id=draft_id, fields=fields, result=result))
        return draft_id

    def get_draft(self, draft_id: str) -> dict[str, Any] | None:
        with SessionLocal() as db:
            row = db.get(AssistantDraft, draft_id)
            if row is None:
                return None
            return {"id": row.id, "fields": row.fields, "result": row.result, "created_at": format_time(row.created_at)}

    # 旧版记录兼容：v0.1.1 的 /app/records 继续可读。
    def save_legacy(self, kind: str, status: str, fields: dict[str, Any], result: dict[str, Any], record_id: str) -> str:
        with WriteSessionLocal.begin() as db:
            db.add(Record(id=record_id, kind=kind, status=status, fields=fields, result=result))
        return record_id

    def get_legacy(self, record_id: str) -> dict[str, Any] | None:
        with SessionLocal() as db:
            row = db.get(Record, record_id)
            if row is None:
                return None
            return {
                "id": row.id,
                "kind": row.kind,
                "status": row.status,
                "fields": row.fields,
                "result": row.result,
                "created_at": format_time(row.created_at),
            }

    def list_legacy(self, limit: int = 40) -> list[dict[str, Any]]:
        with SessionLocal() as db:
            rows = db.scalars(select(Record).order_by(Record.created_at.desc()).limit(limit)).all()
            return [
                {
                    "id": row.id,
                    "status": row.status,
                    "summary": row.result.get("summary", ""),
                    "created_at": format_time(row.created_at),
                }
                for row in rows
            ]

    # AI 复核台：复核记录持久化（kind=release-review）。
    def save_review(self, result: dict[str, Any]) -> str:
        review_id = result.get("review_id") or f"RV-{uuid4().hex[:8].upper()}"
        result["review_id"] = review_id
        result["revision"] = 1
        fields = {"source_release_id": result.get("source_release_id", "")}
        with WriteSessionLocal.begin() as db:
            if db.get(Record, review_id) is not None:
                return review_id
            db.add(Record(id=review_id, kind="release-review", status="ok", fields=fields, result=result))
        return review_id

    def get_review(self, review_id: str) -> dict[str, Any] | None:
        with SessionLocal() as db:
            row = db.get(Record, review_id)
            if row is None or row.kind != "release-review":
                return None
            result = dict(row.result or {})
            result["revision"] = int(result.get("revision", 1))
            return {
                "id": row.id,
                "fields": row.fields,
                "result": result,
                "revision": result["revision"],
                "created_at": format_time(row.created_at),
                "updated_at": format_time(row.updated_at),
            }

    def update_review(
        self,
        review_id: str,
        expected_revision: int,
        memo_body: str,
        edited_at: str,
    ) -> dict[str, Any]:
        with WriteSessionLocal.begin() as db:
            row = db.get(Record, review_id)
            if row is None or row.kind != "release-review":
                raise NotFound(f"复核记录 {review_id} 不存在")
            result = dict(row.result or {})
            current = int(result.get("revision", 1))
            if int(expected_revision) != current:
                raise ReviewConflict(current)
            memo = dict(result.get("memo") or {})
            memo["body"] = memo_body
            memo["edited_at"] = edited_at
            result["memo"] = memo
            result["revision"] = current + 1
            row.result = result
            row.updated_at = utc_now()
            return {"id": row.id, "result": result, "revision": result["revision"]}


store = SqlStore()


def database_summary() -> dict[str, Any]:
    release = store.current_release()
    with SessionLocal() as db:
        releases = db.scalar(select(Release.id).limit(1))
    return {"db": str(DB_PATH), "has_release": bool(releases), "release": release}


__all__ = [
    "ActivityLog",
    "AssistantDraft",
    "Base",
    "Change",
    "DB_PATH",
    "DuplicateVersion",
    "LockedRelease",
    "NotFound",
    "Record",
    "Release",
    "ReleaseBlocked",
    "ReleaseExport",
    "SourceRef",
    "SqlStore",
    "StaleRevision",
    "StoreError",
    "database_summary",
    "engine",
    "format_time",
    "init_db",
    "store",
    "utc_now",
]
