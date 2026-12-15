"""Apply normalized imports to the canonical lead, campaign and touchpoint tables."""

from datetime import date, datetime
from hashlib import blake2b, sha256
from uuid import UUID, uuid4

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Connection

from app.security import Actor
from app.tables import (
    audit_events,
    campaign_spend,
    campaigns,
    companies,
    lead_identities,
    leads,
    touchpoints,
)

STAGE_ORDER = {"TOFU": 0, "MOFU": 1, "BOFU": 2}


class MatchConflict(ValueError):
    pass


def workspace_lock(connection: Connection, workspace: UUID) -> None:
    lock = int.from_bytes(
        blake2b(workspace.bytes, digest_size=8).digest(), "big", signed=True
    )
    connection.execute(sa.select(sa.func.pg_advisory_xact_lock(lock)))


def audit(
    connection: Connection,
    actor: Actor,
    action: str,
    target: UUID,
    metadata: dict,
    outcome: str = "accepted",
) -> None:
    connection.execute(
        audit_events.insert().values(
            id=uuid4(),
            workspace_id=actor.workspace_id,
            principal_id=actor.id,
            action=action,
            target=str(target),
            outcome=outcome,
            metadata=metadata,
        )
    )


def campaign_id(
    connection: Connection, workspace: UUID, source: str, row: dict
) -> UUID | None:
    key = row.get("external_campaign_id")
    if not key:
        return None
    values = dict(
        id=uuid4(),
        workspace_id=workspace,
        source=source,
        external_id=key,
        name=row.get("campaign_name") or key,
        channel_type=row.get("channel_type") or None,
        target_industry=row.get("target_industry") or None,
    )
    changes = {
        field: values[field]
        for field, header in {
            "name": "campaign_name",
            "channel_type": "channel_type",
            "target_industry": "target_industry",
        }.items()
        if row.get(header)
    }
    upsert = insert(campaigns).values(values)
    upsert = upsert.on_conflict_do_update(
        constraint="uq_campaign_source_id",
        set_=changes or {"external_id": key},
    )
    return connection.scalar(upsert.returning(campaigns.c.id))


def company_id(connection: Connection, workspace: UUID, row: dict) -> UUID | None:
    domain = row.get("company_domain")
    name = row.get("company_name")
    if not domain:
        return None
    values = dict(
        id=uuid4(),
        workspace_id=workspace,
        name=name or domain,
        normalized_domain=domain,
        industry=row.get("industry") or None,
        size_band=row.get("size_band") or None,
        enrichment_source="sample import",
    )
    changes = {
        field: values[field]
        for field, header in {
            "name": "company_name",
            "industry": "industry",
            "size_band": "size_band",
        }.items()
        if row.get(header)
    }
    upsert = (
        insert(companies)
        .values(values)
        .on_conflict_do_update(
            constraint="uq_company_workspace_domain",
            set_=dict(changes, updated_at=sa.func.now())
            if changes
            else {"normalized_domain": domain},
        )
    )
    return connection.scalar(upsert.returning(companies.c.id))


