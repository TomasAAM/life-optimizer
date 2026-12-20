"""Exercise the owner UI with isolated mock responses and no external requests."""

import os
from urllib.parse import urlparse

from playwright.sync_api import Route, sync_playwright


def main() -> None:
    """Verify the protected form and approval flow with a fake account.

    Examples
    --------
    python web/tests/owner.py
    """
    origin = os.environ["SPLIT_PREVIEW"]
    saved = []
    approvals = []
    routines = {}

    def respond(route: Route) -> None:
        request = route.request
        path = urlparse(request.url).path
        if request.url.startswith(origin):
            route.continue_()
            return
        if request.method == "OPTIONS":
            route.fulfill(status=204)
        elif path.endswith("/token"):
            route.fulfill(json={
                "access_token": "mock", "refresh_token": "mock", "expires_in": 3600,
                "token_type": "bearer", "user": {"id": "athlete"},
            })
        elif path.endswith("/is_training_owner"):
            route.fulfill(json=True)
        elif path.endswith("/routine_log"):
            if request.method == "POST":
                body = request.post_data_json
                routines[body["day"]] = body
                route.fulfill(status=204)
            else:
                route.fulfill(json=[v for k, v in routines.items() if k in request.url])
        elif path.endswith("/athlete_entries"):
            if request.method == "POST":
                saved.append(request.post_data_json)
            route.fulfill(json=saved)
        elif path.endswith("/training_drafts"):
            route.fulfill(json=[{
                "week_start": "2035-01-01", "digest": "sample",
                "proposal": {"header": {"rationale": "Test"}, "sessions": []},
            }])
        elif path.endswith("/approve_training_draft"):
            approvals.append(request.post_data_json)
            route.fulfill(status=204)
        else:
            route.abort()

    with sync_playwright() as driver:
        browser = driver.chromium.launch(executable_path=os.environ.get("CHROME_PATH"))
        try:
            page = browser.new_page(service_workers="block", viewport={"width": 390, "height": 860})
            page.set_default_timeout(4500)
            page.route("**/*", respond)
            page.goto(origin + "#Athlete", wait_until="networkidle")
            page.get_by_label("Email").fill("owner@example.invalid")
            page.get_by_label("Password").fill("local-fixture-only")
            page.get_by_role("button", name="Sign in").click()
            page.get_by_label("Date", exact=True).fill("2026-12-16")
            page.get_by_label("Day effort").fill("7")
            page.get_by_label("Body check").select_option("none")
            execution = page.get_by_label("Execution")
            assert execution.count() > 1
            for element in execution.all():
                element.select_option("planned")
            for field, choice in [
                ("Reps left", "3"), ("Technique", "solid"), ("Pain", "none"),
                ("Next morning", "ok"),
            ]:
                for element in page.get_by_label(field, exact=True).all():
                    element.select_option(choice)
            invalid = page.locator("form :invalid").evaluate_all(
                "els => els.map(el => el.parentElement.innerText.slice(0, 35))"
            )
            assert not invalid, invalid
            page.get_by_role("button", name="Save public entry").click()
            page.get_by_text("Saved to the public training log.").wait_for()
            assert any(i.get("rir") == "3" for i in saved[0]["body"]["items"].values())
            page.get_by_text("2035-01-01 · Pending review").click()
            page.on("dialog", lambda dialog: dialog.accept())
            page.get_by_role("button", name="Approve this week").click()
            page.get_by_text("Week approved.", exact=False).wait_for()
            assert approvals == [{"reviewed_digest": "sample"}]
            page.locator("nav").get_by_text("Training", exact=True).click()
            pick = page.get_by_label("Go to date")
            pick.fill("2026-12-22")
            core = page.get_by_role("checkbox", name="A · Core and glutes")
            core.check()
            page.get_by_label("Pain during routines").select_option("mild")
            page.get_by_label("Private note").fill("private fixture")
            page.get_by_text("Save private check-in").click()
            page.get_by_text("Saved privately.").wait_for()
            assert routines["2026-12-22"]["completed"] == ["core"]
            assert len(saved) == 1 and "private fixture" not in str(saved)
            pick.fill("2026-12-23")
            assert page.get_by_label("Private note").input_value() == ""
            pick.fill("2026-12-22")
            assert core.is_checked()
            assert page.get_by_label("Private note").input_value() == "private fixture"
            assert page.get_by_label("Pain during routines").input_value() == "mild"
            print("Mock owner check-out and approval passed")
        finally:
            browser.close()


if __name__ == "__main__":
    main()
