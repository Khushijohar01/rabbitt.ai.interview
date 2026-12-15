"""Approval-bound CRM jobs with persisted idempotency and leases."""

import json
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

import sqlalchemy as sa
from fastapi import HTTPException
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Connection

from app.db import engine
from app.hubspot import HubSpot, ProviderError, RemoteDeal
from app.import_service import audit, workspace_lock
from app.security import Actor, check_permission, lead_scope
from app.tables import (
    approvals,
    audit_events,
    crm_contacts,
    crm_jobs,
    deal_stage_events,
    deals,
    lead_score_history,
    leads,
    workspaces,
)

JOB_FIELDS = (
    "id",
    "lead_id",
    "direction",
    "status",
    "attempts",
    "result",
    "last_error",
    "next_retry_at",
    "created_at",
)
MAX_ATTEMPTS = 5


def payload_hash(payload: dict) -> str:
    return sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def approved_payload(connection: Connection, actor: Actor, lead_id: UUID) -> dict:
    lead = (
        connection.execute(
            sa.select(leads).where(
                lead_scope(actor),
                leads.c.id == lead_id,
            )
        )
        .mappings()
        .one_or_none()
    )
    if lead is None:
        raise HTTPException(404, "Lead not found")
    score = (
        connection.execute(
            sa.select(lead_score_history)
            .where(
                lead_score_history.c.workspace_id == actor.workspace_id,
                lead_score_history.c.lead_id == lead_id,
            )
            .order_by(lead_score_history.c.scored_at.desc(), lead_score_history.c.id)
            .limit(1)
        )
        .mappings()
        .one_or_none()
    )
    if score is None or not score["good"] or not lead["normalized_email"]:
        raise HTTPException(
            409, "CRM push requires a qualified lead with an email address"
        )
    return {
        "lead_id": str(lead_id),
        "contact_key": f"{actor.workspace_id}:{lead_id}",
        "name": lead["name"],
        "email": lead["normalized_email"],
        "score": score["score"],
        "reasons": [
            f"{key}: {value}" for key, value in sorted(score["factors"].items())
        ],
        "version": str(score["model_version_id"]),
    }


def create_approval(actor: Actor, lead_id: UUID) -> dict:
    check_permission(actor, "approvals:write", "human")
    approval_id = uuid4()
    expires = datetime.now(UTC) + timedelta(minutes=15)
    with engine().begin() as connection:
        workspace_lock(connection, actor.workspace_id)
        payload = approved_payload(connection, actor, lead_id)
        connection.execute(
            approvals.insert().values(
                id=approval_id,
                workspace_id=actor.workspace_id,
                approved_by=actor.id,
                lead_id=lead_id,
                action="crm.push",
                payload_hash=payload_hash(payload),
                expires_at=expires,
            )
        )
        audit(
            connection,
            actor,
            "approval.create",
            approval_id,
            {"action": "crm.push", "lead_id": str(lead_id)},
        )
    return {
        "id": approval_id,
        "lead_id": lead_id,
        "action": "crm.push",
        "expires_at": expires,
    }


def public_job(row) -> dict:
    return {key: row[key] for key in JOB_FIELDS}


def existing_job(connection: Connection, actor: Actor, key: UUID):
    return (
        connection.execute(
            sa.select(crm_jobs).where(
                crm_jobs.c.workspace_id == actor.workspace_id,
                crm_jobs.c.idempotency_key == key,
            )
        )
        .mappings()
        .one_or_none()
    )


def ensure_provider() -> None:
    try:
        HubSpot.configured()
    except ProviderError as error:
        raise HTTPException(503, str(error)) from None


