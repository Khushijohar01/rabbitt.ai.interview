"""Initialize the synthetic workspace and stable local identities."""

import os
from pathlib import Path
from uuid import UUID

from sqlalchemy.dialects.postgresql import insert

from app.db import engine
from app.demo_data import load_deals, load_sales, load_samples
from app.guest_demo import demo_enabled, fixture_actor
from app.scoring import active_model, refresh_scores
from app.security import Actor
from app.tables import companies, leads, principals, sales_actors, workspaces


def demo_id(value: int) -> UUID:
    return UUID(f"2abaee19-9022-4a81-9324-{value:012d}")


def seed() -> None:
    issuer = os.environ["OIDC_ISSUER"].rstrip("/")
    workspace, other_workspace = demo_id(1), demo_id(2)
    with engine().begin() as connection:
        records = [
            (
                workspaces,
                [
                    dict(
                        id=workspace,
                        name="Northstar IT Services (demo)",
                        currency="INR",
                        timezone="Asia/Kolkata",
                    ),
                    dict(
                        id=other_workspace,
                        name="Southridge (isolation fixture)",
                        currency="INR",
                        timezone="Asia/Kolkata",
                    ),
                ],
            ),
            (
                principals,
                [
                    dict(
                        id=demo_id(10),
                        workspace_id=workspace,
                        issuer=issuer,
                        subject=str(demo_id(10)),
                        kind="human",
                        role="cro",
                    ),
                    dict(
                        id=demo_id(11),
                        workspace_id=workspace,
                        issuer=issuer,
                        subject=str(demo_id(11)),
                        kind="human",
                        role="marketing_ops",
                    ),
                    dict(
                        id=demo_id(12),
                        workspace_id=workspace,
                        issuer=issuer,
                        subject=str(demo_id(12)),
                        kind="human",
                        role="sales_rep",
                    ),
                    dict(
                        id=demo_id(13),
                        workspace_id=workspace,
                        issuer=issuer,
                        subject="service-account-leadmaxx-analytics",
                        kind="agent",
                        role="analytics_agent",
                    ),
                    dict(
                        id=demo_id(14),
                        workspace_id=workspace,
                        issuer=issuer,
                        subject="service-account-leadmaxx-crm",
                        kind="agent",
                        role="crm_agent",
                    ),
                    dict(
                        id=demo_id(15),
                        workspace_id=workspace,
                        issuer=issuer,
                        subject="service-account-leadmaxx-sales",
                        kind="agent",
                        role="sales_agent",
                    ),
                ],
            ),
            (
                sales_actors,
                [
                    dict(
                        id=demo_id(20),
                        workspace_id=workspace,
                        principal_id=demo_id(12),
                        name="Demo sales rep",
                        kind="human",
                    ),
                    dict(
                        id=demo_id(21),
                        workspace_id=workspace,
                        principal_id=demo_id(15),
                        name="Demo AI sales agent",
                        kind="ai",
                    ),
                ],
            ),
            (
                companies,
                [
                    dict(
                        id=demo_id(30),
                        workspace_id=workspace,
                        name="Kite Foundry",
                        normalized_domain="kite.example",
                        industry="Manufacturing",
                    ),
                ],
            ),
            (
                leads,
                [
                    dict(
                        id=demo_id(40),
                        workspace_id=workspace,
                        company_id=demo_id(30),
                        owner_actor_id=demo_id(20),
                        name="Demo Assigned Lead",
                        normalized_email="assigned@kite.example",
                        funnel_stage="BOFU",
                    ),
                    dict(
                        id=demo_id(41),
                        workspace_id=workspace,
                        company_id=demo_id(30),
                        owner_actor_id=None,
                        name="Demo Unassigned Lead",
                        normalized_email="unassigned@kite.example",
                        funnel_stage="TOFU",
                    ),
                    dict(
                        id=demo_id(42),
                        workspace_id=other_workspace,
                        company_id=None,
                        owner_actor_id=None,
                        name="Demo Other Workspace Lead",
                        normalized_email="isolated@southridge.example",
                        funnel_stage="MOFU",
                    ),
                ],
            ),
        ]
        for table, rows in records:
            connection.execute(
                insert(table).values(rows).on_conflict_do_nothing(index_elements=["id"])
            )

        connection.execute(
            sales_actors.update()
            .where(
                sales_actors.c.workspace_id == workspace,
                sales_actors.c.id == demo_id(21),
                sales_actors.c.principal_id.is_(None),
            )
            .values(principal_id=demo_id(15))
        )
    if os.getenv("DEMO_DATA", "false").lower() == "true":
        actor = Actor(
            id=demo_id(11),
            workspace_id=workspace,
            workspace_name="Northstar IT Services (demo)",
            currency="INR",
            timezone="Asia/Kolkata",
            kind="human",
            role="marketing_ops",
            sales_actor_id=None,
            scopes=frozenset(),
        )
        load_samples(Path(os.getenv("SAMPLE_DATA_DIR", "/app/sample-data")), actor)
        load_deals(actor)
        load_sales(actor, demo_id(20), demo_id(21))
        with engine().begin() as connection:
            refresh_scores(connection, workspace, historical=True)
    else:
        with engine().begin() as connection:
            active_model(connection, workspace)

    if demo_enabled():
        guest = fixture_actor()
        with engine().begin() as connection:
            connection.execute(
                insert(workspaces)
                .values(
                    id=guest.workspace_id,
                    name=guest.workspace_name,
                    currency=guest.currency,
                    timezone=guest.timezone,
                )
                .on_conflict_do_nothing(index_elements=["id"])
            )
            connection.execute(
                insert(principals)
                .values(
                    id=guest.id,
                    workspace_id=guest.workspace_id,
                    issuer="urn:leadmaxx:fixture-seed",
                    subject="fixture-seed",
                    kind=guest.kind,
                    role=guest.role,
                    active=False,
                )
                .on_conflict_do_nothing(index_elements=["id"])
            )
        namespace = f"{guest.workspace_id}:"
        load_samples(
            Path(os.getenv("SAMPLE_DATA_DIR", "/app/sample-data")),
            guest,
            namespace=namespace,
        )
        load_deals(guest, namespace=namespace)
        with engine().begin() as connection:
            refresh_scores(connection, guest.workspace_id, historical=True)


if __name__ == "__main__":
    seed()
