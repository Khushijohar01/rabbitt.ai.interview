"""Persisted, explainable scoring with versioned feature contributions."""

from collections import defaultdict
from datetime import UTC, datetime
from math import exp
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Connection

from app.tables import companies, lead_score_history, leads, model_versions, touchpoints

WEIGHTS = {"fit": 25, "role": 20, "engagement": 25, "source": 10, "intent": 20}
BASELINE = {"algorithm": "rubric", "threshold": 75, "weights": WEIGHTS}
EVENT_INTENT = {
    "demo": 1.0,
    "quote": 1.0,
    "webinar": 0.65,
    "event": 0.65,
    "download": 0.55,
    "form": 0.4,
    "click": 0.2,
}
SOURCE_QUALITY = {
    "linkedin_ads": 1.0,
    "website_forms": 0.9,
    "offline_events": 0.9,
    "google_ads": 0.8,
    "meta_ads": 0.6,
}


def factor_values(
    industry: str | None, title: str | None, touches: list[dict]
) -> tuple[dict, list[str]]:
    role = (title or "").casefold()
    rank = (
        1.0
        if any(word in role for word in ("director", "cto", "cio", "vp", "chief"))
        else 0.65
        if "manager" in role
        else 0.3
        if role
        else 0
    )
    fit = (
        1.0
        if industry in {"Financial services", "Manufacturing", "Healthcare"}
        else 0.65
        if industry
        else 0
    )
    missing = [
        field
        for field, value in {
            "industry": industry,
            "job_title": title,
            "touchpoints": touches,
        }.items()
        if not value
    ]
    return {
        "fit": fit,
        "role": rank,
        "engagement": min(1.0, len(touches) * 0.4),
        "source": SOURCE_QUALITY.get(touches[0]["source"], 0.4) if touches else 0,
        "intent": max(
            (EVENT_INTENT.get(touch["event_type"], 0.15) for touch in touches),
            default=0,
        ),
    }, missing


def evaluate(factors: dict, config: dict) -> tuple[int, dict]:
    if config["algorithm"] == "logistic":
        factors_scored = {
            key: factors[key] * weight for key, weight in config["coefficients"].items()
        }
        logit = min(50, max(-50, config["intercept"] + sum(factors_scored.values())))
        return round(100 / (1 + exp(-logit))), factors_scored
    points = {
        name: round(factors[name] * maximum)
        for name, maximum in config["weights"].items()
    }
    return sum(points.values()), points


def active_model(connection: Connection, workspace: UUID):
    query = sa.select(model_versions).where(
        model_versions.c.workspace_id == workspace,
        model_versions.c.model_type == "scoring",
        model_versions.c.status == "ACTIVE",
    )
    existing = connection.execute(query).mappings().one_or_none()
    if existing is None:
        connection.execute(
            insert(model_versions)
            .values(
                id=uuid5(NAMESPACE_URL, f"leadmaxx:{workspace}:score-baseline"),
                workspace_id=workspace,
                model_type="scoring",
                config=BASELINE,
                metrics={},
                status="ACTIVE",
            )
            .on_conflict_do_nothing()
        )
        existing = connection.execute(query).mappings().one()
    return existing


def refresh_scores(
    connection: Connection,
    workspace: UUID,
    *,
    lead_id: UUID | None = None,
    changed_only: bool = False,
    historical: bool = False,
) -> int:
    model = active_model(connection, workspace)
    condition = leads.c.workspace_id == workspace
    if lead_id:
        condition = sa.and_(condition, leads.c.id == lead_id)
    if changed_only:
        condition = sa.and_(
            condition, leads.c.updated_at >= sa.func.transaction_timestamp()
        )
    if historical:
        # Historical snapshots are generated only for fixture contacts.
        condition = sa.and_(
            condition,
            leads.c.normalized_email.endswith("@northstar.example"),
            leads.c.name.startswith("Demo Contact "),
        )
    candidates = (
        connection.execute(
            sa.select(
                leads.c.id,
                leads.c.created_at,
                leads.c.job_title,
                companies.c.industry,
            )
            .select_from(
                leads.outerjoin(
                    companies,
                    sa.and_(
                        companies.c.workspace_id == leads.c.workspace_id,
                        companies.c.id == leads.c.company_id,
                    ),
                )
            )
            .where(condition)
        )
        .mappings()
        .all()
    )
    touches = defaultdict(list)
    if candidates:
        for touch in connection.execute(
            sa.select(
                touchpoints.c.lead_id,
                touchpoints.c.source,
                touchpoints.c.event_type,
                touchpoints.c.occurred_at,
            )
            .select_from(
                touchpoints.join(
                    leads,
                    sa.and_(
                        leads.c.workspace_id == touchpoints.c.workspace_id,
                        leads.c.id == touchpoints.c.lead_id,
                    ),
                )
            )
            .where(condition)
            .order_by(touchpoints.c.occurred_at, touchpoints.c.id)
        ).mappings():
            touches[touch["lead_id"]].append(touch)
    timestamp = datetime.now(UTC)
    samples = []
    for lead in candidates:
        cutoff = lead["created_at"] if historical else timestamp
        observed = [
            touch for touch in touches[lead["id"]] if touch["occurred_at"] <= cutoff
        ]
        values, missing = factor_values(lead["industry"], lead["job_title"], observed)
        score, contributions = evaluate(values, model["config"])
        samples.append(
            dict(
                id=uuid4(),
                workspace_id=workspace,
                lead_id=lead["id"],
                model_version_id=model["id"],
                score=score,
                good=score >= model["config"]["threshold"],
                factors=contributions,
                feature_snapshot={"values": values, "missing": missing},
                scored_at=cutoff,
            )
        )
    for offset in range(0, len(samples), 1000):
        connection.execute(
            insert(lead_score_history)
            .values(samples[offset : offset + 1000])
            .on_conflict_do_nothing(constraint="uq_score_snapshot")
        )
    return len(samples)


def score_dict(row) -> dict:
    return {
        "lead_id": row["lead_id"],
        "model_version": row["model_version_id"],
        "score": row["score"],
        "classification": "good" if row["good"] else "bad",
        "factors": row["factors"],
        "reason_codes": [
            f"{key}:{'positive' if value > 0 else 'limited'}"
            for key, value in row["factors"].items()
        ],
        "missing": row["feature_snapshot"]["missing"],
        "scored_at": row["scored_at"],
    }
