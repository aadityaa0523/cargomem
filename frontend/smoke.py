"""Offline end-to-end checks for the built console. Run python frontend/smoke.py."""

import json
import re
import sys
import time
from contextlib import contextmanager
from email import policy
from email.parser import BytesParser
from pathlib import Path
from threading import Thread

import uvicorn
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import Page, expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.config import get_settings
from backend.main import app


@contextmanager
def serve_offline():
    # Clear cached provider settings before starting the isolated test server.
    settings = get_settings()
    settings.hindsight_api_key = ""
    settings.groq_api_key = ""
    settings.allow_fallback = True
    app.mount("/", StaticFiles(directory=ROOT / "frontend/dist", html=True))
    config = uvicorn.Config(app, host="127.0.0.1", port=0, log_level="error")
    with config.bind_socket() as sock:
        server = uvicorn.Server(config)
        thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 10
            while not server.started:
                if not thread.is_alive() or time.monotonic() >= deadline:
                    raise RuntimeError("Local smoke server did not start.")
                time.sleep(0.02)
            yield f"http://127.0.0.1:{sock.getsockname()[1]}"
        finally:
            server.should_exit = True
            thread.join(timeout=5)


def button(scope, label):
    return scope.get_by_role("button", name=re.compile(label, re.I)).first


def enter_tab(page, name):
    button(page.locator("nav"), name).click()


def close_modal(page):
    page.keyboard.press("Escape")
    expect(page.get_by_role("dialog")).to_have_count(0)


def download(page, trigger, extension):
    # The browser context owns the temporary download directory.
    with page.expect_download() as event:
        trigger.click()
    file = event.value
    assert file.suggested_filename.endswith(extension), file.suggested_filename
    return file.path().read_bytes()


def record(page, reason, hint):
    button(page, "record prior denial").click()
    dialog = page.get_by_role("dialog")
    submit = button(dialog, "save and recheck")
    expect(submit).to_be_disabled()
    dialog.locator(f'input[type=radio][value="{reason}"]').check()
    submit.click()
    expect(page.locator(".request:visible .addition")).to_contain_text(re.compile(hint, re.I))
    button(page, "test another lane").click()
    expect(page.locator(".controlResult:visible")).to_contain_text("no extra request")


def export_review(page):
    button(page, "open draft").click()
    dialog = page.get_by_role("dialog")
    text = dialog.locator("textarea").input_value()
    draft = download(page, button(dialog, "save .eml"), ".eml")
    message = BytesParser(policy=policy.default).parsebytes(draft)
    assert message["X-Unsent"] == "1" and not message["To"]
    assert "DGF-MAWB-771204" in message["Subject"]
    assert message.get_content().splitlines() == text.splitlines()
    data = json.loads(download(page, button(dialog, "audit json"), ".json"))
    assert data["synthetic"] and data["shipment"] == "DGF-MAWB-771204"
    assert data["operator_request"].splitlines() == text.splitlines()
    assert data["review"]["action"] in text and data["review"]["baseline"] in text
    assert data["review"]["matched"] and not data["review"]["live"]
    assert data["review"]["document"] and data["review"]["fact"]
    close_modal(page)
    return data


def test_judge_choices(page):
    expect(page.locator(".summaryV2 h1")).to_contain_text("Cold-chain")
    expect(button(page, "dispatch locked")).to_be_disabled()
    record(page, "clock", "UTC offset")
    clock = export_review(page)
    assert clock["review"]["lane"] != clock["control"]["lane"]
    assert not clock["control"]["matched"]
    assert not clock["verifier"]["approved_to_file"]
    assert "UTC offset" in clock["operator_request"]
    assert "serial number" not in clock["operator_request"]
    button(page, "attach csv").click()
    button(page, "test missing offset").click()
    expect(page.get_by_role("alert")).to_contain_text("UTC offset")
    close_modal(page)

    button(page, "new lane").click()
    record(page, "serial", "serial number")
    serial = export_review(page)
    assert serial["review"]["lane"] != clock["review"]["lane"]
    assert serial["review"]["baseline"] == clock["review"]["baseline"]
    assert "serial number" in serial["operator_request"]
    assert "UTC offset" not in serial["operator_request"]
    assert not serial["verifier"]["approved_to_file"]
    assert serial["packet"] == clock["packet"]
    # A new React tree must recover the added line from the same lane even
    # though the radio selection and the in-memory request draft are gone.
    page.reload()
    expect(page.locator(".request:visible .addition")).to_contain_text("serial number")
    restored = export_review(page)
    assert restored["review"]["lane"] == serial["review"]["lane"]
    assert restored["review"]["document"] == serial["review"]["document"]
    assert restored["review"]["action"] == serial["review"]["action"]
    print("PASS  Two denial reasons, lane isolation, unsent email and audit exports", flush=True)


