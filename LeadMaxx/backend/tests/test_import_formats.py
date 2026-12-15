import io

import pytest
from openpyxl import Workbook

from app.import_formats import SOURCES, InvalidUpload, parse_upload
from app.lead_api import spreadsheet_value


@pytest.mark.parametrize("source", SOURCES)
def test_source_normalization(source):
    data = (
        "source,full_name,occurred_at,event_type,email,phone\n"
        f"{source},Example Buyer,2026-07-01T10:00:00,demo,BUYER@EXAMPLE.COM,9876543210\n"
    ).encode()
    rows, errors = parse_upload("leads.csv", data, source, "INR", "Asia/Kolkata")
    assert errors == []
    assert rows[0]["data"]["phone"] == "+919876543210"
    assert rows[0]["data"]["email"] == "buyer@example.com"
    assert rows[0]["data"]["funnel_stage"] == "BOFU"
    assert rows[0]["data"]["occurred_at"] == "2026-07-01T04:30:00+00:00"


def test_spend_checks_currency_amount_and_dates():
    rows, errors = parse_upload(
        "spend.csv",
        b"""date,spend,currency,external_campaign_id
2026-07-01,1.25,INR,one
2026-07-01,1.255,INR,two
2026-07-01,2,USD,three
not-a-date,1.25,INR,four
""",
        "meta_ads",
        "INR",
        "Asia/Kolkata",
    )
    assert len(rows) == 1 and rows[0]["data"]["amount_minor"] == 125
    assert [entry["row"] for entry in errors] == [3, 4, 5]


def test_xlsx_formula_cells_are_rejected():
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "leads"
    sheet.append(["full_name", "occurred_at", "event_type", "email"])
    sheet.append(["=1+1", "2026-07-01", "form", "formula@example.com"])
    sheet.append(["Good Lead", "2026-07-01", "form", "good@example.com"])
    data = io.BytesIO()
    workbook.save(data)
    rows, errors = parse_upload(
        "leads.xlsx", data.getvalue(), "website_forms", "INR", "Asia/Kolkata"
    )
    assert len(rows) == 1
    assert errors == [
        {"sheet": "leads", "row": 2, "message": "Formula cells are not supported"}
    ]


def test_invalid_headers_and_file_types():
    with pytest.raises(InvalidUpload, match="headers"):
        parse_upload(
            "leads.csv", b"unrecognized\n42\n", "meta_ads", "INR", "Asia/Kolkata"
        )
    with pytest.raises(InvalidUpload, match="CSV or XLSX"):
        parse_upload("leads.xlsm", b"not a workbook", "meta_ads", "INR", "Asia/Kolkata")


@pytest.mark.parametrize(
    "formula", ["=1+1", "+919123456789", "-1+1", "@SUM(1)", " =1", "\t=1"]
)
def test_spreadsheet_export_neutralizes_formula_prefixes(formula):
    assert spreadsheet_value(formula) == "'" + formula