def import_lead(
    connection: Connection,
    workspace: UUID,
    run: UUID,
    source: str,
    row: dict,
) -> str:
    identifier, email, phone = (
        row.get("external_lead_id"),
        row.get("email"),
        row.get("phone"),
    )
    match_ids = set()
    if identifier:
        identity = connection.scalar(
            sa.select(lead_identities.c.lead_id).where(
                lead_identities.c.workspace_id == workspace,
                lead_identities.c.source == source,
                lead_identities.c.external_id == identifier,
            )
        )
        if identity:
            match_ids.add(identity)
    contact_conditions = [
        column == value
        for column, value in [
            (leads.c.normalized_email, email),
            (leads.c.normalized_phone, phone),
        ]
        if value
    ]
    if contact_conditions:
        match_ids.update(
            connection.scalars(
                sa.select(leads.c.id).where(
                    leads.c.workspace_id == workspace,
                    sa.or_(*contact_conditions),
                )
            )
        )
    if len(match_ids) > 1:
        raise MatchConflict(
            "Source identity and contact details refer to different leads"
        )
    lead_id = next(iter(match_ids), None)
    occurred_at = datetime.fromisoformat(row["occurred_at"])
    event_id = row.get("external_event_id")
    event_key = (
        "id:" + event_id
        if event_id
        else "hash:"
        + sha256(
            "\x1f".join(
                [
                    str(lead_id or identifier or email or phone),
                    row.get("external_campaign_id", ""),
                    row["occurred_at"],
                    row["event_type"],
                ]
            ).encode()
        ).hexdigest()
    )
    if event_id or lead_id:
        prior = connection.scalar(
            sa.select(touchpoints.c.lead_id).where(
                touchpoints.c.workspace_id == workspace,
                touchpoints.c.source == source,
                touchpoints.c.event_key == event_key,
            )
        )
        if prior:
            if prior != lead_id:
                raise MatchConflict("Event identity belongs to a different lead")
            return "duplicates"
    company = company_id(connection, workspace, row)
    campaign = campaign_id(connection, workspace, source, row)
    existing_id = lead_id
    if lead_id:
        previous = (
            connection.execute(
                sa.select(leads).where(
                    leads.c.id == lead_id,
                    leads.c.workspace_id == workspace,
                )
            )
            .mappings()
            .one()
        )
        newest_touch = connection.scalar(
            sa.select(sa.func.max(touchpoints.c.occurred_at)).where(
                touchpoints.c.workspace_id == workspace,
                touchpoints.c.lead_id == lead_id,
            )
        )
        newest = newest_touch is None or occurred_at >= newest_touch
        connection.execute(
            leads.update()
            .where(
                leads.c.id == lead_id,
                leads.c.workspace_id == workspace,
            )
            .values(
                company_id=(company or previous["company_id"])
                if newest
                else (previous["company_id"] or company),
                name=row["full_name"] if newest else previous["name"],
                normalized_email=(email or previous["normalized_email"])
                if newest
                else (previous["normalized_email"] or email or None),
                normalized_phone=(phone or previous["normalized_phone"])
                if newest
                else (previous["normalized_phone"] or phone or None),
                job_title=(row.get("job_title") if newest else None)
                or previous["job_title"],
                funnel_stage=(
                    previous["funnel_stage"]
                    if previous["funnel_override"]
                    else max(
                        previous["funnel_stage"],
                        row["funnel_stage"],
                        key=STAGE_ORDER.__getitem__,
                    )
                ),
                created_at=min(previous["created_at"], occurred_at),
                updated_at=sa.func.now(),
            )
        )
    else:
        lead_id = uuid4()
        connection.execute(
            leads.insert().values(
                id=lead_id,
                workspace_id=workspace,
                company_id=company,
                name=row["full_name"],
                normalized_email=email or None,
                normalized_phone=phone or None,
                funnel_stage=row["funnel_stage"],
                job_title=row.get("job_title") or None,
                created_at=occurred_at,
            )
        )
        if not event_id:
            event_key = (
                "hash:"
                + sha256(
                    "\x1f".join(
                        [
                            str(lead_id),
                            row.get("external_campaign_id", ""),
                            row["occurred_at"],
                            row["event_type"],
                        ]
                    ).encode()
                ).hexdigest()
            )
    if identifier:
        connection.execute(
            insert(lead_identities)
            .values(
                workspace_id=workspace,
                source=source,
                external_id=identifier,
                lead_id=lead_id,
            )
            .on_conflict_do_nothing()
        )
    connection.execute(
        touchpoints.insert().values(
            id=uuid4(),
            workspace_id=workspace,
            lead_id=lead_id,
            campaign_id=campaign,
            source=source,
            event_key=event_key,
            event_type=row["event_type"],
            occurred_at=occurred_at,
            import_id=run,
        )
    )
    return "updated" if existing_id else "added"


def import_spend(
    connection: Connection, workspace: UUID, run: UUID, source: str, row: dict
) -> str:
    campaign = campaign_id(connection, workspace, source, row)
    day = date.fromisoformat(row["date"])
    scope = sa.and_(
        campaign_spend.c.workspace_id == workspace,
        campaign_spend.c.campaign_id == campaign,
        campaign_spend.c.date == day,
    )
    previous = connection.scalar(sa.select(campaign_spend.c.amount_minor).where(scope))
    if previous == row["amount_minor"]:
        return "duplicates"
    values = dict(
        amount_minor=row["amount_minor"], currency=row["currency"], import_id=run
    )
    statement = insert(campaign_spend).values(
        workspace_id=workspace, campaign_id=campaign, date=day, **values
    )
    connection.execute(
        statement.on_conflict_do_update(
            index_elements=list(campaign_spend.primary_key.columns), set_=values
        )
    )
    return "added" if previous is None else "updated"


def commit_rows(connection: Connection, actor: Actor, run: dict) -> dict:
    callbacks = {"lead": import_lead, "spend": import_spend}
    counts = dict(
        added=0, updated=0, duplicates=0, conflicts=0, rejected=len(run["errors"])
    )
    errors = list(run["errors"])
    for row in run["rows"]:
        try:
            with connection.begin_nested():
                outcome = callbacks[row["kind"]](
                    connection,
                    actor.workspace_id,
                    run["id"],
                    run["source"],
                    row["data"],
                )
        except MatchConflict as error:
            counts["conflicts"] += 1
            errors.append(
                {"row": row["row"], "sheet": row["sheet"], "message": str(error)}
            )
        else:
            counts[outcome] += 1
    audit(connection, actor, "import.commit", run["id"], counts)
    return dict(
        status="committed",
        counts=counts,
        errors=errors,
        rows=[],
        finished_at=sa.func.now(),
    )
