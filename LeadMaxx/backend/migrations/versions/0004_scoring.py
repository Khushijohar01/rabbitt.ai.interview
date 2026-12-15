"""Create scoring configuration and feature snapshots."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0004_scoring"
down_revision = "0003_analytics"


def upgrade():
    op.create_table(
        "model_versions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("model_type", sa.Text(), nullable=False),
        sa.Column("config", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("metrics", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('ACTIVE','CANDIDATE','RETIRED')", name="ck_model_version_status"
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["leadmaxx.workspaces.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("workspace_id", "id", name="uq_model_version_workspace_id"),
        schema="leadmaxx",
    )
    op.create_table(
        "lead_score_history",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("lead_id", sa.Uuid(), nullable=False),
        sa.Column("model_version_id", sa.Uuid(), nullable=False),
        sa.Column("score", sa.Integer(), nullable=False),
        sa.Column("good", sa.Boolean(), nullable=False),
        sa.Column("factors", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "feature_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False
        ),
        sa.Column("scored_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("score BETWEEN 0 AND 100", name="ck_score_range"),
        sa.ForeignKeyConstraint(
            ["workspace_id", "lead_id"],
            ["leadmaxx.leads.workspace_id", "leadmaxx.leads.id"],
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "model_version_id"],
            ["leadmaxx.model_versions.workspace_id", "leadmaxx.model_versions.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "workspace_id",
            "lead_id",
            "model_version_id",
            "scored_at",
            name="uq_score_snapshot",
        ),
        schema="leadmaxx",
    )
    op.create_index(
        "uq_active_model_version",
        "model_versions",
        ["workspace_id", "model_type"],
        unique=True,
        schema="leadmaxx",
        postgresql_where=sa.text("status = 'ACTIVE'"),
    )
    op.create_index(
        "ix_lead_score_latest",
        "lead_score_history",
        ["workspace_id", "lead_id", "scored_at"],
        unique=False,
        schema="leadmaxx",
    )


def downgrade():
    op.drop_table("lead_score_history", schema="leadmaxx")
    op.drop_table("model_versions", schema="leadmaxx")
