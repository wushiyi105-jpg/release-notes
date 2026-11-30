"""release-notes workbench

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-01
"""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "releases",
        sa.Column("id", sa.String(24), primary_key=True),
        sa.Column("version", sa.String(32), nullable=False, unique=True),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="draft"),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("previous_version", sa.String(32), nullable=False, server_default=""),
        sa.Column("planned_date", sa.String(20), nullable=False, server_default=""),
        sa.Column("source_range", sa.String(80), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_releases_version", "releases", ["version"])
    op.create_index("ix_releases_status", "releases", ["status"])

    op.create_table(
        "changes",
        sa.Column("id", sa.String(48), primary_key=True),
        sa.Column("release_id", sa.String(24), sa.ForeignKey("releases.id", ondelete="CASCADE"), nullable=False),
        sa.Column("change_key", sa.String(24), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("category", sa.String(24), nullable=False, server_default="feature"),
        sa.Column("impact", sa.String(24), nullable=False, server_default="all"),
        sa.Column("compat", sa.String(16), nullable=False, server_default="none"),
        sa.Column("compat_note", sa.Text(), nullable=False, server_default=""),
        sa.Column("user_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("maintainer_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(16), nullable=False, server_default="included"),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("release_id", "change_key", name="uq_changes_release_key"),
    )
    op.create_index("ix_changes_release_id", "changes", ["release_id"])
    op.create_index("ix_changes_change_key", "changes", ["change_key"])

    op.create_table(
        "source_refs",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("change_id", sa.String(48), sa.ForeignKey("changes.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False, server_default="PR"),
        sa.Column("source_id", sa.String(40), nullable=False),
        sa.Column("url", sa.String(400), nullable=False, server_default=""),
        sa.Column("title", sa.String(200), nullable=False, server_default=""),
        sa.Column("author", sa.String(80), nullable=False, server_default=""),
        sa.Column("source_date", sa.String(20), nullable=False, server_default=""),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_index("ix_source_refs_change_id", "source_refs", ["change_id"])

    op.create_table(
        "release_exports",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("release_id", sa.String(24), sa.ForeignKey("releases.id", ondelete="CASCADE"), nullable=False),
        sa.Column("filename", sa.String(80), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_release_exports_release_id", "release_exports", ["release_id"])

    op.create_table(
        "activity_log",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("release_id", sa.String(24), nullable=False, server_default=""),
        sa.Column("action", sa.String(40), nullable=False),
        sa.Column("detail", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_activity_log_release_id", "activity_log", ["release_id"])
    op.create_index("ix_activity_log_action", "activity_log", ["action"])

    op.create_table(
        "assistant_drafts",
        sa.Column("id", sa.String(24), primary_key=True),
        sa.Column("fields", sa.JSON(), nullable=False),
        sa.Column("result", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("assistant_drafts")
    op.drop_index("ix_activity_log_action", table_name="activity_log")
    op.drop_index("ix_activity_log_release_id", table_name="activity_log")
    op.drop_table("activity_log")
    op.drop_index("ix_release_exports_release_id", table_name="release_exports")
    op.drop_table("release_exports")
    op.drop_index("ix_source_refs_change_id", table_name="source_refs")
    op.drop_table("source_refs")
    op.drop_index("ix_changes_change_key", table_name="changes")
    op.drop_index("ix_changes_release_id", table_name="changes")
    op.drop_table("changes")
    op.drop_index("ix_releases_status", table_name="releases")
    op.drop_index("ix_releases_version", table_name="releases")
    op.drop_table("releases")
