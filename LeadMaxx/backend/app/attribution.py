"""Deterministic attribution in integer minor units."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from fractions import Fraction
from typing import Literal
from uuid import UUID

Model = Literal["first_touch", "last_touch", "multi_touch"]
LOOKBACK_DAYS = 180


@dataclass(frozen=True)
class Touch:
    id: UUID
    lead_id: UUID
    campaign_id: UUID | None
    source: str
    occurred_at: datetime


@dataclass(frozen=True)
class Credit:
    touch: Touch | None
    amount_minor: int
    deal_credit: Fraction


def group_touches(touches: list[Touch]) -> dict[UUID, list[Touch]]:
    groups = defaultdict(list)
    for touch in touches:
        groups[touch.lead_id].append(touch)
    return dict(groups)


def eligible_touches(touches: list[Touch], cutoff: datetime) -> list[Touch]:
    oldest = cutoff - timedelta(days=LOOKBACK_DAYS)
    by_id = {
        touch.id: touch for touch in touches if oldest <= touch.occurred_at <= cutoff
    }
    return sorted(by_id.values(), key=lambda touch: (touch.occurred_at, touch.id))


def credits_for_deal(
    touches: list[Touch],
    cutoff: datetime,
    amount_minor: int,
    model: Model,
) -> list[Credit]:
    eligible = eligible_touches(touches, cutoff)
    if not eligible:
        return [Credit(None, amount_minor, Fraction(1))]
    if model == "first_touch":
        return [Credit(eligible[0], amount_minor, Fraction(1))]
    if model == "last_touch":
        return [Credit(eligible[-1], amount_minor, Fraction(1))]
    share, remainder = divmod(amount_minor, len(eligible))
    return [
        Credit(touch, share + (index < remainder), Fraction(1, len(eligible)))
        for index, touch in enumerate(eligible)
    ]
