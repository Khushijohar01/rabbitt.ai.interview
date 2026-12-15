"""Parse sample connectors into one validated input schema."""

import csv
import io
import re
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import PurePath
from zipfile import BadZipFile, ZipFile
from zoneinfo import ZoneInfo

from defusedxml.common import DefusedXmlException
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

MAX_BYTES = 10 * 1024 * 1024
MAX_ROWS = 20_000
MAX_COLUMNS = 32
SOURCES = {
    "meta_ads": "Meta Ads",
    "google_ads": "Google Ads",
    "linkedin_ads": "LinkedIn Ads",
    "website_forms": "Website forms",
    "offline_events": "Offline events",
}
COMMON_COLUMNS = {
    "source",
    "external_campaign_id",
    "campaign_name",
    "channel_type",
    "target_industry",
}
LEAD_COLUMNS = COMMON_COLUMNS | {
    "external_lead_id",
    "external_event_id",
    "occurred_at",
    "event_type",
    "full_name",
    "email",
    "phone",
    "company_name",
    "company_domain",
    "industry",
    "size_band",
    "job_title",
    "funnel_stage",
}
SPEND_COLUMNS = COMMON_COLUMNS | {"date", "spend", "currency"}


class InvalidUpload(ValueError):
    pass


def cells(value: object) -> str:
    return "" if value is None else str(value).strip()


def workbook_rows(data: bytes):
    with ZipFile(io.BytesIO(data)) as archive:
        entries = archive.infolist()
        if (
            len(entries) > 128
            or sum(item.file_size for item in entries) > 50 * 1024 * 1024
            or any(
                "vbaproject" in item.filename.lower() or item.flag_bits & 1
                for item in entries
            )
        ):
            raise InvalidUpload(
                "Workbook exceeds safety limits or contains unsupported content"
            )
    workbook = load_workbook(
        io.BytesIO(data), read_only=True, data_only=False, keep_links=False
    )
    try:
        for sheet in workbook:
            if sheet.title.lower() not in {
                "leads",
                "spend",
                "offline_spend",
                "attendees",
            }:
                raise InvalidUpload(
                    "Use a leads, spend, offline_spend, or attendees sheet"
                )
            sheet.reset_dimensions()
            yield (
                sheet.title,
                (
                    (
                        tuple(cell.value for cell in row),
                        any(cell.data_type == "f" for cell in row),
                    )
                    for row in sheet.iter_rows(max_col=MAX_COLUMNS + 1)
                ),
            )
    finally:
        workbook.close()


def phone_number(raw: str) -> str:
    number = re.sub(r"[\s().-]", "", raw)
    if re.fullmatch(r"[6-9]\d{9}", number, flags=re.ASCII):
        number = "+91" + number
    if not re.fullmatch(r"\+[1-9]\d{7,14}", number, flags=re.ASCII):
        raise ValueError(
            "Phone must be an international number or an Indian mobile number"
        )
    return number