def test_logger(page):
    button(page, "attach csv").click()
    dialog = page.get_by_role("dialog")
    button(dialog, "test missing serial").click()
    expect(dialog.get_by_role("alert")).to_contain_text("serial")
    csv = download(page, button(dialog, "download example"), ".csv")
    assert len(csv.splitlines()) == 42
    upload = dialog.locator("input[type=file]")

    def attach(content):
        upload.set_input_files({"name": "trace.csv", "mimeType": "text/csv", "buffer": content})

    attach(b"")
    expect(dialog.get_by_role("alert")).to_contain_text("non-empty")
    attach(b"bad,columns")
    expect(dialog.get_by_role("alert")).to_contain_text("columns")
    attach(csv)
    expect(dialog).to_have_count(0)
    expect(page.locator(".chart polyline")).to_have_count(1)
    expect(page.locator(".traceStats")).to_contain_text("90 min")
    expect(button(page, "review & sign")).to_be_enabled()
    audit = export_review(page)
    assert audit["verifier"]["approved_to_file"]
    assert audit["logger"]["peak_c"] == 14.8
    assert audit["logger"]["excursion_minutes"] == 90
    assert len(audit["logger"]["temperatures_c"]) == 41
    # A failed replacement leaves the last validated packet intact.
    button(page.locator(".logger"), "replace").click()
    attach(csv.replace(b"TT-HYD-204", b"OTHER-DEVICE", 1))
    expect(dialog.get_by_role("alert")).to_contain_text("changes logger serial")
    close_modal(page)
    assert export_review(page)["packet"] == audit["packet"]
    button(page, "remove csv").click()
    expect(button(page, "dispatch locked")).to_be_disabled()
    button(page, "attach csv").click()
    button(dialog, "use valid sample").click()
    button(page, "review & sign").click()
    dialog.locator("textarea").fill("Synthetic offline review")
    button(dialog, "simulate dispatch").click()
    expect(button(page, "^signed$")).to_be_disabled()
    print("PASS  Logger errors, CSV download and upload, chart, removal and sign-off", flush=True)


def test_replay(page):
    enter_tab(page, "memory replay")
    selector = page.get_by_label("Test shipment")
    expect(selector.locator("option")).to_have_count(4)
    for value, reason, hint in [
        ("scenario-1-maersk-water", "seal", "seal"),
        ("scenario-3-fedex-crush", "footprint", "overhead"),
        ("scenario-4-authority-defense", "waiver", "waiver"),
    ]:
        selector.select_option(value=value)
        record(page, reason, hint)
        expect(page.locator(".trace:visible blockquote")).to_contain_text(re.compile(hint, re.I))
    button(page, "return to claim").click()
    expect(button(page, "dispatch locked")).to_be_disabled()
    for label, phrase in [("Overrides", "48 hours"), ("Defense", "Redacted")]:
        toggle = button(page, label)
        if toggle.get_attribute("aria-expanded") != "true":
            toggle.click()
        expect(page.locator(".details")).to_contain_text(phrase)
    button(page, "view packet").click()
    expect(page.get_by_role("dialog")).not_to_contain_text("sk_live_")
    close_modal(page)
    button(page, "cold-chain excursion").click()
    expect(page.locator(".request:visible .addition")).to_contain_text("serial number")
    expect(page.locator(".traceStats")).to_contain_text("90 min")
    print("PASS  Replay across all shipments, switching, overrides, redaction and recall", flush=True)


