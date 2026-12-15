"""Verify persisted local candidate evidence, explicit promotion, rollback and download."""
import hashlib
import os
from pathlib import Path
from playwright.sync_api import expect, sync_playwright

settings = dict(
    line.split("=", 1)
    for line in Path(".env").read_text().splitlines()
    if line and not line.startswith("#") and "=" in line
)
base = os.getenv("APP_PUBLIC_URL", settings.get("APP_PUBLIC_URL", "http://localhost:3000"))

with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path=os.getenv("PLAYWRIGHT_CHROMIUM_EXECUTABLE"))
    page = browser.new_page()
    page.goto(base)
    page.get_by_role("button", name="Sign in", exact=True).click()
    page.locator("#username").fill("demo-cro")
    page.locator("#password").fill(settings["DEMO_CRO_PASSWORD"])
    with page.expect_request(lambda request: request.url == f"{base}/api/v1/me") as pending:
        page.locator("#kc-login").click()
    headers = {"Authorization": pending.value.header_value("authorization")}
    expect(page.get_by_role("heading", name="Outcome learning")).to_be_visible()

    versions_url = f"{base}/api/v1/learning/versions"
    def active():
        return {
            row["model_type"]: row["id"]
            for row in page.request.get(versions_url, headers=headers).json()["items"]
            if row["status"] == "ACTIVE"
        }

    originals = active()
    page.get_by_label("Observation cutoff").fill("2026-12-15")
    with page.expect_response(lambda response: response.url.endswith("/learning/runs")) as pending:
        page.get_by_role("button", name="Evaluate candidates").click()
    assert pending.value.status == 201, pending.value.status
    result = pending.value.json()
    assert result["evaluation"]["scoring"]["samples"] >= 50
    assert active() == originals

    skill = page.request.get(f"{base}/api/v1/learning/skill", headers=headers)
    assert skill.status == 200 and hashlib.sha256(skill.body()).hexdigest() == result["skill_hash"]
    assert b"@" not in skill.body() and b"distinct pre-outcome lead snapshots" in skill.body()

    promoted = []
    for kind, identifier in result["candidate_versions"].items():
        if identifier is None:
            continue
        eligible = result["evaluation"][kind]["eligible"]
        response = page.request.post(f"{versions_url}/{identifier}/promote", headers=headers)
        assert response.status == (200 if eligible else 409)
        if eligible:
            assert active()[kind] == identifier
            promoted.append(kind)
            restore = originals.get(kind)
            if restore is None:
                candidates = page.request.get(versions_url, headers=headers).json()["items"]
                restore = next(item["id"] for item in candidates if item["model_type"] == kind and item["status"] == "RETIRED")
            rolled_back = page.request.post(f"{versions_url}/{restore}/rollback", headers=headers)
            assert rolled_back.ok and active()[kind] == restore
        elif kind in originals:
            assert active()[kind] == originals[kind]
    assert promoted, "Seeded local data should support at least one eligible candidate."
    print(f"Evaluated {result['evaluation']['scoring']['samples']} outcomes, checked the skill hash, and promoted and restored: {', '.join(promoted)}.")
