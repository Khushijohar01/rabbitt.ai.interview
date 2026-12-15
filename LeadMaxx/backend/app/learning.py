"""Temporal evaluation, guarded version changes and generated evidence."""

import argparse
from dataclasses import asdict
from datetime import date, datetime, timedelta
from hashlib import sha256
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5
from zoneinfo import ZoneInfo

import sqlalchemy as sa
from fastapi import HTTPException
from sqlalchemy.dialects.postgresql import distinct_on, insert
from sqlalchemy.engine import Connection

from app.db import engine
from app.import_service import audit, workspace_lock
from app.learning_evaluation import Observation, evaluate_outcomes
from app.planning import Baseline, baseline_from_observations, basis_date
from app.scoring import WEIGHTS, refresh_scores
from app.security import Actor, check_permission
from app.tables import (
    deals,
    lead_score_history,
    leads,
    learning_runs,
    model_versions,
    principals,
    workspaces,
)


def observations(actor: Actor, cutoff: date) -> list[Observation]:
    first = (
        sa.select(
            deals.c.lead_id,
            deals.c.closed_at,
            deals.c.stage,
            leads.c.created_at,
        )
        .join(
            leads,
            sa.and_(
                leads.c.workspace_id == deals.c.workspace_id,
                leads.c.id == deals.c.lead_id,
            ),
        )
        .where(
            deals.c.workspace_id == actor.workspace_id,
            deals.c.stage.in_(["WON", "LOST"]),
            sa.cast(sa.func.timezone(actor.timezone, deals.c.closed_at), sa.Date)
            <= cutoff,
        )
        .ext(distinct_on(deals.c.lead_id))
        .order_by(deals.c.lead_id, deals.c.closed_at, deals.c.id)
        .subquery()
    )
    score = (
        sa.select(
            lead_score_history.c.feature_snapshot,
            lead_score_history.c.scored_at,
        )
        .where(
            lead_score_history.c.workspace_id == actor.workspace_id,
            lead_score_history.c.lead_id == first.c.lead_id,
            lead_score_history.c.scored_at >= first.c.created_at,
            lead_score_history.c.scored_at < first.c.closed_at,
        )
        .order_by(lead_score_history.c.scored_at, lead_score_history.c.id)
        .limit(1)
        .lateral()
    )
    query = (
        sa.select(
            first.c.lead_id,
            first.c.closed_at,
            first.c.stage,
            score.c.feature_snapshot,
            score.c.scored_at,
        )
        .select_from(first.join(score, sa.true()))
        .order_by(first.c.closed_at, first.c.lead_id)
        .limit(10_001)
    )
    with engine().connect() as connection:
        rows = connection.execute(query).mappings().all()
    if len(rows) > 10_000:
        raise HTTPException(
            422, "Learning evaluation is limited to 10,000 outcome snapshots."
        )
    return [
        Observation(
            row["lead_id"],
            row["feature_snapshot"]["values"],
            int(row["stage"] == "WON"),
            row["scored_at"],
            row["closed_at"],
        )
        for row in rows
        if set(row["feature_snapshot"]["values"] or {}) == set(WEIGHTS)
    ]


def validate_planner(
    training: dict[str, Baseline], holdout: dict[str, Baseline]
) -> tuple[dict, dict]:
    candidates, evidence = {}, {}
    for channel in sorted(training.keys() & holdout.keys()):
        reference, actual = training[channel], holdout[channel]
        if (
            min(reference.scored, actual.scored) < 5
            or not reference.won
            or not actual.won
        ):
            continue
        projection = reference.leads * (actual.spend / reference.spend) ** 0.65
        projected_revenue = (
            projection
            * reference.qualification
            * reference.conversion
            * reference.deal_value
        )
        observed = actual.observed_qualified_revenue
        incumbent_error = abs(reference.observed_qualified_revenue - observed)
        candidate_error = abs(projected_revenue - observed)
        eligible = candidate_error <= incumbent_error * 1.10
        evidence[channel] = {
            "eligible": eligible,
            "trained_qualification": reference.qualification,
            "trained_conversion": reference.conversion,
            "mean_won_value": reference.deal_value,
            "holdout_observed_monthly_revenue": observed,
            "holdout_projection": projected_revenue,
            "holdout_absolute_error": candidate_error,
            "persistence_absolute_error": incumbent_error,
            "training_count": reference.scored,
            "holdout_count": actual.scored,
        }
        if eligible:
            candidates[channel] = asdict(reference)
    return candidates, evidence