def test_benchmark(page):
    enter_tab(page, "benchmark")
    report = json.loads(download(page, page.locator('a[href="/api/benchmark"]'), ".json"))
    rows = page.locator(".tableSheet tbody tr")
    expect(rows).to_have_count(report["dataset_size"])
    last = report["modes"][-1]["mode"]
    final = [c for c in report["cases"] if c["mode"] == last]
    page.get_by_label("Filter results by final mode").select_option(index=1)
    expect(rows).to_have_count(sum(not c["compliant"] for c in final))
    page.get_by_label("Filter results by final mode").select_option(index=0)
    carrier = next(c["carrier"] for c in final if "DHL" in c["carrier"])
    page.get_by_label("Filter carrier").select_option(label=carrier)
    expect(rows).to_have_count(sum(c["carrier"] == carrier for c in final))
    # Display the frozen cloud results without ever running a live evaluation.
    trials = page.locator(".trials")
    for run in ("first", "recheck", "fresh"):
        page.get_by_label("Cloud trial").select_option(value=run)
        link = trials.locator(f'a[href="/api/trials/{run}"]')
        saved = json.loads(download(page, link, ".json"))
        expect(trials.locator("tbody tr")).to_have_count(saved["summary"]["scenarios"])
        trials.locator("tbody button").first.click()
        expect(page.get_by_role("dialog")).to_contain_text(saved["trials"][0]["lane"])
        close_modal(page)
    print("PASS  Evaluation filters, exports and all three saved trial reports", flush=True)


def test_custom(page):
    enter_tab(page, "claims desk")
    page.get_by_label("Search claims").fill("solar")
    expect(page.locator(".queueItem:visible")).to_have_count(1)
    button(page, "clear search").click()
    button(page.locator("header"), "new claim").click()
    dialog = page.get_by_role("dialog")
    fields = dict(carrier="Test", type="Broken seal", hours="0", amount="300", evidence="photos")
    for name, text in fields.items():
        dialog.locator(f'[name="{name}"]').fill(text)
    button(dialog, "review claim").click()
    expect(page.locator(".summaryV2 h1")).to_have_text("Broken seal")
    expect(page.locator(".timeLine")).to_contain_text("0h")
    expect(button(page, "dispatch locked")).to_be_disabled()
    button(page.locator("header"), "session settings").click()
    button(dialog, "reset demo session").click()
    expect(page.locator(".queueItem:visible")).to_have_count(4)
    expect(button(page, "attach csv")).to_be_enabled()
    expect(button(page, "record prior denial")).to_be_enabled()
    print("PASS  Search, custom intake, blocked dispatch, reset", flush=True)


def test_responsive(page):
    for width in (1440, 1280, 1142, 940, 802, 768, 390, 360):
        page.set_viewport_size({"width": width, "height": 844})
        for name in ("claims desk", "memory replay", "benchmark"):
            enter_tab(page, name)
            actual = page.evaluate("document.body.scrollWidth")
            assert actual == width, (width, name, actual)
    enter_tab(page, "claims desk")
    button(page, "claim queue").click()
    button(page.get_by_role("dialog"), "water-damaged pallet").click()
    expect(button(page, "review & sign")).to_be_enabled()
    button(page, "claim queue").click()
    button(page.get_by_role("dialog"), "cold-chain excursion").click()
    record(page, "clock", "UTC offset")
    expect(button(page, "dispatch locked")).to_be_disabled()
    print("PASS  Eight viewport widths, mobile selection and judge interaction", flush=True)


def run(page: Page, url: str):
    errors = []
    requests = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda r: requests.append(r.post_data_json) if r.url.endswith("/api/replay") else None)
    page.set_default_timeout(6500)
    page.goto(url)
    health = page.request.get(url + "/api/health").json()
    assert not health["hindsight_configured"] and not health["groq_configured"]
    page.evaluate("document.fonts.ready")
    test_judge_choices(page)
    test_logger(page)
    test_replay(page)
    test_benchmark(page)
    test_custom(page)
    test_responsive(page)
    assert any(r["action"] == "learn" for r in requests)
    assert all("reason" not in r for r in requests if r["action"] == "review")
    assert not errors, errors


if __name__ == "__main__":
    with serve_offline() as origin, sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        try:
            run(browser.new_page(viewport={"width": 1440, "height": 810}), origin)
        finally:
            browser.close()
    print("All browser checks passed")
