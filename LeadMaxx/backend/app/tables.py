import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from app.db import metadata

workspaces = sa.Table(
    "workspaces",
    metadata,
    sa.Column("id", sa.Uuid, primary_key=True),
    sa.Column("name", sa.Text, nullable=False),
    sa.Column("currency", sa.String(3), nullable=False),
    sa.Column("timezone", sa.Text, nullable=False),
)
principals = sa.Table(
    "principals",
    metadata,
    sa.Column("id", sa.Uuid, primary_key=True),
    sa.Column("workspace_id", sa.Uuid, sa.ForeignKey(workspaces.c.id), nullable=False),
    sa.Column("issuer", sa.Text, nullable=False),
    sa.Column("subject", sa.Text, nullable=False),
    sa.Column("kind", sa.Text, nullable=False),
    sa.Column("role", sa.Text, nullable=False),
    sa.Column("active", sa.Boolean, nullable=False, server_default=sa.true()),
    sa.UniqueConstraint("issuer", "subject", name="uq_principal_identity"),
    sa.UniqueConstraint("workspace_id", "id", name="uq_principal_workspace_id"),
    sa.CheckConstraint(
        "(kind = 'human' AND role IN ('cro', 'marketing_ops', 'sales_rep')) "
        "OR (kind = 'agent' AND role IN ('analytics_agent', 'crm_agent', 'sales_agent'))",
        name="ck_principal_kind_role",
    ),
)
sales_actors = sa.Table(
    "sales_actors",
    metadata,
    sa.Column("id", sa.Uuid, primary_key=True),
    sa.Column("workspace_id", sa.Uuid, sa.ForeignKey(workspaces.c.id), nullable=False),
    sa.Column("principal_id", sa.Uuid),
    sa.Column("kind", sa.Text, nullable=False),
    sa.Column("name", sa.Text, nullable=False),
    sa.Column("active", sa.Boolean, nullable=False, server_default=sa.true()),
    sa.ForeignKeyConstraint(
        ["workspace_id", "principal_id"],
        [principals.c.workspace_id, principals.c.id],
        name="fk_sales_actor_principal_workspace",
    ),
    sa.UniqueConstraint("workspace_id", "id", name="uq_sales_actor_workspace_id"),
    sa.UniqueConstraint("principal_id", name="uq_sales_actor_principal"),
    sa.CheckConstraint("kind IN ('human', 'ai')", name="ck_sales_actor_kind"),
)
companies = sa.Table(
    "companies",
    metadata,
    sa.Column("id", sa.Uuid, primary_key=True),
    sa.Column("workspace_id", sa.Uuid, sa.ForeignKey(workspaces.c.id), nullable=False),
    sa.Column("name", sa.Text, nullable=False),
    sa.Column("normalized_domain", sa.Text),
    sa.Column("industry", sa.Text),
    sa.Column("size_band", sa.Text),
    sa.Column("enrichment_source", sa.Text),
    sa.Column(
        "updated_at",
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
    ),
    sa.UniqueConstraint("workspace_id", "id", name="uq_company_workspace_id"),
    sa.UniqueConstraint(
        "workspace_id", "normalized_domain", name="uq_company_workspace_domain"
    ),
)
leads = sa.Table(
    "leads",
    metadata,
    sa.Column("id", sa.Uuid, primary_key=True),
    sa.Column("workspace_id", sa.Uuid, sa.ForeignKey(workspaces.c.id), nullable=False),
    sa.Column("company_id", sa.Uuid),
    sa.Column("owner_actor_id", sa.Uuid),
    sa.Column("name", sa.Text, nullable=False),
    sa.Column("normalized_email", sa.Text),
    sa.Column("normalized_phone", sa.Text),
    sa.Column("job_title", sa.Text),
    sa.Column("funnel_stage", sa.Text, nullable=False),
    sa.Column("funnel_override", sa.Boolean, nullable=False, server_default=sa.false()),
    sa.Column("status", sa.Text, nullable=False, server_default="active"),
    sa.Column(
        "created_at",
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
    ),
    sa.Column(
        "updated_at",
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
    ),
    sa.UniqueConstraint("workspace_id", "id", name="uq_lead_workspace_id"),
    sa.UniqueConstraint("workspace_id", "normalized_email", name="uq_lead_email"),
    sa.UniqueConstraint("workspace_id", "normalized_phone", name="uq_lead_phone"),
    sa.ForeignKeyConstraint(
        ["workspace_id", "company_id"],
        [companies.c.workspace_id, companies.c.id],
        name="fk_lead_company_workspace",
    ),
    sa.ForeignKeyConstraint(
        ["workspace_id", "owner_actor_id"],
        [sales_actors.c.workspace_id, sales_actors.c.id],
        name="fk_lead_owner_workspace",
    ),
    sa.CheckConstraint(
        "funnel_stage IN ('TOFU', 'MOFU', 'BOFU')", name="ck_lead_funnel_stage"
    ),
)
sa.Index("ix_lead_workspace_owner", leads.c.workspace_id, leads.c.owner_actor_id)
sa.Index("ix_lead_workspace_date", leads.c.workspace_id, leads.c.created_at, leads.c.id)