def enqueue_push(actor: Actor, lead_id: UUID, approval_id: UUID, key: UUID) -> dict:
    check_permission(actor, "crm:write")
    with engine().begin() as connection:
        workspace_lock(connection, actor.workspace_id)
        duplicate = existing_job(connection, actor, key)
        if duplicate:
            if (
                duplicate["principal_id"],
                duplicate["lead_id"],
                duplicate["approval_id"],
            ) != (actor.id, lead_id, approval_id):
                raise HTTPException(
                    409, "Idempotency key already belongs to a different request"
                )
            return public_job(duplicate)
        payload = approved_payload(connection, actor, lead_id)
        approval = (
            connection.execute(
                sa.select(approvals)
                .where(
                    approvals.c.workspace_id == actor.workspace_id,
                    approvals.c.id == approval_id,
                )
                .with_for_update()
            )
            .mappings()
            .one_or_none()
        )
        now = datetime.now(UTC)
        if (
            approval is None
            or approval["lead_id"] != lead_id
            or approval["action"] != "crm.push"
            or approval["consumed_at"] is not None
            or approval["expires_at"] <= now
            or approval["payload_hash"] != payload_hash(payload)
        ):
            raise HTTPException(
                403, "A current human approval for the exact lead payload is required"
            )
        ensure_provider()
        row = (
            connection.execute(
                crm_jobs.insert()
                .values(
                    id=uuid4(),
                    workspace_id=actor.workspace_id,
                    principal_id=actor.id,
                    lead_id=lead_id,
                    approval_id=approval_id,
                    direction="push",
                    status="pending",
                    idempotency_key=key,
                    payload=payload,
                    result={},
                )
                .returning(crm_jobs)
            )
            .mappings()
            .one()
        )
        connection.execute(
            approvals.update()
            .where(approvals.c.id == approval_id)
            .values(consumed_at=now)
        )
        audit(
            connection, actor, "crm.enqueue_push", row["id"], {"lead_id": str(lead_id)}
        )
        return public_job(row)


def enqueue_pull(actor: Actor, key: UUID, after: str | None) -> dict:
    check_permission(actor, "crm:sync", "human")
    with engine().begin() as connection:
        workspace_lock(connection, actor.workspace_id)
        duplicate = existing_job(connection, actor, key)
        if duplicate:
            if (
                duplicate["principal_id"] != actor.id
                or duplicate["direction"] != "pull"
            ):
                raise HTTPException(
                    409, "Idempotency key already belongs to a different request"
                )
            return public_job(duplicate)
        ensure_provider()
        row = (
            connection.execute(
                crm_jobs.insert()
                .values(
                    id=uuid4(),
                    workspace_id=actor.workspace_id,
                    principal_id=actor.id,
                    direction="pull",
                    status="pending",
                    idempotency_key=key,
                    payload={"after": after},
                    result={},
                )
                .returning(crm_jobs)
            )
            .mappings()
            .one()
        )
        audit(connection, actor, "crm.enqueue_pull", row["id"], {})
        return public_job(row)


