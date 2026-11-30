"""Browser test of the main flows, against a running app (docker compose up).

    uv run --no-project --with playwright python e2e/main_flows.py [base_url] [screenshot_dir]

Checker -> owner signs up -> adds two employees -> invites one -> runs semi-monthly payroll
(cutoff 1 then cutoff 2) -> approves -> the employee accepts the invite and sees the payslip.
Uses the Edge or Chrome already installed (channel), so no browser download is needed.
"""

import sys
import time
from pathlib import Path

from playwright.sync_api import Page, expect, sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"
SHOTS = Path(sys.argv[2] if len(sys.argv) > 2 else "e2e-screenshots")
SHOTS.mkdir(exist_ok=True)
STAMP = int(time.time())


def shot(page: Page, name: str) -> None:
    page.screenshot(path=str(SHOTS / f"{name}.png"), full_page=True)


def run(page: Page) -> None:
    errors: list[str] = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)

    # 1. Public checker: 25,000 a month -> 22,611.20 take-home.
    page.goto(BASE)
    expect(page.get_by_text("₱22,611.20").first).to_be_visible(timeout=10_000)
    page.get_by_role("radio", name="Daily rate").click()
    expect(page.get_by_text("₱391.25")).to_be_visible()  # PhilHealth via DOLE 600 x 313 / 12
    shot(page, "1-checker")

    # 2. Owner signs up (semi-monthly is the default).
    page.get_by_role("button", name="Start payroll for my business").click()
    page.get_by_label("Business name").fill("Karinderya ni Aling Nena")
    page.get_by_label("Your email").fill(f"owner{STAMP}@example.com")
    page.get_by_label("Password").fill("correct horse battery")
    page.get_by_role("button", name="Create my business").click()
    expect(page.get_by_role("heading", name="Add your team to start")).to_be_visible()

    # 3. Add a monthly-rate and a daily-rate employee.
    page.get_by_role("button", name="Add an employee").click()
    for name, kind, rate in [
        ("Juan dela Cruz", "Monthly rate", "25000"),
        ("Ana Reyes", "Daily rate", "600"),
    ]:
        page.get_by_label("Full name").fill(name)
        page.get_by_role("radio", name=kind).click()
        page.locator("label", has_text="Rate per").locator("input").fill(rate)
        page.get_by_label("Hired on").fill("2026-01-05")
        page.get_by_role("button", name="Save employee").click()
        expect(page.get_by_text(name)).to_be_visible()
        if name == "Juan dela Cruz":
            page.get_by_role("button", name="Add an employee").click()
    shot(page, "2-team")

    # 4. Invite Juan and keep the link.
    page.locator("li", has_text="Juan dela Cruz").get_by_role("button", name="Invite").click()
    invite_url = page.locator("p.font-mono").inner_text()
    assert "/invite/" in invite_url, invite_url

    # 5. Payroll: cutoff 1 for November 2026.
    page.get_by_role("radio", name="Payroll").click()
    page.get_by_role("button", name="Start payroll").click()
    page.get_by_label("Month").fill("2026-11")
    page.get_by_role("radio", name="1st to 15th").click()
    page.get_by_label("Pay date").fill("2026-11-15")
    page.get_by_role("button", name="Start this payroll").click()
    page.get_by_label("Days worked by Ana Reyes").fill("12")
    page.get_by_role("button", name="Compute payslips").click()
    expect(page.get_by_text("Needs approval").first).to_be_visible()
    page.get_by_role("button", name="Approve payroll").click()
    expect(page.get_by_text("Approved").first).to_be_visible()

    # 6. Cutoff 2: contributions for the whole month come out here.
    page.get_by_role("button", name="All payroll").click()
    page.get_by_role("button", name="Start payroll").click()
    page.get_by_label("Month").fill("2026-11")
    page.get_by_role("radio", name="16th to month end").click()
    page.get_by_label("Pay date").fill("2026-11-30")
    page.get_by_role("button", name="Start this payroll").click()
    page.get_by_label("Days worked by Ana Reyes").fill("11")
    page.get_by_role("button", name="Compute payslips").click()
    page.get_by_text("Juan dela Cruz").click()  # open the breakdown
    expect(page.get_by_text("₱10,423.80").first).to_be_visible()  # same as the API test
    shot(page, "3-run-review")
    page.get_by_role("button", name="Approve payroll").click()
    expect(page.get_by_text("Approved").first).to_be_visible()

    page.get_by_role("radio", name="Activity").click()
    expect(page.get_by_text("Approved a payroll").first).to_be_visible()
    shot(page, "4-activity")
    page.set_viewport_size({"width": 375, "height": 800})
    assert page.evaluate("document.documentElement.scrollWidth") <= 375, (
        "owner view scrolls sideways"
    )
    shot(page, "4b-owner-phone")
    page.set_viewport_size({"width": 1280, "height": 800})
    page.get_by_role("button", name="Log out").click()

    # 7. Juan accepts the invite and sees his latest payslip.
    page.goto(invite_url)
    page.get_by_label("Email").fill(f"juan{STAMP}@example.com")
    page.get_by_label("Password").fill("employee password")
    page.get_by_role("button", name="Join").click()
    expect(page.get_by_role("heading", name="Paid Nov 30, 2026")).to_be_visible()
    expect(page.get_by_text("₱10,423.80").first).to_be_visible()
    shot(page, "5-employee")

    # 8. Phone width: no sideways scrolling.
    page.set_viewport_size({"width": 375, "height": 800})
    assert page.evaluate("document.documentElement.scrollWidth") <= 375
    shot(page, "6-employee-phone")

    # The "am I logged in?" refresh call answers 401 when logged out; that is expected.
    errors = [e for e in errors if "status of 401" not in e]
    assert not errors, f"console errors: {errors}"


with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    try:
        run(browser.new_page(ignore_https_errors=True))  # local Caddy uses its own certificate
        print("main flows: OK")
    finally:
        browser.close()
