"""Exercise the local browser and client-credentials flows with synthetic accounts."""
import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

config = dict(
    line.split("=", 1)
    for line in Path(".env").read_text().splitlines()
    if line and not line.lstrip().startswith("#") and "=" in line
)
base = os.getenv("APP_PUBLIC_URL", config.get("APP_PUBLIC_URL", "http://localhost:3000"))
assigned = "2abaee19-9022-4a81-9324-000000000040"
unassigned = "2abaee19-9022-4a81-9324-000000000041"
different_workspace = "2abaee19-9022-4a81-9324-000000000042"


def sign_in(browser, username, password, role, visible_leads):
    with browser.new_context() as context:
        page = context.new_page()
        page.goto(base)
        page.get_by_role("button", name="Sign in", exact=True).click()
        page.locator("#username").fill(username)
        page.locator("#password").fill(password)
        with page.expect_request(lambda request: request.url == f"{base}/api/v1/me") as pending:
            page.locator("#kc-login").click()
        headers = {"Authorization": pending.value.header_value("authorization")}
        expect(page.get_by_text(role, exact=True)).to_be_visible()
        expect(page.get_by_text("Demo Assigned Lead", exact=True)).to_be_visible()
        unassigned_row = page.get_by_text("Demo Unassigned Lead", exact=True)
        if visible_leads == 2:
            expect(unassigned_row).to_be_visible()
        else:
            expect(unassigned_row).to_have_count(0)
        assert page.request.get(f"{base}/api/v1/leads/{assigned}", headers=headers).status == 200
        expected_status = 200 if visible_leads == 2 else 404
        assert page.request.get(f"{base}/api/v1/leads/{unassigned}", headers=headers).status == expected_status
        assert page.request.get(f"{base}/api/v1/leads/{different_workspace}", headers=headers).status == 404
        persisted = page.evaluate(
            "Object.values(localStorage).concat(Object.values(sessionStorage)).join(' ')"
        )
        assert headers["Authorization"].removeprefix("Bearer ") not in persisted
        return page.request.get(f"{base}/api/v1/me", headers=headers).json()["permissions"]


with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path=os.getenv("PLAYWRIGHT_CHROMIUM_EXECUTABLE"))
    cro = sign_in(browser, "demo-cro", config["DEMO_CRO_PASSWORD"], "Chief Revenue Officer", 2)
    marketing = sign_in(browser, "demo-marketing", config["DEMO_MARKETING_PASSWORD"], "Marketing Operations", 2)
    sales = sign_in(browser, "demo-sales", config["DEMO_SALES_PASSWORD"], "Sales Representative", 1)
    assert "approvals:write" in cro and "imports:write" not in cro
    assert "imports:write" in marketing and "approvals:write" not in marketing
    assert "analytics:read" not in sales
    client = playwright.request.new_context()
    try:
        token_route = f"{base}/identity/realms/leadmaxx/protocol/openid-connect/token"
        denied = client.post(token_route, form={
            "grant_type": "client_credentials",
            "client_id": "leadmaxx-analytics",
            "client_secret": "invalid",
        })
        assert denied.status == 401
        token = client.post(token_route, form={
            "grant_type": "client_credentials",
            "client_id": "leadmaxx-analytics",
            "client_secret": config["DEMO_ANALYTICS_SECRET"],
        })
        assert token.status == 200
        payload = token.json()
        assert {"leadmaxx", "leads:read", "analytics:read", "planner:read"} <= set(payload["scope"].split())
        assert "crm:write" not in payload["scope"].split()
        headers = {"Authorization": f"Bearer {payload['access_token']}"}
        assert client.get(f"{base}/api/v1/me", headers=headers).status == 403
        assert client.get(f"{base}/api/v1/leads", headers=headers).status == 403
        assert client.get(f"{base}/api/v1/me").status == 401
        assert client.get(f"{base}/identity/admin/").status == 404
    finally:
        client.dispose()
    print("Three browser role logins, workspace isolation, and machine-token checks passed.")
