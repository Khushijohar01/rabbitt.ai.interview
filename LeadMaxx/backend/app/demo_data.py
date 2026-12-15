"""Load deterministic synthetic reporting inputs through the actual import path."""

from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert

from app.db import engine
from app.import_formats import parse_upload
from app.import_service import commit_rows, workspace_lock
from app.security import Actor
from app.tables import (
    actor_daily_costs,
    agent_daily_updates,
    deal_stage_events,
    deals,
    import_runs,
    lead_identities,
    leads,
    meetings,
)

FILES = {
    "meta_ads": ("meta_ads.csv", "meta_ads_spend.csv"),
    "google_ads": ("google_ads.csv", "google_ads_spend.csv"),
    "linkedin_ads": ("linkedin_ads.csv", "linkedin_ads_spend.csv"),
    "website_forms": ("website_leads.csv", "website_forms_spend.csv"),
    "offline_events": ("offline_events.csv", "offline_spend.xlsx"),
}
SYNTHETIC_CUTOFF = datetime(2026, 12, 1, tzinfo=UTC)


def stable_id(suffix: str):
    return uuid5(NAMESPACE_URL, f"leadmaxx-demo:{suffix}")


def load_samples(folder: Path, actor: Actor, *, namespace: str = "") -> None:
    for source, paths in FILES.items():
        for filename in paths:
            data = (folder / filename).read_bytes()
            digest = sha256(data).hexdigest()
            run_id = stable_id(namespace + filename + ":" + digest)
            with engine().begin() as connection:
                workspace_lock(connection, actor.workspace_id)
                if connection.scalar(
                    sa.select(import_runs.c.id).where(import_runs.c.id == run_id)
                ):
                    continue
                rows, errors = parse_upload(
                    filename, data, source, actor.currency, actor.timezone
                )
                if errors:
                    raise ValueError(f"Synthetic fixture failed validation: {filename}")
                run = dict(id=run_id, source=source, rows=rows, errors=errors)
                connection.execute(
                    import_runs.insert().values(
                        **run,
                        workspace_id=actor.workspace_id,
                        principal_id=actor.id,
                        checksum=digest,
                        status="preview",
                        counts={},
                    )
                )
                values = commit_rows(connection, actor, run)
                connection.execute(
                    import_runs.update()
                    .where(import_runs.c.id == run_id)
                    .values(values)
                )


def load_deals(actor: Actor, *, namespace: str = "") -> None:
    with engine().begin() as connection:
        workspace_lock(connection, actor.workspace_id)
        rows = connection.execute(
            sa.select(
                leads.c.id,
                leads.c.created_at,
                leads.c.funnel_stage,
                leads.c.owner_actor_id,
                sa.func.min(lead_identities.c.external_id).label("external_id"),
            )
            .join(
                lead_identities,
                sa.and_(
                    lead_identities.c.workspace_id == leads.c.workspace_id,
                    lead_identities.c.lead_id == leads.c.id,
                ),
            )
            .where(
                leads.c.workspace_id == actor.workspace_id,
                leads.c.created_at < SYNTHETIC_CUTOFF,
            )
            .group_by(leads.c.id)
        ).mappings()
        deal_records, events = [], []
        for row in rows:
            identity = row["external_id"]
            rank = int.from_bytes(sha256(identity.encode()).digest()[:4], "big")
            if rank % 10 >= 7 or not identity.startswith(
                tuple(source + "-" for source in FILES)
            ):
                continue
            deal_id = stable_id(namespace + "deal:" + identity)
            created = row["created_at"] + timedelta(days=1 + rank % 10)
            if created >= SYNTHETIC_CUTOFF:
                continue
            closure = created + timedelta(days=4 + rank % 55)
            closed = closure < SYNTHETIC_CUTOFF and rank % 7 != 0
            win_threshold = {"TOFU": 2, "MOFU": 4, "BOFU": 6}[row["funnel_stage"]]
            stage = (
                ("WON" if (rank // 100) % 10 < win_threshold else "LOST")
                if closed
                else "OPEN"
            )
            deal_records.append(
                dict(
                    id=deal_id,
                    workspace_id=actor.workspace_id,
                    lead_id=row["id"],
                    stage=stage,
                    owner_actor_id=row["owner_actor_id"],
                    amount_minor=(65_000 + rank % 505_000) * 100,
                    currency=actor.currency,
                    created_at=created,
                    closed_at=closure if closed else None,
                )
            )
            events.append(
                dict(
                    id=stable_id(namespace + "opened:" + identity),
                    workspace_id=actor.workspace_id,
                    deal_id=deal_id,
                    event_key="opened",
                    previous_stage=None,
                    stage="OPEN",
                    occurred_at=created,
                    source="synthetic",
                )
            )
            if closed:
                events.append(
                    dict(
                        id=stable_id(namespace + "closed:" + identity),
                        workspace_id=actor.workspace_id,
                        deal_id=deal_id,
                        event_key="closed",
                        previous_stage="OPEN",
                        stage=stage,
                        occurred_at=closure,
                        source="synthetic",
                    )
                )
        for table, records in [(deals, deal_records), (deal_stage_events, events)]:
            if records:
                connection.execute(
                    insert(table)
                    .values(records)
                    .on_conflict_do_nothing(index_elements=["id"])
                )


def load_sales(actor: Actor, human_id, ai_id) -> None:
    with engine().begin() as connection:
        workspace_lock(connection, actor.workspace_id)
        known = (
            connection.execute(
                sa.select(
                    deals.c.id,
                    deals.c.lead_id,
                    deals.c.created_at,
                    deals.c.owner_actor_id,
                ).where(
                    deals.c.workspace_id == actor.workspace_id,
                    deals.c.external_crm_id.is_(None),
                )
            )
            .mappings()
            .all()
        )
        activity = []
        costs = {}
        for row in known:
            selector = row["id"].int % 7
            owner = row["owner_actor_id"] or (human_id if selector < 4 else ai_id)
            if not row["owner_actor_id"]:
                connection.execute(
                    deals.update()
                    .where(deals.c.id == row["id"])
                    .values(owner_actor_id=owner)
                )
            if selector == 0:
                continue
            event_id = stable_id(f"meeting:{row['id']}")
            occurred = row["created_at"] + timedelta(days=2)
            activity.append(
                dict(
                    id=event_id,
                    workspace_id=actor.workspace_id,
                    actor_id=owner,
                    lead_id=row["lead_id"],
                    occurred_at=occurred,
                    status="held",
                    source="synthetic",
                    external_event_id=str(event_id),
                )
            )
            if selector != 6:
                day = occurred.date()
                costs[(owner, day)] = dict(
                    workspace_id=actor.workspace_id,
                    actor_id=owner,
                    date=day,
                    amount_minor=250000 if owner == human_id else 120000,
                )
        for table, rows in [
            (meetings, activity),
            (actor_daily_costs, list(costs.values())),
        ]:
            if rows:
                connection.execute(insert(table).values(rows).on_conflict_do_nothing())
        connection.execute(
            insert(agent_daily_updates)
            .values(
                workspace_id=actor.workspace_id,
                actor_id=ai_id,
                date=SYNTHETIC_CUTOFF.date(),
                reported_at=SYNTHETIC_CUTOFF,
                status="on_track",
                source="synthetic",
                summary="Fixture update for the synthetic sales actor.",
            )
            .on_conflict_do_nothing()
        )