import_runs = sa.Table(
    "import_runs",
    metadata,
    sa.Column("id", sa.Uuid, primary_key=True),
    sa.Column("workspace_id", sa.Uuid, sa.ForeignKey(workspaces.c.id), nullable=False),
    sa.Column("principal_id", sa.Uuid, nullable=False),
    sa.Column("source", sa.Text, nullable=False),
    sa.Column("mode", sa.Text, nullable=False, server_default="sample"),
    sa.Column("checksum", sa.String(64), nullable=False),
    sa.Column("status", sa.Text, nullable=False),
    sa.Column("rows", JSONB, nullable=False),
    sa.Column("errors", JSONB, nullable=False),
    sa.Column("counts", JSONB, nullable=False),
    sa.Column(
        "started_at",
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
    ),
    sa.Column("finished_at", sa.DateTime(timezone=True)),
    sa.ForeignKeyConstraint(
        ["workspace_id", "principal_id"], [principals.c.workspace_id, principals.c.id]
    ),
    sa.UniqueConstraint("workspace_id", "id", name="uq_import_workspace_id"),
    sa.CheckConstraint("status IN ('preview', 'committed')", name="ck_import_status"),
)
sa.Index(
    "ix_import_workspace_started", import_runs.c.workspace_id, import_runs.c.started_at
)

campaigns = sa.Table(
    "campaigns",
    metadata,
    sa.Column("id", sa.Uuid, primary_key=True),
    sa.Column("workspace_id", sa.Uuid, sa.ForeignKey(workspaces.c.id), nullable=False),
    sa.Column("source", sa.Text, nullable=False),
    sa.Column("external_id", sa.Text, nullable=False),
    sa.Column("name", sa.Text, nullable=False),
    sa.Column("channel_type", sa.Text),
    sa.Column("target_industry", sa.Text),
    sa.UniqueConstraint("workspace_id", "id", name="uq_campaign_workspace_id"),
    sa.UniqueConstraint(
        "workspace_id", "source", "external_id", name="uq_campaign_source_id"
    ),
    sa.CheckConstraint(
        "channel_type IN ('ATL','BTL','TTL')", name="ck_campaign_channel_type"
    ),
)
campaign_spend = sa.Table(
    "campaign_spend",
    metadata,
    sa.Column("workspace_id", sa.Uuid, primary_key=True),
    sa.Column("campaign_id", sa.Uuid, primary_key=True),
    sa.Column("date", sa.Date, primary_key=True),
    sa.Column("amount_minor", sa.BigInteger, nullable=False),
    sa.Column("currency", sa.String(3), nullable=False),
    sa.Column("import_id", sa.Uuid, nullable=False),
    sa.ForeignKeyConstraint(
        ["workspace_id", "campaign_id"], [campaigns.c.workspace_id, campaigns.c.id]
    ),
    sa.ForeignKeyConstraint(
        ["workspace_id", "import_id"], [import_runs.c.workspace_id, import_runs.c.id]
    ),
    sa.CheckConstraint("amount_minor >= 0", name="ck_campaign_spend_nonnegative"),
)
lead_identities = sa.Table(
    "lead_identities",
    metadata,
    sa.Column("workspace_id", sa.Uuid, primary_key=True),
    sa.Column("source", sa.Text, primary_key=True),
    sa.Column("external_id", sa.Text, primary_key=True),
    sa.Column("lead_id", sa.Uuid, nullable=False),
    sa.ForeignKeyConstraint(
        ["workspace_id", "lead_id"], [leads.c.workspace_id, leads.c.id]
    ),
)
touchpoints = sa.Table(
    "touchpoints",
    metadata,
    sa.Column("id", sa.Uuid, primary_key=True),
    sa.Column("workspace_id", sa.Uuid, nullable=False),
    sa.Column("lead_id", sa.Uuid, nullable=False),
    sa.Column("campaign_id", sa.Uuid),
    sa.Column("source", sa.Text, nullable=False),
    sa.Column("event_key", sa.Text, nullable=False),
    sa.Column("event_type", sa.Text, nullable=False),
    sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("import_id", sa.Uuid, nullable=False),
    sa.ForeignKeyConstraint(
        ["workspace_id", "lead_id"], [leads.c.workspace_id, leads.c.id]
    ),
    sa.ForeignKeyConstraint(
        ["workspace_id", "campaign_id"], [campaigns.c.workspace_id, campaigns.c.id]
    ),
    sa.ForeignKeyConstraint(
        ["workspace_id", "import_id"], [import_runs.c.workspace_id, import_runs.c.id]
    ),
    sa.UniqueConstraint(
        "workspace_id", "source", "event_key", name="uq_touchpoint_event"
    ),
)
sa.Index(
    "ix_touch_workspace_lead_date",
    touchpoints.c.workspace_id,
    touchpoints.c.lead_id,
    touchpoints.c.occurred_at,
)
audit_events = sa.Table(
    "audit_events",
    metadata,
    sa.Column("id", sa.Uuid, primary_key=True),
    sa.Column("workspace_id", sa.Uuid, sa.ForeignKey(workspaces.c.id), nullable=False),
    sa.Column("principal_id", sa.Uuid, nullable=False),
    sa.Column("action", sa.Text, nullable=False),
    sa.Column("target", sa.Text, nullable=False),
    sa.Column("outcome", sa.Text, nullable=False),
    sa.Column("metadata", JSONB, nullable=False),
    sa.Column(
        "occurred_at",
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
    ),
    sa.ForeignKeyConstraint(
        ["workspace_id", "principal_id"], [principals.c.workspace_id, principals.c.id]
    ),
)