def normalized_row(
    row: dict[str, str], kind: str, source: str, currency: str, timezone: str
) -> dict:
    if any(
        len(value) > 400 or any(ord(char) < 32 for char in value)
        for value in row.values()
    ):
        raise ValueError(
            "Fields must contain at most 400 characters and no control characters"
        )
    if row.get("source") not in (None, "", source):
        raise ValueError("Row source differs from the selected connector")
    campaign_id, channel_type = (
        row.get("external_campaign_id", ""),
        row.get("channel_type", ""),
    )
    if channel_type and channel_type not in {"ATL", "BTL", "TTL"}:
        raise ValueError("Channel type must be ATL, BTL or TTL")
    if not campaign_id and any(
        row.get(field) for field in ("campaign_name", "channel_type", "target_industry")
    ):
        raise ValueError("Campaign metadata requires a campaign ID")
    result = dict(row)
    if kind == "spend":
        if not campaign_id or row.get("currency") != currency:
            raise ValueError("Spend requires a campaign ID and the workspace currency")
        try:
            day = date.fromisoformat(row["date"].split(" ")[0])
            amount = Decimal(row["spend"])
            if (
                not amount.is_finite()
                or not 0 <= amount <= 10**12
                or amount != amount.quantize(Decimal("0.01"))
            ):
                raise ValueError
        except (InvalidOperation, ValueError):
            raise ValueError(
                "Spend requires an ISO date and nonnegative amount with up to two decimals"
            ) from None
        result.update(date=day.isoformat(), amount_minor=int(amount * 100))
        return result
    if not row["full_name"]:
        raise ValueError("Full name is required")
    email = row.get("email", "").casefold()
    if email and not re.fullmatch(r"[^\s@]+@[^\s@.]+(?:\.[^\s@.]+)+", email):
        raise ValueError("Email format is invalid")
    phone = phone_number(row["phone"]) if row.get("phone") else ""
    if not any((email, phone, row.get("external_lead_id"))):
        raise ValueError("A lead ID, email, or phone is required")
    try:
        occurred = datetime.fromisoformat(row["occurred_at"])
    except ValueError:
        raise ValueError("Use an ISO timestamp for the touchpoint") from None
    if occurred.tzinfo is None:
        occurred = occurred.replace(tzinfo=ZoneInfo(timezone))
    event = row["event_type"].casefold()
    stages = {
        "impression": "TOFU",
        "form": "TOFU",
        "click": "TOFU",
        "download": "MOFU",
        "webinar": "MOFU",
        "event": "MOFU",
        "demo": "BOFU",
        "quote": "BOFU",
    }
    stage = row.get("funnel_stage") or stages.get(event)
    if not event or stage not in stages.values():
        raise ValueError("Use a known event type or provide TOFU, MOFU or BOFU")
    domain = row.get("company_domain", "").lower().rstrip(".")
    if domain and not re.fullmatch(
        r"(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z0-9][a-z0-9-]*", domain
    ):
        raise ValueError("Company domain is invalid")
    result.update(
        email=email,
        phone=phone,
        occurred_at=occurred.astimezone(UTC).isoformat(),
        funnel_stage=stage,
        event_type=event,
        company_domain=domain,
    )
    return result


def parse_upload(
    filename: str, data: bytes, source: str, currency: str, timezone: str
) -> tuple[list[dict], list[dict]]:
    if source not in SOURCES or not data or len(data) > MAX_BYTES:
        raise InvalidUpload("Select a supported connector and a file up to 10 MiB")
    extension = PurePath(filename).suffix.lower()
    try:
        if extension == ".csv":
            raw = csv.reader(
                io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True
            )
            sheets = [(None, ((row, False) for row in raw))]
        elif extension == ".xlsx":
            sheets = workbook_rows(data)
        else:
            raise InvalidUpload("Upload a CSV or XLSX file")
        return parse_rows(sheets, source, currency, timezone)
    except (
        InvalidFileException,
        BadZipFile,
        DefusedXmlException,
        OSError,
        UnicodeError,
        csv.Error,
        KeyError,
        SyntaxError,
        TypeError,
    ):
        raise InvalidUpload(
            "The file could not be parsed with the expected format"
        ) from None


def parse_rows(
    sheets, source: str, currency: str, timezone: str
) -> tuple[list[dict], list[dict]]:
    rows, errors = [], []
    scanned = 0
    for sheet, records in sheets:
        header_cells, formula = next(records, ((), False))
        headers = [cells(value).lower() for value in header_cells]
        while headers and not headers[-1]:
            headers.pop()
        kind = "spend" if "spend" in headers else "lead"
        allowed = SPEND_COLUMNS if kind == "spend" else LEAD_COLUMNS
        required = (
            {"date", "spend", "currency", "external_campaign_id"}
            if kind == "spend"
            else {"full_name", "occurred_at", "event_type"}
        )
        if (
            formula
            or not required <= set(headers) <= allowed
            or len(headers) != len(set(headers))
        ):
            raise InvalidUpload("File headers do not match a supported import template")
        if sheet and (sheet.lower() in {"spend", "offline_spend"}) != (kind == "spend"):
            raise InvalidUpload("Sheet name does not match the data template")
        for number, (values, formula) in enumerate(records, start=2):
            scanned += 1
            if scanned > MAX_ROWS:
                raise InvalidUpload("File exceeds the 20,000-row limit")
            values = [cells(value) for value in values]
            if not formula and not any(values):
                continue
            location = {"sheet": sheet, "row": number}
            try:
                if formula:
                    raise ValueError("Formula cells are not supported")
                if len(values) < len(headers) or any(values[len(headers) :]):
                    raise ValueError("Row does not match the file headers")
                row = normalized_row(
                    dict(zip(headers, values, strict=False)),
                    kind,
                    source,
                    currency,
                    timezone,
                )
            except ValueError as error:
                errors.append({**location, "message": str(error)})
            else:
                rows.append({**location, "kind": kind, "data": row})
    if not rows and not errors:
        raise InvalidUpload("The file contains no data rows")
    return rows, errors
