"""Create import, audit, campaign and touchpoint tables."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0002_imports"
down_revision = "0001_identity"


def upgrade():
    op.add_column(
        "leads",
        sa.Column(
            "funnel_override", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
        schema="leadmaxx",
    )
    op.create_table(
        "campaigns",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("external_id", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("channel_type", sa.Text(), nullable=True),
        sa.Column("target_industry", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "channel_type IN ('ATL','BTL','TTL')", name="ck_campaign_channel_type"
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["leadmaxx.workspaces.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("workspace_id", "id", name="uq_campaign_workspace_id"),
        sa.UniqueConstraint(
            "workspace_id", "source", "external_id", name="uq_campaign_source_id"
        ),
        schema="leadmaxx",
    )
    op.create_table(
        "audit_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("principal_id", sa.Uuid(), nullable=False),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("target", sa.Text(), nullable=False),
        sa.Column("outcome", sa.Text(), nullable=False),
        sa.Column("metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "principal_id"],
            ["leadmaxx.principals.workspace_id", "leadmaxx.principals.id"],
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["leadmaxx.workspaces.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        schema="leadmaxx",
    )
    op.create_table(
        "import_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("principal_id", sa.Uuid(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("mode", sa.Text(), server_default="sample", nullable=False),
        sa.Column("checksum", sa.String(length=64), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("rows", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("errors", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("counts", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('preview', 'committed')", name="ck_import_status"
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "principal_id"],
            ["leadmaxx.principals.workspace_id", "leadmaxx.principals.id"],
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["leadmaxx.workspaces.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("workspace_id", "id", name="uq_import_workspace_id"),
        schema="leadmaxx",
    )
    op.create_table(
        "campaign_spend",
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("campaign_id", sa.Uuid(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("import_id", sa.Uuid(), nullable=False),
        sa.CheckConstraint("amount_minor >= 0", name="ck_campaign_spend_nonnegative"),
        sa.ForeignKeyConstraint(
            ["workspace_id", "campaign_id"],
            ["leadmaxx.campaigns.workspace_id", "leadmaxx.campaigns.id"],
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "import_id"],
            ["leadmaxx.import_runs.workspace_id", "leadmaxx.import_runs.id"],
        ),
        sa.PrimaryKeyConstraint("workspace_id", "campaign_id", "date"),
        schema="leadmaxx",
    )
    op.create_table(
        "lead_identities",
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("external_id", sa.Text(), nullable=False),
        sa.Column("lead_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["workspace_id", "lead_id"],
            ["leadmaxx.leads.workspace_id", "leadmaxx.leads.id"],
        ),
        sa.PrimaryKeyConstraint("workspace_id", "source", "external_id"),
        schema="leadmaxx",
    )
    op.create_table(
        "touchpoints",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("lead_id", sa.Uuid(), nullable=False),
        sa.Column("campaign_id", sa.Uuid(), nullable=True),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("event_key", sa.Text(), nullable=False),
        sa.Column("event_type", sa.Text(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("import_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["workspace_id", "campaign_id"],
            ["leadmaxx.campaigns.workspace_id", "leadmaxx.campaigns.id"],
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "import_id"],
            ["leadmaxx.import_runs.workspace_id", "leadmaxx.import_runs.id"],
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "lead_id"],
            ["leadmaxx.leads.workspace_id", "leadmaxx.leads.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "workspace_id", "source", "event_key", name="uq_touchpoint_event"
        ),
        schema="leadmaxx",
    )
    op.create_index(
        "ix_import_workspace_started",
        "import_runs",
        ["workspace_id", "started_at"],
        unique=False,
        schema="leadmaxx",
    )
    op.create_index(
        "ix_touch_workspace_lead_date",
        "touchpoints",
        ["workspace_id", "lead_id", "occurred_at"],
        unique=False,
        schema="leadmaxx",
    )


def downgrade():
    op.drop_column("leads", "funnel_override", schema="leadmaxx")
    op.drop_table("touchpoints", schema="leadmaxx")
    op.drop_table("lead_identities", schema="leadmaxx")
    op.drop_table("campaign_spend", schema="leadmaxx")
    op.drop_table("import_runs", schema="leadmaxx")
    op.drop_table("audit_events", schema="leadmaxx")
    op.drop_table("campaigns", schema="leadmaxx")
