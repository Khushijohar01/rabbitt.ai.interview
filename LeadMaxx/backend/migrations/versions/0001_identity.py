"""Create workspace, identity, and lead tables."""

import sqlalchemy as sa
from alembic import op

revision = "0001_identity"
down_revision = None


def upgrade():
    op.create_table(
        "workspaces",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("timezone", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        schema="leadmaxx",
    )
    op.create_table(
        "companies",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("normalized_domain", sa.Text(), nullable=True),
        sa.Column("industry", sa.Text(), nullable=True),
        sa.Column("size_band", sa.Text(), nullable=True),
        sa.Column("enrichment_source", sa.Text(), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["leadmaxx.workspaces.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("workspace_id", "id", name="uq_company_workspace_id"),
        sa.UniqueConstraint(
            "workspace_id", "normalized_domain", name="uq_company_workspace_domain"
        ),
        schema="leadmaxx",
    )
    op.create_table(
        "principals",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("issuer", sa.Text(), nullable=False),
        sa.Column("subject", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column("active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.CheckConstraint(
            "(kind = 'human' AND role IN ('cro', 'marketing_ops', 'sales_rep')) OR (kind = 'agent' AND role IN ('analytics_agent', 'crm_agent', 'sales_agent'))",
            name="ck_principal_kind_role",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["leadmaxx.workspaces.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("issuer", "subject", name="uq_principal_identity"),
        sa.UniqueConstraint("workspace_id", "id", name="uq_principal_workspace_id"),
        schema="leadmaxx",
    )
    op.create_table(
        "sales_actors",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("principal_id", sa.Uuid(), nullable=True),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.CheckConstraint("kind IN ('human', 'ai')", name="ck_sales_actor_kind"),
        sa.ForeignKeyConstraint(
            ["workspace_id", "principal_id"],
            ["leadmaxx.principals.workspace_id", "leadmaxx.principals.id"],
            name="fk_sales_actor_principal_workspace",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["leadmaxx.workspaces.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("principal_id", name="uq_sales_actor_principal"),
        sa.UniqueConstraint("workspace_id", "id", name="uq_sales_actor_workspace_id"),
        schema="leadmaxx",
    )
    op.create_table(
        "leads",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=True),
        sa.Column("owner_actor_id", sa.Uuid(), nullable=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("normalized_email", sa.Text(), nullable=True),
        sa.Column("normalized_phone", sa.Text(), nullable=True),
        sa.Column("job_title", sa.Text(), nullable=True),
        sa.Column("funnel_stage", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), server_default="active", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "funnel_stage IN ('TOFU', 'MOFU', 'BOFU')", name="ck_lead_funnel_stage"
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "company_id"],
            ["leadmaxx.companies.workspace_id", "leadmaxx.companies.id"],
            name="fk_lead_company_workspace",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "owner_actor_id"],
            ["leadmaxx.sales_actors.workspace_id", "leadmaxx.sales_actors.id"],
            name="fk_lead_owner_workspace",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["leadmaxx.workspaces.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("workspace_id", "id", name="uq_lead_workspace_id"),
        sa.UniqueConstraint("workspace_id", "normalized_email", name="uq_lead_email"),
        sa.UniqueConstraint("workspace_id", "normalized_phone", name="uq_lead_phone"),
        schema="leadmaxx",
    )
    op.create_index(
        "ix_lead_workspace_date",
        "leads",
        ["workspace_id", "created_at", "id"],
        unique=False,
        schema="leadmaxx",
    )
    op.create_index(
        "ix_lead_workspace_owner",
        "leads",
        ["workspace_id", "owner_actor_id"],
        unique=False,
        schema="leadmaxx",
    )


def downgrade():
    op.drop_table("leads", schema="leadmaxx")
    op.drop_table("sales_actors", schema="leadmaxx")
    op.drop_table("principals", schema="leadmaxx")
    op.drop_table("companies", schema="leadmaxx")
    op.drop_table("workspaces", schema="leadmaxx")
