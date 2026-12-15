"""Persist outcome evaluations and generated skills."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0006_learning"
down_revision = "0005_crm_sales"


def upgrade():
    op.create_table(
        "learning_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("principal_id", sa.Uuid(), nullable=False),
        sa.Column("scoring_version_id", sa.Uuid(), nullable=True),
        sa.Column("planner_version_id", sa.Uuid(), nullable=True),
        sa.Column("outcome_cutoff", sa.Date(), nullable=False),
        sa.Column(
            "evaluation", postgresql.JSONB(astext_type=sa.Text()), nullable=False
        ),
        sa.Column("skill_content", sa.Text(), nullable=False),
        sa.Column("skill_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "planner_version_id"],
            ["leadmaxx.model_versions.workspace_id", "leadmaxx.model_versions.id"],
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "principal_id"],
            ["leadmaxx.principals.workspace_id", "leadmaxx.principals.id"],
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "scoring_version_id"],
            ["leadmaxx.model_versions.workspace_id", "leadmaxx.model_versions.id"],
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["leadmaxx.workspaces.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        schema="leadmaxx",
    )
    op.create_index(
        "ix_learning_workspace_run",
        "learning_runs",
        ["workspace_id", "created_at"],
        unique=False,
        schema="leadmaxx",
    )


def downgrade():
    op.drop_table("learning_runs", schema="leadmaxx")