def claim_job():
    now = datetime.now(UTC)
    with engine().begin() as connection:
        job = (
            connection.execute(
                sa.select(crm_jobs)
                .where(
                    sa.or_(
                        sa.and_(
                            crm_jobs.c.status.in_(["pending", "retry"]),
                            crm_jobs.c.next_retry_at <= now,
                        ),
                        sa.and_(
                            crm_jobs.c.status == "running",
                            crm_jobs.c.lease_until <= now,
                        ),
                    ),
                )
                .order_by(crm_jobs.c.next_retry_at, crm_jobs.c.id)
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            .mappings()
            .one_or_none()
        )
        if job is None:
            return None
        return (
            connection.execute(
                crm_jobs.update()
                .where(crm_jobs.c.id == job["id"])
                .values(
                    status="running",
                    attempts=job["attempts"] + 1,
                    lease_id=uuid4(),
                    lease_until=now + timedelta(minutes=10),
                )
                .returning(crm_jobs)
            )
            .mappings()
            .one()
        )


def persist_outcome(connection: Connection, workspace: UUID, remote: RemoteDeal) -> str:
    mapping = (
        connection.execute(
            sa.select(crm_contacts.c.lead_id).where(
                crm_contacts.c.workspace_id == workspace,
                crm_contacts.c.external_contact_id.in_(remote.contact_ids),
            )
        )
        .scalars()
        .all()
    )
    if len(set(mapping)) != 1:
        return "unmapped"
    owner = connection.scalar(
        sa.select(leads.c.owner_actor_id).where(
            leads.c.workspace_id == workspace,
            leads.c.id == mapping[0],
        )
    )
    existing = (
        connection.execute(
            sa.select(deals).where(
                deals.c.workspace_id == workspace,
                deals.c.external_crm_id == remote.id,
            )
        )
        .mappings()
        .one_or_none()
    )
    if existing and (
        existing["lead_id"] != mapping[0] or existing["currency"] != remote.currency
    ):
        return "unmapped"
    if (
        existing
        and existing["provider_updated_at"]
        and existing["provider_updated_at"] >= remote.modified_at
    ):
        return "duplicates"
    deal_id = (
        existing["id"]
        if existing
        else uuid5(NAMESPACE_URL, f"leadmaxx-hubspot:{workspace}:{remote.id}")
    )
    values = dict(
        stage=remote.stage,
        amount_minor=remote.amount_minor,
        closed_at=remote.closed_at,
        provider_updated_at=remote.modified_at,
    )
    if existing:
        connection.execute(deals.update().where(deals.c.id == deal_id).values(values))
    else:
        connection.execute(
            deals.insert().values(
                id=deal_id,
                workspace_id=workspace,
                lead_id=mapping[0],
                owner_actor_id=owner,
                external_crm_id=remote.id,
                currency=remote.currency,
                created_at=remote.created_at,
                **values,
            )
        )
    if not existing or existing["stage"] != remote.stage:
        event_time = remote.closed_at or (
            remote.modified_at if existing else remote.created_at
        )
        event_key = f"hubspot:{remote.stage}:{event_time.isoformat()}"
        connection.execute(
            insert(deal_stage_events)
            .values(
                id=uuid4(),
                workspace_id=workspace,
                deal_id=deal_id,
                event_key=event_key,
                previous_stage=existing["stage"] if existing else None,
                stage=remote.stage,
                occurred_at=event_time,
                source="hubspot",
            )
            .on_conflict_do_nothing(constraint="uq_deal_stage_event")
        )
    return "updated" if existing else "added"


def finish_job(job, external_result=None, error: ProviderError | None = None) -> None:
    now = datetime.now(UTC)
    with engine().begin() as connection:
        workspace_lock(connection, job["workspace_id"])
        scope = sa.and_(
            crm_jobs.c.id == job["id"], crm_jobs.c.lease_id == job["lease_id"]
        )
        if not connection.scalar(
            sa.select(crm_jobs.c.id).where(scope).with_for_update()
        ):
            return
        result = {}
        status = "succeeded"
        next_retry = now
        if error:
            status = (
                "retry"
                if error.retryable and job["attempts"] < MAX_ATTEMPTS
                else "failed"
            )
            next_retry = now + timedelta(
                seconds=max(error.retry_after, min(300, 2 ** job["attempts"] * 3))
            )
        elif job["direction"] == "push":
            contact = insert(crm_contacts).values(
                workspace_id=job["workspace_id"],
                lead_id=job["lead_id"],
                external_contact_id=external_result,
            )
            connection.execute(
                contact.on_conflict_do_update(
                    index_elements=list(crm_contacts.primary_key.columns),
                    set_={"external_contact_id": external_result},
                )
            )
            result = {"external_contact_id": external_result}
        else:
            rows, skipped, cursor = external_result
            result = dict(
                added=0,
                updated=0,
                duplicates=0,
                unmapped=0,
                skipped=skipped,
                next_cursor=cursor,
            )
            for remote in rows:
                result[persist_outcome(connection, job["workspace_id"], remote)] += 1
        connection.execute(
            crm_jobs.update()
            .where(scope)
            .values(
                status=status,
                result=result,
                last_error=str(error) if error else None,
                next_retry_at=next_retry,
                lease_until=None,
                lease_id=None,
                payload=job["payload"] if status == "retry" else {},
            )
        )
        connection.execute(
            audit_events.insert().values(
                id=uuid4(),
                workspace_id=job["workspace_id"],
                principal_id=job["principal_id"],
                action=f"crm.{job['direction']}",
                target=str(job["id"]),
                outcome=status,
                metadata={"attempts": job["attempts"]},
            )
        )


def process_job() -> bool:
    job = claim_job()
    if job is None:
        return False
    try:
        if job["attempts"] > MAX_ATTEMPTS:
            raise ProviderError("CRM job exhausted its retry budget.")
        provider = HubSpot.configured()
        with engine().connect() as connection:
            currency = connection.scalar(
                sa.select(workspaces.c.currency).where(
                    workspaces.c.id == job["workspace_id"]
                )
            )
            expires = connection.scalar(
                sa.select(approvals.c.expires_at).where(
                    approvals.c.id == job["approval_id"]
                )
            )
        if provider.currency != currency:
            raise ProviderError("HubSpot and workspace currencies must match.")
        if job["direction"] == "push":
            if expires is None or expires <= datetime.now(UTC):
                raise ProviderError("Human approval expired before execution.")
            result = provider.push(job["payload"])
        else:
            result = provider.outcomes(job["payload"].get("after"))
        finish_job(job, external_result=result)
    except ProviderError as error:
        finish_job(job, error=error)
    except sa.exc.IntegrityError:
        finish_job(
            job,
            error=ProviderError("Local mapping already belongs to a different record."),
        )
    return True


if __name__ == "__main__":
    import argparse
    import time

    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    command = parser.parse_args()
    while True:
        processed = process_job()
        if command.once:
            break
        if not processed:
            time.sleep(2)