def planner_evaluation(actor: Actor, cutoff: date):
    training_from = cutoff - timedelta(days=360)
    training_to = cutoff - timedelta(days=270)
    holdout_from = cutoff - timedelta(days=179)
    holdout_to = cutoff - timedelta(days=90)
    training, _ = baseline_from_observations(
        actor,
        holdout_from - timedelta(days=1),
        training_from,
        training_to,
    )
    holdout, _ = baseline_from_observations(actor, cutoff, holdout_from, holdout_to)
    candidates, evidence = validate_planner(training, holdout)
    window = {
        "training_from": training_from.isoformat(),
        "training_to": training_to.isoformat(),
        "holdout_from": holdout_from.isoformat(),
        "holdout_to": holdout_to.isoformat(),
    }
    return (
        {**window, "algorithm": "learned", "channels": candidates}
        if candidates
        else None
    ), {
        **window,
        "eligible": bool(candidates),
        "channels": evidence,
    }


def skill_markdown(cutoff: date, scoring: dict, planner: dict, versions: dict) -> str:
    statuses = {
        kind: "passed the evaluation gate and awaits a CRO decision"
        if evaluation["eligible"]
        else "did not pass the evaluation gate"
        for kind, evaluation in (("scoring", scoring), ("planner", planner))
    }
    lines = [
        "# LeadMaxx outcome-informed skill",
        "",
        f"This evaluation used won/lost outcomes observed through {cutoff.isoformat()}.",
        f"Scoring used {scoring['samples']} distinct pre-outcome lead snapshots. The candidate {statuses['scoring']}.",
    ]
    if versions["scoring"]:
        lines.append(f"Scoring candidate ID is `{versions['scoring']}`.")
    if "candidate_average_precision" in scoring:
        lines += [
            f"The temporal validation split contained {scoring['validation']} records.",
            f"Candidate average precision was {scoring['candidate_average_precision']:.4f} and the rubric baseline was {scoring['baseline_average_precision']:.4f}.",
            f"Candidate Brier score was {scoring['candidate_brier']:.4f} against {scoring['constant_probability_brier']:.4f} for the constant-rate comparison.",
        ]
    lines += ["", f"The planner candidate {statuses['planner']}."]
    if versions["planner"]:
        lines.append(f"Planner candidate ID is `{versions['planner']}`.")
    for source, evidence in planner["channels"].items():
        lines.append(
            f"- {source} used {evidence['training_count']} training and {evidence['holdout_count']} held-out scored observations. "
            f"Monthly holdout error was {evidence['holdout_absolute_error']:.2f} in the workspace currency."
        )
    lines += [
        "",
        "## How to apply these observations",
        "",
        "- Use the currently active scoring and planner versions when interpreting reports.",
        "- Treat forecast values as scenario estimates derived from acquisition cohorts and booked revenue.",
        "- Use the score factors and missing inputs to explain qualification. Verify object access before retrieving details.",
        "- Keep CRM actions attached to a qualified lead and a matching human approval.",
        "- This record includes aggregate evaluation evidence. Synthetic outcomes do not establish production performance.",
    ]
    return "\n".join(lines) + "\n"


def create_version(
    connection: Connection,
    workspace: UUID,
    kind: str,
    config: dict | None,
    metrics: dict,
):
    if config is None:
        return None
    version = uuid4()
    connection.execute(
        model_versions.insert().values(
            id=version,
            workspace_id=workspace,
            model_type=kind,
            config=config,
            metrics=metrics,
            status="CANDIDATE",
        )
    )
    return version


def evaluate_workspace(actor: Actor, as_of: date | None) -> dict:
    check_permission(actor, "learning:write", "human")
    cutoff = basis_date(as_of, actor)
    scoring_config, scoring = evaluate_outcomes(observations(actor, cutoff))
    planner_config, planner = planner_evaluation(actor, cutoff)
    run_id = uuid4()
    with engine().begin() as connection:
        workspace_lock(connection, actor.workspace_id)
        versions = {
            "scoring": create_version(
                connection, actor.workspace_id, "scoring", scoring_config, scoring
            ),
            "planner": create_version(
                connection, actor.workspace_id, "planner", planner_config, planner
            ),
        }
        skill = skill_markdown(cutoff, scoring, planner, versions)
        digest = sha256(skill.encode()).hexdigest()
        connection.execute(
            learning_runs.insert().values(
                id=run_id,
                workspace_id=actor.workspace_id,
                principal_id=actor.id,
                scoring_version_id=versions["scoring"],
                planner_version_id=versions["planner"],
                outcome_cutoff=cutoff,
                evaluation={"scoring": scoring, "planner": planner},
                skill_content=skill,
                skill_hash=digest,
            )
        )
        audit(
            connection,
            actor,
            "learning.evaluate",
            run_id,
            {"outcome_cutoff": cutoff.isoformat()},
        )
    return {
        "id": run_id,
        "outcome_cutoff": cutoff,
        "candidate_versions": versions,
        "evaluation": {"scoring": scoring, "planner": planner},
        "skill_hash": digest,
    }


