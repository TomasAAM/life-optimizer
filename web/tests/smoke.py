"""Read-only browser smoke check for a locally served Pages build."""

import os
from pathlib import Path

from playwright.sync_api import sync_playwright


def main() -> None:
    """Check navigation, layout, chart controls and the static data boundary.

    Examples
    --------
    python web/tests/smoke.py
    """
    with sync_playwright() as driver:
        browser = driver.chromium.launch(executable_path=os.environ.get("CHROME_PATH"))
        try:
            for width in (390, 1366):
                page = browser.new_page(viewport={"width": width, "height": 900})
                errors = []
                requests = []
                page.on("request", lambda request: requests.append((request.method, request.url)))
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(os.environ["SPLIT_PREVIEW"], wait_until="networkidle")
                page.locator(".hero").wait_for(timeout=5000)
                assert not page.locator('a[href="#Athlete"], form, input[type=password]').count()
                assert page.evaluate("""async () => {
                    const data = await (await fetch("./training.json")).json();
                    return Array.isArray(data.entries) && !("connection" in data)
                        && !("routine_log" in data) && !("training_drafts" in data);
                }""")
                page.screenshot(path=str(Path("web") / f"preview-{width}.png"))
                for title in ("Overview", "Training", "Running", "HYROX", "Strength",
                              "Recovery", "History"):
                    page.locator("nav").get_by_text(title, exact=True).click()
                    page.get_by_role("heading", level=1, name=title).wait_for()
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), title
                    if title == "Training":
                        page.get_by_label("Previous week").click()
                        page.get_by_label("Next week").click()
                        if page.locator(".season").count():
                            page.get_by_text("Expand all", exact=True).click()
                            days = page.locator(".season-day")
                            assert days.count() == 7 * page.locator(".season-week").count()
                            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                            title = days.last.locator("span").nth(1).inner_text()
                            days.last.click()
                            assert title in page.locator("#session h2").last.inner_text()
                            page.get_by_text("Collapse all", exact=True).click()
                        pick = page.get_by_label("Go to date")
                        pick.fill("2026-12-22")
                        guide = page.locator("#session .brief")
                        assert "Recovery week" in guide.inner_text()
                        guide.locator("summary").click()
                        assert guide.locator(".ledger").count() == 7
                        assert guide.locator(".volume .selected").count() == 1
                        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                        hero = page.locator(".hero").inner_text()
                        if "min other activity" in hero:
                            assert "min running" in hero
                        guide.locator("summary").click()
                        page.locator("#session .timeline .routine summary").first.click()
                        assert page.get_by_role("link", name="Bupa · 5 min").is_visible()
                        assert not page.locator(".routine-log").count()
                        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                        pick.fill("2026-12-23")
                        bouts = page.locator(".timeline .bout")
                        assert bouts.count() == 3
                        page.locator(".timeline").screenshot(
                            path=str(Path("web") / f"preview-timeline-{width}.png")
                        )
                        morning, later, evening = [bouts.nth(i) for i in range(3)]
                        assert "MORNING" in morning.inner_text().upper()
                        assert "Optional" in morning.inner_text()
                        assert "Gym preparation" in morning.inner_text()
                        assert "Stop on arching" in morning.inner_text()
                        assert morning.locator(".dose").count() == 3
                        assert "40 min easy" not in morning.inner_text()
                        assert "5–7 min" in later.inner_text()
                        assert "40 min easy" in later.inner_text()
                        assert "Optional" not in later.inner_text()
                        assert "Evening mobility" in evening.inner_text()
                        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                        pick.fill("2027-01-11")
                        assert bouts.count() == 1
                        assert bouts.locator(".stage").count() == 3
                        pick.fill("2027-03-06")
                        assert bouts.count() == 1
                        assert bouts.locator(".dose").count() == 16
                        assert "Santiago race preparation" in page.locator("#session").inner_text()
                    if title == "Running":
                        page.get_by_label("Running surface").select_option("running")
                        page.get_by_label("Period").select_option("4")
                    if title == "HYROX":
                        page.get_by_text("69:20", exact=True).wait_for()
                        page.get_by_label("ski_erg").fill("300")
                        page.get_by_text("70:20", exact=True).wait_for()
                assert page.get_by_role("alert").count() == 0
                page.evaluate("async () => { await navigator.serviceWorker.ready }")
                page.context.set_offline(True)
                page.goto(os.environ["SPLIT_PREVIEW"] + "#Overview")
                page.reload()
                page.locator(".hero").wait_for(timeout=5000)
                page.context.set_offline(False)
                assert not page.locator('a[href="#Athlete"], form, input[type=password]').count()
                assert all(method == "GET" and url.startswith(os.environ["SPLIT_PREVIEW"])
                           for method, url in requests), requests
                assert not errors, errors
                print(width, "passed online and offline")
                page.close()
        finally:
            browser.close()


if __name__ == "__main__":
    main()
