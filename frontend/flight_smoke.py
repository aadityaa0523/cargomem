"""Offline flight checks against the built UI. Run python frontend/flight_smoke.py."""

import re

from playwright.sync_api import Page, Route, expect, sync_playwright

from smoke import button, serve_offline


def check_layout(page: Page):
    for width in (360, 768, 1366):
        page.set_viewport_size({"width": width, "height": 844})
        actual = page.evaluate(
            "Math.max(document.body.scrollWidth, document.documentElement.scrollWidth)"
        )
        assert actual <= width, (width, actual)


def check_requests(calls):
    assert [c["action"] for c in calls] == ["review"] * 3 + ["learn"] * 2 + ["review"] * 3, calls
    before, writes, after = calls[:3], calls[3:5], calls[5:]
    lanes = {c["lane"] for c in before}
    assert len(lanes) == 3 and {c["lane"] for c in after} == lanes, calls
    written = {c["lane"] for c in writes}
    assert len(written) == 2 and written < lanes, writes
    assert {c["reason"] for c in writes} == {"clock", "serial"}, writes
    assert {c["scenario_id"] for c in calls} == {"scenario-2-dhl-coldchain"}, calls
    for review in before + after:
        assert set(review) == {"lane", "scenario_id", "action"}, review
    return lanes


def run(page: Page, origin: str):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_default_timeout(6500)
    # Let the independent claims desk finish its initial review before recording.
    page.goto(origin + "/#flight", wait_until="networkidle")
    page.evaluate("document.fonts.ready")
    check_layout(page)
    passed = page.get_by_text(re.compile(r"3 of 3 verified", re.I))
    calls = []
    injected = []

    corrupt = False

    def replay(route: Route):
        payload = route.request.post_data_json
        calls.append(payload)
        # The blank lane can appear anywhere in the final three requests.
        written = {c["lane"] for c in calls if c["action"] == "learn"}
        if corrupt and payload["action"] == "review" and written and payload["lane"] not in written:
            response = route.fetch()
            result = response.json()
            assert not result["matched"] and result["fact_count"] == 0, result
            result.update(
                matched=True,
                fact_count=1,
                fact="Missing UTC offset.",
                fact_id="injected",
                document="training-denial-" + payload["lane"],
                action="Request a timestamp export with the UTC offset.",
            )
            injected.append(payload["lane"])
            route.fulfill(response=response, json=result)
        else:
            route.continue_()

    page.route("**/api/replay", replay)
    button(page, "Shuffle histories").click()
    button(page, "Run flight test").click()
    expect(passed).to_be_visible()
    first = check_requests(calls)
    check_layout(page)

    button(page, "New test").click()
    expect(passed).to_be_hidden()
    calls.clear()
    corrupt = True
    button(page, "Run flight test").click()
    expect(page.get_by_text(re.compile(r"2 of 3 verified", re.I))).to_be_visible()
    expect(page.get_by_text("Mismatch", exact=True)).to_be_visible()
    expect(passed).to_be_hidden()
    second = check_requests(calls)
    assert first.isdisjoint(second), (first, second)
    assert len(injected) == 1, injected
    assert not errors, errors


if __name__ == "__main__":
    with serve_offline() as origin, sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        try:
            run(browser.new_page(viewport={"width": 1366, "height": 844}), origin)
        finally:
            browser.close()
    print("PASS  Blind flight reviews, fresh lanes, responsive layout and contaminated control")