deals = sa.Table(
    "deals",
    metadata,
    sa.Column("id", sa.Uuid, primary_key=True),
    sa.Column("workspace_id", sa.Uuid, sa.ForeignKey(workspaces.c.id), nullable=False),
    sa.Column("lead_id", sa.Uuid, nullable=False),
    sa.Column("owner_actor_id", sa.Uuid),
    sa.Column("external_crm_id", sa.Text),
    sa.Column("provider_updated_at", sa.DateTime(timezone=True)),
    sa.Column("stage", sa.Text, nullable=False),
    sa.Column("amount_minor", sa.BigInteger, nullable=False),
    sa.Column("currency", sa.String(3), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("closed_at", sa.DateTime(timezone=True)),
    sa.ForeignKeyConstraint(
        ["workspace_id", "lead_id"], [leads.c.workspace_id, leads.c.id]
    ),
    sa.ForeignKeyConstraint(
        ["workspace_id", "owner_actor_id"],
        [sales_actors.c.workspace_id, sales_actors.c.id],
    ),
    sa.UniqueConstraint("workspace_id", "id", name="uq_deal_workspace_id"),
    sa.UniqueConstraint("workspace_id", "external_crm_id", name="uq_deal_external_crm"),
    sa.CheckConstraint("amount_minor >= 0", name="ck_deal_amount"),
    sa.CheckConstraint(
        "(stage = 'OPEN' AND closed_at IS NULL) OR "
        "(stage IN ('WON','LOST') AND closed_at IS NOT NULL AND closed_at >= created_at)",
        name="ck_deal_stage",
    ),
)
sa.Index("ix_deal_workspace_close", deals.c.workspace_id, deals.c.closed_at)
deal_stage_events = sa.Table(
    "deal_stage_events",
    metadata,
    sa.Column("id", sa.Uuid, primary_key=True),
    sa.Column("workspace_id", sa.Uuid, nullable=False),
    sa.Column("deal_id", sa.Uuid, nullable=False),
    sa.Column("event_key", sa.Text, nullable=False),
    sa.Column("previous_stage", sa.Text),
    sa.Column("stage", sa.Text, nullable=False),
    sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("source", sa.Text, nullable=False),
    sa.ForeignKeyConstraint(
        ["workspace_id", "deal_id"], [deals.c.workspace_id, deals.c.id]
    ),
    sa.UniqueConstraint(
        "workspace_id", "deal_id", "event_key", name="uq_deal_stage_event"
    ),
    sa.CheckConstraint("stage IN ('OPEN','WON','LOST')", name="ck_deal_event_stage"),
)
sa.Index(
    "ix_deal_events_as_of",
    deal_stage_events.c.workspace_id,
    deal_stage_events.c.deal_id,
    deal_stage_events.c.occurred_at,
)

model_versions = sa.Table(
    "model_versions",
    metadata,
    sa.Column("id", sa.Uuid, primary_key=True),
    sa.Column("workspace_id", sa.Uuid, sa.ForeignKey(workspaces.c.id), nullable=False),
    sa.Column("model_type", sa.Text, nullable=False),
    sa.Column("config", JSONB, nullable=False),
    sa.Column("metrics", JSONB, nullable=False),
    sa.Column("status", sa.Text, nullable=False),
    sa.Column(
        "created_at",
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
    ),
    sa.UniqueConstraint("workspace_id", "id", name="uq_model_version_workspace_id"),
    sa.CheckConstraint(
        "status IN ('ACTIVE','CANDIDATE','RETIRED')", name="ck_model_version_status"
    ),
)
sa.Index(
    "uq_active_model_version",
    model_versions.c.workspace_id,
    model_versions.c.model_type,
    unique=True,
    postgresql_where=model_versions.c.status == "ACTIVE",
)
lead_score_history = sa.Table(
    "lead_score_history",
    metadata,
    sa.Column("id", sa.Uuid, primary_key=True),
    sa.Column("workspace_id", sa.Uuid, nullable=False),
    sa.Column("lead_id", sa.Uuid, nullable=False),
    sa.Column("model_version_id", sa.Uuid, nullable=False),
    sa.Column("score", sa.Integer, nullable=False),
    sa.Column("good", sa.Boolean, nullable=False),
    sa.Column("factors", JSONB, nullable=False),
    sa.Column("feature_snapshot", JSONB, nullable=False),
    sa.Column("scored_at", sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(
        ["workspace_id", "lead_id"], [leads.c.workspace_id, leads.c.id]
    ),
    sa.ForeignKeyConstraint(
        ["workspace_id", "model_version_id"],
        [model_versions.c.workspace_id, model_versions.c.id],
    ),
    sa.UniqueConstraint(
        "workspace_id",
        "lead_id",
        "model_version_id",
        "scored_at",
        name="uq_score_snapshot",
    ),
    sa.CheckConstraint("score BETWEEN 0 AND 100", name="ck_score_range"),
)
sa.Index(
    "ix_lead_score_latest",
    lead_score_history.c.workspace_id,
    lead_score_history.c.lead_id,
    lead_score_history.c.scored_at,
)

approvals = sa.Table(
    "approvals",
    metadata,
    sa.Column("id", sa.Uuid, primary_key=True),
    sa.Column("workspace_id", sa.Uuid, nullable=False),
    sa.Column("approved_by", sa.Uuid, nullable=False),
    sa.Column("lead_id", sa.Uuid, nullable=False),
    sa.Column("action", sa.Text, nullable=False),
    sa.Column("payload_hash", sa.String(64), nullable=False),
    sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("consumed_at", sa.DateTime(timezone=True)),
    sa.ForeignKeyConstraint(
        ["workspace_id", "approved_by"], [principals.c.workspace_id, principals.c.id]
    ),
    sa.ForeignKeyConstraint(
        ["workspace_id", "lead_id"], [leads.c.workspace_id, leads.c.id]
    ),
    sa.UniqueConstraint("workspace_id", "id", name="uq_approval_workspace_id"),
)
crm_contacts = sa.Table(
    "crm_contacts",
    metadata,
    sa.Column("workspace_id", sa.Uuid, primary_key=True),
    sa.Column("lead_id", sa.Uuid, primary_key=True),
    sa.Column("external_contact_id", sa.Text, nullable=False),
    sa.ForeignKeyConstraint(
        ["workspace_id", "lead_id"], [leads.c.workspace_id, leads.c.id]
    ),
    sa.UniqueConstraint(
        "workspace_id", "external_contact_id", name="uq_crm_external_contact"
    ),
)
crm_jobs = sa.Table(
    "crm_sync_jobs",
    metadata,
    sa.Column("id", sa.Uuid, primary_key=True),
    sa.Column("workspace_id", sa.Uuid, nullable=False),
    sa.Column("principal_id", sa.Uuid, nullable=False),
    sa.Column("lead_id", sa.Uuid),
    sa.Column("approval_id", sa.Uuid),
    sa.Column("direction", sa.Text, nullable=False),
    sa.Column("status", sa.Text, nullable=False),
    sa.Column("idempotency_key", sa.Uuid, nullable=False),
    sa.Column("payload", JSONB, nullable=False),
    sa.Column("result", JSONB, nullable=False),
    sa.Column("attempts", sa.Integer, nullable=False, server_default="0"),
    sa.Column(
        "created_at",
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
    ),
    sa.Column(
        "next_retry_at",
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
    ),
    sa.Column("lease_until", sa.DateTime(timezone=True)),
    sa.Column("lease_id", sa.Uuid),
    sa.Column("last_error", sa.Text),
    sa.ForeignKeyConstraint(
        ["workspace_id", "principal_id"], [principals.c.workspace_id, principals.c.id]
    ),
    sa.ForeignKeyConstraint(
        ["workspace_id", "lead_id"], [leads.c.workspace_id, leads.c.id]
    ),
    sa.ForeignKeyConstraint(
        ["workspace_id", "approval_id"], [approvals.c.workspace_id, approvals.c.id]
    ),
    sa.UniqueConstraint(
        "workspace_id", "idempotency_key", name="uq_crm_job_idempotency"
    ),
    sa.CheckConstraint("direction IN ('push','pull')", name="ck_crm_direction"),
    sa.CheckConstraint(
        "status IN ('pending','running','retry','succeeded','failed')",
        name="ck_crm_status",
    ),
)
sa.Index("ix_crm_job_claim", crm_jobs.c.status, crm_jobs.c.next_retry_at)

meetings = sa.Table(
    "meetings",
    metadata,
    sa.Column("id", sa.Uuid, primary_key=True),
    sa.Column("workspace_id", sa.Uuid, nullable=False),
    sa.Column("actor_id", sa.Uuid, nullable=False),
    sa.Column("lead_id", sa.Uuid),
    sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("status", sa.Text, nullable=False),
    sa.Column("source", sa.Text, nullable=False),
    sa.Column("external_event_id", sa.Text, nullable=False),
    sa.ForeignKeyConstraint(
        ["workspace_id", "actor_id"], [sales_actors.c.workspace_id, sales_actors.c.id]
    ),
    sa.ForeignKeyConstraint(
        ["workspace_id", "lead_id"], [leads.c.workspace_id, leads.c.id]
    ),
    sa.UniqueConstraint(
        "workspace_id", "source", "external_event_id", name="uq_meeting_import"
    ),
    sa.CheckConstraint(
        "status IN ('held','scheduled','cancelled')", name="ck_meeting_status"
    ),
)
actor_daily_costs = sa.Table(
    "actor_daily_costs",
    metadata,
    sa.Column("workspace_id", sa.Uuid, primary_key=True),
    sa.Column("actor_id", sa.Uuid, primary_key=True),
    sa.Column("date", sa.Date, primary_key=True),
    sa.Column("amount_minor", sa.BigInteger, nullable=False),
    sa.ForeignKeyConstraint(
        ["workspace_id", "actor_id"], [sales_actors.c.workspace_id, sales_actors.c.id]
    ),
    sa.CheckConstraint("amount_minor >= 0", name="ck_actor_cost_amount"),
)
agent_daily_updates = sa.Table(
    "agent_daily_updates",
    metadata,
    sa.Column("workspace_id", sa.Uuid, primary_key=True),
    sa.Column("actor_id", sa.Uuid, primary_key=True),
    sa.Column("date", sa.Date, primary_key=True),
    sa.Column(
        "reported_at",
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
    ),
    sa.Column("status", sa.Text, nullable=False),
    sa.Column("source", sa.Text, nullable=False),
    sa.Column("summary", sa.Text, nullable=False),
    sa.ForeignKeyConstraint(
        ["workspace_id", "actor_id"], [sales_actors.c.workspace_id, sales_actors.c.id]
    ),
    sa.CheckConstraint(
        "status IN ('on_track','at_risk','blocked')", name="ck_daily_update_status"
    ),
)

learning_runs = sa.Table(
    "learning_runs",
    metadata,
    sa.Column("id", sa.Uuid, primary_key=True),
    sa.Column("workspace_id", sa.Uuid, sa.ForeignKey(workspaces.c.id), nullable=False),
    sa.Column("principal_id", sa.Uuid, nullable=False),
    sa.Column("scoring_version_id", sa.Uuid),
    sa.Column("planner_version_id", sa.Uuid),
    sa.Column("outcome_cutoff", sa.Date, nullable=False),
    sa.Column("evaluation", JSONB, nullable=False),
    sa.Column("skill_content", sa.Text, nullable=False),
    sa.Column("skill_hash", sa.String(64), nullable=False),
    sa.Column(
        "created_at",
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
    ),
    sa.ForeignKeyConstraint(
        ["workspace_id", "principal_id"], [principals.c.workspace_id, principals.c.id]
    ),
    sa.ForeignKeyConstraint(
        ["workspace_id", "scoring_version_id"],
        [model_versions.c.workspace_id, model_versions.c.id],
    ),
    sa.ForeignKeyConstraint(
        ["workspace_id", "planner_version_id"],
        [model_versions.c.workspace_id, model_versions.c.id],
    ),
)
sa.Index(
    "ix_learning_workspace_run",
    learning_runs.c.workspace_id,
    learning_runs.c.created_at,
)
