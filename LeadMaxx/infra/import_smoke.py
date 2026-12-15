"""Upload a workbook with the local Marketing Ops account and check canonical effects."""
import io
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen
from uuid import uuid4

from openpyxl import Workbook
from playwright.sync_api import expect, sync_playwright

settings = dict(
    line.split("=", 1)
    for line in Path(".env").read_text().splitlines()
    if line and not line.startswith("#") and "=" in line
)
base = os.getenv("APP_PUBLIC_URL", settings.get("APP_PUBLIC_URL", "http://localhost:3000"))
suffix = uuid4().hex[:10]
lead_name = f"M2 Smoke {suffix}"
event_id = f"smoke-{suffix}"

workbook = Workbook()
sheet = workbook.active
sheet.title = "leads"
sheet.append(["full_name", "occurred_at", "event_type", "email", "external_event_id", "external_lead_id", "company_domain"])
sheet.append([lead_name, "2026-11-22T10:00:00+05:30", "demo", f"{suffix}@import.example", event_id, event_id, "import.example"])
sheet.append(["Invalid smoke row", "not-a-date", "demo", "invalid@import.example", f"{event_id}-bad", f"{event_id}-bad"])
payload = io.BytesIO()
workbook.save(payload)
file = {
    "name": "import-smoke.xlsx",
    "mimeType": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "buffer": payload.getvalue(),
}

with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path=os.getenv("PLAYWRIGHT_CHROMIUM_EXECUTABLE"))
    page = browser.new_page()
    page.goto(base)
    page.get_by_role("button", name="Sign in", exact=True).click()
    page.locator("#username").fill("demo-marketing")
    page.locator("#password").fill(settings["DEMO_MARKETING_PASSWORD"])
    with page.expect_request(lambda request: request.url == f"{base}/api/v1/me") as pending:
        page.locator("#kc-login").click()
    headers = {"Authorization": pending.value.header_value("authorization")}

    def lead_list():
        response = page.request.get(f"{base}/api/v1/leads", params={"search": lead_name}, headers=headers)
        assert response.ok, response.status
        return response.json()["items"]

    page.locator("select[name=source]").select_option("website_forms")
    page.get_by_label("CSV or Excel file").set_input_files(file)
    page.get_by_role("button", name="Preview import").click()
    expect(page.get_by_role("heading", name="Import preview")).to_be_visible()
    expect(page.get_by_text("leads, row 3. Use an ISO timestamp for the touchpoint")).to_be_visible()
    expect(page.get_by_role("button", name="Commit import")).to_be_disabled()
    assert lead_list() == []

    page.get_by_role("checkbox", name="Import valid rows").check()
    page.get_by_role("button", name="Commit import").click()
    expect(page.get_by_role("heading", name="Import result")).to_be_visible()
    assert len(lead_list()) == 1
    lead_id = lead_list()[0]["id"]

    replay_ids = []
    for _ in range(2):
        replay = page.request.post(f"{base}/api/v1/imports/preview", headers=headers, multipart={
            "source": "website_forms",
            "file": file,
        })
        assert replay.status == 201
        replay_ids.append(replay.json()["id"])

    def commit_replay(run_id):
        request = Request(
            f"{base}/api/v1/imports/{run_id}/commit", data=b'{"commit_valid_rows":true}',
            headers={**headers, "Content-Type": "application/json"}, method="POST",
        )
        with urlopen(request, timeout=10) as response:
            return json.load(response)["counts"]

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(commit_replay, replay_ids))
    assert all(result["duplicates"] == 1 and result["added"] == 0 for result in results)
    assert len(lead_list()) == 1
    detail = page.request.get(f"{base}/api/v1/leads/{lead_id}", headers=headers).json()
    assert len(detail["touchpoints"]) == 1
    assert detail["company"]["enrichment_source"] == "sample import"

    correction = page.request.patch(f"{base}/api/v1/leads/{lead_id}", headers=headers, data={"funnel_stage": "MOFU"})
    assert correction.status == 200 and correction.json()["funnel_stage"] == "MOFU"
    export = page.request.get(f"{base}/api/v1/leads/export", headers=headers)
    assert export.ok and lead_name in export.text()
    assert "Demo Other Workspace Lead" not in export.text()

    with browser.new_context() as sales_context:
        sales_page = sales_context.new_page()
        sales_page.goto(base)
        sales_page.get_by_role("button", name="Sign in", exact=True).click()
        sales_page.locator("#username").fill("demo-sales")
        sales_page.locator("#password").fill(settings["DEMO_SALES_PASSWORD"])
        with sales_page.expect_request(lambda request: request.url == f"{base}/api/v1/me") as pending:
            sales_page.locator("#kc-login").click()
        sales_headers = {"Authorization": pending.value.header_value("authorization")}
        assert sales_page.request.get(f"{base}/api/v1/leads/export", headers=sales_headers).status == 403
        assert sales_page.request.get(f"{base}/api/v1/leads/{lead_id}", headers=sales_headers).status == 404
        assigned = page.request.patch(f"{base}/api/v1/leads/{lead_id}", headers=headers, data={
            "owner_actor_id": "2abaee19-9022-4a81-9324-000000000020",
        })
        assert assigned.ok and sales_page.request.get(f"{base}/api/v1/leads/{lead_id}", headers=sales_headers).status == 200
        removed = page.request.patch(f"{base}/api/v1/leads/{lead_id}", headers=headers, data={"owner_actor_id": None})
        assert removed.ok and sales_page.request.get(f"{base}/api/v1/leads/{lead_id}", headers=sales_headers).status == 404
    print("XLSX preview, explicit commit, concurrent deduplication, enrichment, stage correction and scoped export passed.")