def switch_version(actor: Actor, version_id: UUID, *, rollback: bool = False) -> dict:
    check_permission(actor, "learning:write", "human")
    with engine().begin() as connection:
        workspace_lock(connection, actor.workspace_id)
        version = (
            connection.execute(
                sa.select(model_versions)
                .where(
                    model_versions.c.workspace_id == actor.workspace_id,
                    model_versions.c.id == version_id,
                )
                .with_for_update()
            )
            .mappings()
            .one_or_none()
        )
        if version is None:
            raise HTTPException(404, "Model version not found")
        if version["status"] == "ACTIVE":
            return {"id": version_id, "status": "ACTIVE"}
        if rollback:
            permitted = version["status"] == "RETIRED"
        else:
            permitted = (
                version["status"] == "CANDIDATE"
                and version["metrics"].get("eligible") is True
            )
        if not permitted:
            raise HTTPException(
                409, "Version has not passed the required evaluation or rollback gate"
            )
        if version["model_type"] == "planner":
            connection.execute(
                insert(model_versions)
                .values(
                    id=uuid5(
                        NAMESPACE_URL, f"leadmaxx:{actor.workspace_id}:planner-baseline"
                    ),
                    workspace_id=actor.workspace_id,
                    model_type="planner",
                    config={"algorithm": "dynamic"},
                    metrics={},
                    status="ACTIVE",
                )
                .on_conflict_do_nothing()
            )
        connection.execute(
            model_versions.update()
            .where(
                model_versions.c.workspace_id == actor.workspace_id,
                model_versions.c.model_type == version["model_type"],
                model_versions.c.status == "ACTIVE",
            )
            .values(status="RETIRED")
        )
        config = {
            **version["config"],
            "activated_on": datetime.now(ZoneInfo(actor.timezone)).date().isoformat(),
        }
        connection.execute(
            model_versions.update()
            .where(model_versions.c.id == version_id)
            .values(status="ACTIVE", config=config)
        )
        if version["model_type"] == "scoring":
            refresh_scores(connection, actor.workspace_id)
        audit(
            connection,
            actor,
            "learning.rollback" if rollback else "learning.promote",
            version_id,
            {"type": version["model_type"]},
        )
    return {"id": version_id, "status": "ACTIVE", "model_type": version["model_type"]}


def latest_skill(workspace: UUID):
    with engine().connect() as connection:
        return connection.execute(
            sa.select(learning_runs.c.skill_content, learning_runs.c.skill_hash)
            .where(
                learning_runs.c.workspace_id == workspace,
            )
            .order_by(learning_runs.c.created_at.desc(), learning_runs.c.id)
            .limit(1)
        ).one_or_none()


def command_line() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=["evaluate", "export"])
    parser.add_argument("--workspace", required=True, type=UUID)
    parser.add_argument("--as-of", type=date.fromisoformat)
    args = parser.parse_args()
    if args.operation == "export":
        result = latest_skill(args.workspace)
        if not result:
            raise SystemExit("No evaluated skill exists for this workspace.")
        print(result.skill_content, end="")
        return
    with engine().connect() as connection:
        workspace = (
            connection.execute(
                sa.select(workspaces).where(workspaces.c.id == args.workspace)
            )
            .mappings()
            .one_or_none()
        )
        principal = connection.scalar(
            sa.select(principals.c.id)
            .where(
                principals.c.workspace_id == args.workspace,
                principals.c.kind == "human",
                principals.c.role == "cro",
                principals.c.active.is_(True),
            )
            .order_by(principals.c.id)
            .limit(1)
        )
    if not workspace or not principal:
        raise SystemExit("An active CRO principal and workspace are required.")
    actor = Actor(
        principal,
        args.workspace,
        workspace["name"],
        workspace["currency"],
        workspace["timezone"],
        "human",
        "cro",
        None,
        frozenset(),
    )
    result = evaluate_workspace(actor, args.as_of)
    print(
        f"Evaluation {result['id']} persisted. Scoring eligible={result['evaluation']['scoring']['eligible']}; planner eligible={result['evaluation']['planner']['eligible']}."
    )


if __name__ == "__main__":
    command_line()
