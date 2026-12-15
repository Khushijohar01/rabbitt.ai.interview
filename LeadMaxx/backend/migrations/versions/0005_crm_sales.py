"""Create approvals, CRM jobs, sales costs and daily updates."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0005_crm_sales"
down_revision = "0004_scoring"


def upgrade():
    op.add_column(
        "deals",
        sa.Column("provider_updated_at", sa.DateTime(timezone=True)),
        schema="leadmaxx",
    )
    op.execute("REVOKE UPDATE, DELETE ON leadmaxx.audit_events FROM leadmaxx_app")
    op.create_table(
        "actor_daily_costs",
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.CheckConstraint("amount_minor >= 0", name="ck_actor_cost_amount"),
        sa.ForeignKeyConstraint(
            ["workspace_id", "actor_id"],
            ["leadmaxx.sales_actors.workspace_id", "leadmaxx.sales_actors.id"],
        ),
        sa.PrimaryKeyConstraint("workspace_id", "actor_id", "date"),
        schema="leadmaxx",
    )
    op.create_table(
        "agent_daily_updates",
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column(
            "reported_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "status IN ('on_track','at_risk','blocked')", name="ck_daily_update_status"
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "actor_id"],
            ["leadmaxx.sales_actors.workspace_id", "leadmaxx.sales_actors.id"],
        ),
        sa.PrimaryKeyConstraint("workspace_id", "actor_id", "date"),
        schema="leadmaxx",
    )
    op.create_table(
        "approvals",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("approved_by", sa.Uuid(), nullable=False),
        sa.Column("lead_id", sa.Uuid(), nullable=False),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("payload_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["workspace_id", "approved_by"],
            ["leadmaxx.principals.workspace_id", "leadmaxx.principals.id"],
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "lead_id"],
            ["leadmaxx.leads.workspace_id", "leadmaxx.leads.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("workspace_id", "id", name="uq_approval_workspace_id"),
        schema="leadmaxx",
    )
    op.create_table(
        "crm_contacts",
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("lead_id", sa.Uuid(), nullable=False),
        sa.Column("external_contact_id", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["workspace_id", "lead_id"],
            ["leadmaxx.leads.workspace_id", "leadmaxx.leads.id"],
        ),
        sa.PrimaryKeyConstraint("workspace_id", "lead_id"),
        sa.UniqueConstraint(
            "workspace_id", "external_contact_id", name="uq_crm_external_contact"
        ),
        schema="leadmaxx",
    )
    op.create_table(
        "meetings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("lead_id", sa.Uuid(), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("external_event_id", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "status IN ('held','scheduled','cancelled')", name="ck_meeting_status"
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "actor_id"],
            ["leadmaxx.sales_actors.workspace_id", "leadmaxx.sales_actors.id"],
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "lead_id"],
            ["leadmaxx.leads.workspace_id", "leadmaxx.leads.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "workspace_id", "source", "external_event_id", name="uq_meeting_import"
        ),
        schema="leadmaxx",
    )
    op.create_table(
        "crm_sync_jobs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("principal_id", sa.Uuid(), nullable=False),
        sa.Column("lead_id", sa.Uuid(), nullable=True),
        sa.Column("approval_id", sa.Uuid(), nullable=True),
        sa.Column("direction", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("idempotency_key", sa.Uuid(), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("result", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "next_retry_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("lease_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("lease_id", sa.Uuid(), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.CheckConstraint("direction IN ('push','pull')", name="ck_crm_direction"),
        sa.CheckConstraint(
            "status IN ('pending','running','retry','succeeded','failed')",
            name="ck_crm_status",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "approval_id"],
            ["leadmaxx.approvals.workspace_id", "leadmaxx.approvals.id"],
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "lead_id"],
            ["leadmaxx.leads.workspace_id", "leadmaxx.leads.id"],
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "principal_id"],
            ["leadmaxx.principals.workspace_id", "leadmaxx.principals.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "workspace_id", "idempotency_key", name="uq_crm_job_idempotency"
        ),
        schema="leadmaxx",
    )
    op.create_index(
        "ix_crm_job_claim",
        "crm_sync_jobs",
        ["status", "next_retry_at"],
        unique=False,
        schema="leadmaxx",
    )


def downgrade():
    op.drop_column("deals", "provider_updated_at", schema="leadmaxx")
    op.execute("GRANT UPDATE, DELETE ON leadmaxx.audit_events TO leadmaxx_app")
    op.drop_table("crm_sync_jobs", schema="leadmaxx")
    op.drop_table("meetings", schema="leadmaxx")
    op.drop_table("crm_contacts", schema="leadmaxx")
    op.drop_table("approvals", schema="leadmaxx")
    op.drop_table("agent_daily_updates", schema="leadmaxx")
    op.drop_table("actor_daily_costs", schema="leadmaxx")
