"""Small, reproducible logistic evaluation for versioned pre-outcome snapshots."""

from dataclasses import dataclass
from datetime import datetime
from math import exp
from statistics import mean
from uuid import UUID

from app.scoring import BASELINE, WEIGHTS, evaluate


@dataclass(frozen=True)
class Observation:
    lead_id: UUID
    features: dict[str, float]
    outcome: int
    scored_at: datetime
    closed_at: datetime


def sigmoid(logit: float) -> float:
    return 1 / (1 + exp(-max(-40, min(40, logit))))


def probability(features: dict[str, float], config: dict) -> float:
    return sigmoid(
        config["intercept"]
        + sum(features[key] * config["coefficients"][key] for key in WEIGHTS)
    )


def fit(train: list[Observation]) -> dict:
    weights = dict.fromkeys(WEIGHTS, 0.0)
    intercept = 0.0
    for _ in range(500):
        gradients = dict.fromkeys(WEIGHTS, 0.0)
        error = 0.0
        for row in train:
            estimate = sigmoid(
                intercept + sum(weights[key] * row.features[key] for key in WEIGHTS)
            )
            residual = estimate - row.outcome
            error += residual
            for key in WEIGHTS:
                gradients[key] += residual * row.features[key]
        intercept -= 0.2 * error / len(train)
        for key in WEIGHTS:
            weights[key] -= 0.2 * (gradients[key] / len(train) + 0.015 * weights[key])
    model = {"algorithm": "logistic", "coefficients": weights, "intercept": intercept}
    probabilities = [probability(row.features, model) for row in train]
    labels = [row.outcome for row in train]
    threshold = max(
        range(35, 81, 5),
        key=lambda candidate: (
            classification(probabilities, labels, candidate / 100)["f1"],
            candidate,
        ),
    )
    return {**model, "threshold": threshold}


def classification(
    predictions: list[float], labels: list[int], threshold: float
) -> dict:
    positives = sum(
        label == 1 and probability >= threshold
        for probability, label in zip(predictions, labels, strict=True)
    )
    observed = sum(label == 1 for label in labels)
    predicted = sum(probability >= threshold for probability in predictions)
    precision = positives / predicted if predicted else 0
    recall = positives / observed if observed else 0
    return {
        "precision": precision,
        "recall": recall,
        "f1": (2 * precision * recall / (precision + recall)) if positives else 0,
    }


def average_precision(predictions: list[float], labels: list[int]) -> float:
    pairs = sorted(zip(predictions, labels, strict=True), reverse=True)
    total, true_positives, average = sum(labels), 0, 0.0
    previous_recall = 0.0
    for index, (score, label) in enumerate(pairs):
        true_positives += label
        if index + 1 < len(pairs) and pairs[index + 1][0] == score:
            continue
        recall = true_positives / total if total else 0
        average += (recall - previous_recall) * true_positives / (index + 1)
        previous_recall = recall
    return average


def evaluate_outcomes(rows: list[Observation]) -> tuple[dict | None, dict]:
    by_lead = {}
    for row in sorted(
        rows, key=lambda row: (row.closed_at, row.scored_at, row.lead_id)
    ):
        if row.scored_at < row.closed_at:
            by_lead.setdefault(row.lead_id, row)
    data = list(by_lead.values())
    if len(data) < 50:
        return None, {
            "eligible": False,
            "samples": len(data),
            "reason": "At least 50 pre-outcome snapshots are required.",
        }
    cutoff = data[len(data) * 7 // 10].closed_at
    train = [row for row in data if row.closed_at < cutoff]
    validation = [row for row in data if row.closed_at >= cutoff]
    train_labels = [row.outcome for row in train]
    validation_labels = [row.outcome for row in validation]
    evidence = {
        "samples": len(data),
        "training": len(train),
        "validation": len(validation),
        "split_at": cutoff.isoformat(),
        "train_won": sum(train_labels),
        "validation_won": sum(validation_labels),
    }
    if (
        min(sum(train_labels), len(train) - sum(train_labels)) < 10
        or min(sum(validation_labels), len(validation) - sum(validation_labels)) < 5
    ):
        return None, {
            **evidence,
            "eligible": False,
            "reason": "Each chronological split needs enough wins and losses.",
        }
    config = fit(train)
    baseline = [evaluate(row.features, BASELINE)[0] / 100 for row in validation]
    probabilities = [probability(row.features, config) for row in validation]
    chance = mean(train_labels)
    baseline_ap = average_precision(baseline, validation_labels)
    candidate_ap = average_precision(probabilities, validation_labels)
    brier = mean(
        (value - label) ** 2
        for value, label in zip(probabilities, validation_labels, strict=True)
    )
    constant_brier = mean((chance - label) ** 2 for label in validation_labels)
    eligible = candidate_ap >= baseline_ap - 0.02 and brier < constant_brier
    return config, {
        **evidence,
        "eligible": eligible,
        "baseline_average_precision": baseline_ap,
        "candidate_average_precision": candidate_ap,
        "candidate_brier": brier,
        "constant_probability_brier": constant_brier,
        "decision_threshold": config["threshold"],
        **classification(probabilities, validation_labels, config["threshold"] / 100),
    }
