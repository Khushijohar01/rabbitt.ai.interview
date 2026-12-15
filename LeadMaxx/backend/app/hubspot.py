"""HubSpot CRM transport. Provider errors are translated before they leave this boundary."""

import json
import os
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request

from app.provider_http import provider_request as urlopen

BASE_URL = "https://api.hubapi.com"


class ProviderError(Exception):
    def __init__(self, message: str, retryable: bool = False, retry_after: int = 0):
        super().__init__(message)
        self.retryable = retryable
        self.retry_after = retry_after


@dataclass(frozen=True)
class RemoteDeal:
    id: str
    contact_ids: tuple[str, ...]
    created_at: datetime
    modified_at: datetime
    closed_at: datetime | None
    amount_minor: int
    stage: str
    currency: str


def to_timestamp(value: str) -> datetime:
    if value.isdecimal():
        return datetime.fromtimestamp(int(value) / 1000, UTC)
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)


class HubSpot:
    def __init__(self, token: str, currency: str):
        self.token = token
        self.currency = currency

    @classmethod
    def configured(cls) -> "HubSpot":
        token = os.getenv("HUBSPOT_ACCESS_TOKEN", "").strip()
        if os.getenv("HUBSPOT_MODE") != "live" or not token:
            raise ProviderError("HubSpot sandbox credentials are not configured.")
        return cls(token, os.getenv("HUBSPOT_CURRENCY", "INR"))

    def call(
        self,
        path: str,
        payload: dict | None = None,
        *,
        method: str | None = None,
        allow_missing: bool = False,
    ) -> dict:
        request = Request(
            f"{BASE_URL}{path}",
            data=json.dumps(payload).encode() if payload is not None else None,
            method=method,
            headers={
                "Authorization": f"Bearer {self.token}",
                "Content-Type": "application/json",
            },
        )
        try:
            with urlopen(request, timeout=12) as response:
                return json.loads(response.read(2_000_000))
        except HTTPError as error:
            if allow_missing and error.code == 404:
                return {}
            if error.code == 409:
                raise ProviderError(
                    "HubSpot reported a contact conflict. Reconciliation is required.",
                    True,
                ) from None
            if error.code == 429 or 500 <= error.code < 600:
                retry = error.headers.get("Retry-After", "")
                delay = min(int(retry), 900) if retry.isdecimal() else 0
                raise ProviderError(
                    "HubSpot temporarily unavailable.", True, delay
                ) from None
            if error.code in (401, 403):
                raise ProviderError(
                    "HubSpot rejected the configured credential or scopes."
                ) from None
            raise ProviderError(
                "HubSpot rejected the record or account configuration."
            ) from None
        except (URLError, TimeoutError, OSError):
            raise ProviderError("Could not reach HubSpot.", True) from None
        except (ValueError, TypeError):
            raise ProviderError("HubSpot returned an invalid response.") from None

    def push(self, payload: dict) -> str:
        email, contact_key = payload["email"], payload["contact_key"]
        existing = self.call(
            f"/crm/v3/objects/contacts/{quote(email, safe='')}?idProperty=email&properties=leadmaxx_key",
            allow_missing=True,
        )
        score_properties = {
            "leadmaxx_key": contact_key,
            "leadmaxx_score": str(payload["score"]),
            "leadmaxx_score_reasons": ", ".join(payload["reasons"]),
        }
        if existing.get("id"):
            prior_key = existing.get("properties", {}).get("leadmaxx_key")
            if prior_key and prior_key != contact_key:
                raise ProviderError(
                    "HubSpot contact already belongs to another LeadMaxx record."
                )
            target = quote(str(existing["id"]), safe="")
            result = self.call(
                f"/crm/v3/objects/contacts/{target}",
                {"properties": score_properties},
                method="PATCH",
            )
            if result.get("id") != existing["id"]:
                raise ProviderError("HubSpot did not confirm the contact update.", True)
            return str(result["id"])
        names = payload["name"].split(maxsplit=1)
        properties = {**score_properties, "email": email, "firstname": names[0]}
        if len(names) == 2:
            properties["lastname"] = names[1]
        result = self.call(
            "/crm/v3/objects/contacts/batch/upsert",
            {
                "inputs": [
                    {
                        "id": contact_key,
                        "idProperty": "leadmaxx_key",
                        "properties": properties,
                    }
                ],
            },
        )
        rows = result.get("results", [])
        if (
            result.get("status") != "COMPLETE"
            or len(rows) != 1
            or not rows[0].get("id")
        ):
            raise ProviderError("HubSpot did not confirm the contact upsert.", True)
        return str(rows[0]["id"])

    def stage_map(self) -> dict[str, str]:
        mapping = {}
        for pipeline in self.call("/crm/v3/pipelines/deals").get("results", []):
            for stage in pipeline.get("stages", []):
                metadata = stage.get("metadata", {})
                if str(metadata.get("isClosed", False)).lower() == "true":
                    if metadata.get("probability") in ("1", "1.0", 1):
                        mapping[str(stage["id"])] = "WON"
                    elif metadata.get("probability") in ("0", "0.0", 0):
                        mapping[str(stage["id"])] = "LOST"
                else:
                    mapping[str(stage["id"])] = "OPEN"
        return mapping

    def outcomes(
        self, after: str | None = None
    ) -> tuple[list[RemoteDeal], int, str | None]:
        stages = self.stage_map()
        properties = "dealstage,amount,createdate,closedate,hs_lastmodifieddate,deal_currency_code"
        rows, skipped = [], 0
        for _page in range(5):
            parameters = {
                "properties": properties,
                "associations": "contacts",
                "limit": "100",
            }
            if after:
                parameters["after"] = after
            result = self.call(f"/crm/v3/objects/deals?{urlencode(parameters)}")
            for row in result.get("results", []):
                props = row.get("properties", {})
                stage = stages.get(props.get("dealstage"))
                contacts = row.get("associations", {}).get("contacts", {})
                if contacts.get("paging", {}).get("next"):
                    contacts = self.call(
                        f"/crm/v3/objects/deals/{quote(str(row['id']), safe='')}/associations/contacts?limit=500"
                    )
                try:
                    amount = Decimal(props.get("amount") or "")
                    currency = props.get("deal_currency_code") or self.currency
                    if (
                        not stage
                        or currency != self.currency
                        or not amount.is_finite()
                        or not 0 <= amount <= 10**12
                        or amount != amount.quantize(Decimal("0.01"))
                    ):
                        raise ValueError
                    created = to_timestamp(props["createdate"])
                    modified = to_timestamp(props["hs_lastmodifieddate"])
                    closed = (
                        to_timestamp(props["closedate"]) if stage != "OPEN" else None
                    )
                    if closed and closed < created:
                        raise ValueError
                    rows.append(
                        RemoteDeal(
                            str(row["id"]),
                            tuple(
                                str(item["id"]) for item in contacts.get("results", [])
                            ),
                            created,
                            modified,
                            closed,
                            int(amount * 100),
                            stage,
                            currency,
                        )
                    )
                except (
                    InvalidOperation,
                    ValueError,
                    TypeError,
                    KeyError,
                    OverflowError,
                ):
                    skipped += 1
            after = result.get("paging", {}).get("next", {}).get("after")
            if not after:
                break
        return rows, skipped, after
