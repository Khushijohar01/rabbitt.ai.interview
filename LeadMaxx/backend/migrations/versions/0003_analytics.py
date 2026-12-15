"""Create deal and historical stage event tables."""

import sqlalchemy as sa
from alembic import op

revision = "0003_analytics"
down_revision = "0002_imports"


def upgrade():
    op.create_table(
        "deals",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("lead_id", sa.Uuid(), nullable=False),
        sa.Column("owner_actor_id", sa.Uuid(), nullable=True),
        sa.Column("external_crm_id", sa.Text(), nullable=True),
        sa.Column("stage", sa.Text(), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "(stage = 'OPEN' AND closed_at IS NULL) OR (stage IN ('WON','LOST') AND closed_at IS NOT NULL AND closed_at >= created_at)",
            name="ck_deal_stage",
        ),
        sa.CheckConstraint("amount_minor >= 0", name="ck_deal_amount"),
        sa.ForeignKeyConstraint(
            ["workspace_id", "lead_id"],
            ["leadmaxx.leads.workspace_id", "leadmaxx.leads.id"],
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "owner_actor_id"],
            ["leadmaxx.sales_actors.workspace_id", "leadmaxx.sales_actors.id"],
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["leadmaxx.workspaces.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "workspace_id", "external_crm_id", name="uq_deal_external_crm"
        ),
        sa.UniqueConstraint("workspace_id", "id", name="uq_deal_workspace_id"),
        schema="leadmaxx",
    )
    op.create_table(
        "deal_stage_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("deal_id", sa.Uuid(), nullable=False),
        sa.Column("event_key", sa.Text(), nullable=False),
        sa.Column("previous_stage", sa.Text(), nullable=True),
        sa.Column("stage", sa.Text(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "stage IN ('OPEN','WON','LOST')", name="ck_deal_event_stage"
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "deal_id"],
            ["leadmaxx.deals.workspace_id", "leadmaxx.deals.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "workspace_id", "deal_id", "event_key", name="uq_deal_stage_event"
        ),
        schema="leadmaxx",
    )
    op.create_index(
        "ix_deal_workspace_close",
        "deals",
        ["workspace_id", "closed_at"],
        unique=False,
        schema="leadmaxx",
    )
    op.create_index(
        "ix_deal_events_as_of",
        "deal_stage_events",
        ["workspace_id", "deal_id", "occurred_at"],
        unique=False,
        schema="leadmaxx",
    )


def downgrade():
    op.drop_table("deal_stage_events", schema="leadmaxx")
    op.drop_table("deals", schema="leadmaxx")
