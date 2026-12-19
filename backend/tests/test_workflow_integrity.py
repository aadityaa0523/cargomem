"""Checks for evidence boundaries, CSV remediation and claim context isolation."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from backend.agents import workflow
from backend.agents.logger_csv import read_logger_csv
from backend.config import get_settings
from backend.main import app
from backend.memory import client as memory
from backend.models.schemas import AdjudicateRequest


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "hindsight_api_key", "")
    monkeypatch.setattr(settings, "groq_api_key", "")
    monkeypatch.setattr(settings, "allow_fallback", True)
    monkeypatch.setattr(workflow, "PACKET_CACHE", {})
    monkeypatch.setattr(workflow, "DISPATCH_LOG", {})


def sample(temperatures=(5.5, 8, 14.8, 1.5, 2)):
    start = datetime(2026, 10, 2, 13, tzinfo=timezone(timedelta(hours=5, minutes=30)))
    rows = ["timestamp,temperature_c,logger_serial"]
    for i, temperature in enumerate(temperatures):
        stamp = (start + timedelta(minutes=i * 15)).isoformat()
        rows.append(f"{stamp},{temperature},EXAMPLE-2425")
    return "\r\n".join(rows)


def test_repair_is_a_new_packet_and_does_not_unlock_the_old_one():
    client = TestClient(app)
    request = {"scenario_id": workflow.LOGGER_SCENARIO}
    initial = client.post("/api/adjudicate", json=request).json()
    assert initial["logger_report"] is None
    assert not initial["cargomem"]["verifier"]["approved_to_file"]
    assert initial["value_protected_usd"] == 0
    response = client.post("/api/adjudicate", json={**request, "logger_csv": "\ufeff" + sample()})
    assert response.status_code == 200
    repaired = response.json()
    assert repaired["logger_report"] == {
        "readings": 5, "serial": "EXAMPLE-2425", "peak_c": 14.8, "excursion_minutes": 30,
        "temperatures_c": [5.5, 8, 14.8, 1.5, 2],
        "start": "2026-10-02T13:00:00+05:30", "end": "2026-10-02T14:00:00+05:30",
    }
    assert repaired["cargomem"]["verifier"]["approved_to_file"]
    assert repaired["stateless"]["simulated_carrier_outcome"] == "APPROVED"
    assert "30 minutes" in repaired["cargomem"]["verifier"]["rationale"]
    assert "Clause 5.3" in repaired["cargomem"]["draft"]["cited_clauses"][0]
    assert not repaired["cargomem"]["extraction"]["missing_evidence"]
    assert "missing logger" not in repaired["title"].lower()
    assert repaired["human_approval_required"]
    assert not workflow.DISPATCH_LOG
    for packet, expected in ((initial, False), (repaired, True)):
        signed = client.post("/api/approve-dispatch", json={**request, "packet_id": packet["packet_id"]})
        assert signed.json()["dispatched"] is expected
    # Reviewing the fixture again must never reuse the previous attachment.
    assert client.post("/api/adjudicate", json=request).json()["logger_report"] is None


@pytest.mark.parametrize(("bad", "message"), [
    ("", "columns"),
    (sample().replace("logger_serial", "timestamp"), "columns"),
    (sample().replace("13:15:00", "13:00:00", 1), "15-minute"),
    (sample().replace("13:15:00", "13:45:00", 1), "15-minute"),
    (sample().replace("+05:30", "", 1), "UTC offset"),
    (sample().replace("+05:30", "+05:70", 1), "UTC offset"),
    (sample().replace("2026-10", "2026-15", 1), "invalid date"),
    (sample().replace("EXAMPLE-2425", "ANOTHER", 1), "changes logger serial"),
    (sample().replace("EXAMPLE-2425", "", 1), "valid logger serial"),
    (sample().replace("5.5", "nan", 1), "finite numeric"),
    (sample().replace("5.5", "1e999", 1), "finite numeric"),
    (sample((3, 4, 5, 6)), "five readings"),
    (sample([4] * 2001), "2,000"),
    ("x" * 150001, "150 KB"),
    (sample() + "\r\nbad", "three fields"),
    (sample() + '\r\n"bad', "Malformed"),
], ids=[
    "empty", "wrong-header", "duplicate", "gap", "offset-missing", "offset-invalid", "date-invalid",
    "mixed-device", "no-serial", "nan", "infinite", "short", "too-many-rows", "too-large",
    "wrong-width", "bad-quoting",
])
def test_bad_trace_rejected_before_any_provider_call(bad, message, monkeypatch):
    runner = MagicMock()
    monkeypatch.setattr(workflow, "HardenedGroqRunner", runner)
    r = TestClient(app).post(
        "/api/adjudicate", json={"scenario_id": workflow.LOGGER_SCENARIO, "logger_csv": bad}
    )
    assert r.status_code == 400
    assert message in r.json()["detail"]
    runner.assert_not_called()


def test_trace_restricted_to_cold_chain():
    with pytest.raises(ValueError, match="DHL"):
        workflow.adjudicate_split(AdjudicateRequest(scenario_id="scenario-1-maersk-water", logger_csv=sample()))


def test_boundary_readings_and_final_peak_do_not_prove_exposure():
    trace = sample((2, 8, 2, 8, 9))
    result = workflow.adjudicate_split(AdjudicateRequest(scenario_id=workflow.LOGGER_SCENARIO, logger_csv=trace))
    assert result.logger_report.peak_c == 9
    assert result.logger_report.excursion_minutes == 0
    assert not result.cargomem.verifier.approved_to_file
    assert "No full interval" in result.cargomem.verifier.rationale
    assert "Attach the raw" not in str(result.cargomem.verifier.required_remediations)


def test_compare_absolute_time_when_timezone_changes():
    text = sample().replace("13:15:00+05:30", "07:45:00Z")
    assert read_logger_csv(text).readings == 5


def test_no_raw_readings_or_serial_in_provider_prompts(monkeypatch):
    prompts = []

    def structured(**kwargs):
        prompts.append(kwargs["user_prompt"])
        return kwargs["fallback_fn"](), 0, "fallback"

    def reflect(**kwargs):
        prompts.append(kwargs["query"])
        return SimpleNamespace(text=""), [], 1

    monkeypatch.setattr(workflow, "HardenedGroqRunner", lambda: SimpleNamespace(run_structured=structured))
    monkeypatch.setattr(workflow, "reflect_adjudication", reflect)
    workflow.adjudicate_split(AdjudicateRequest(scenario_id=workflow.LOGGER_SCENARIO, logger_csv=sample()))
    assert len(prompts) == 3
    for text in prompts:
        assert "EXAMPLE-2425" not in text
        assert "2026-10-02" not in text
        assert "WITHOUT attaching" not in text
        assert "Missing Logger" not in text
        assert "30 minutes" in text


@pytest.mark.parametrize(("carrier", "category", "negative", "required"), [
    ("Maersk", "Water", "No VCI or desiccant. Missing gate scan.", ["4.4", "1.3"]),
    ("DHL", "Thermal", "Missing TempTale CSV", ["5.3"]),
    ("FedEx", "Crush", "No 4-sided signs. Original packaging was not retained.", ["6.2", "8.1"]),
])
def test_unverified_custom_evidence_never_turns_into_proof(carrier, category, negative, required):
    result = workflow.adjudicate_split(AdjudicateRequest(
        carrier=carrier, claim_type=category, attached_evidence=[negative], ops_notes=negative,
        hours_since_delivery=80, image_base64="test-only",
    ))
    for side in [result.stateless, result.cargomem]:
        assert not side.extraction.packaging_compliant
        assert not side.verifier.approved_to_file
        assert side.simulated_carrier_outcome == "BLOCKED_PRE_DISPATCH"
        assert "verified" not in " ".join(side.extraction.visual_findings).lower()
    missing = " ".join(result.cargomem.extraction.missing_evidence)
    assert all(f"Clause {clause}" in missing for clause in required)
    assert "manual review" in missing.lower()
    assert "Photo supplied for human review only" in result.cargomem.extraction.visual_findings


@pytest.mark.parametrize("carrier", ["maersk", "dhl", "fedex"])
def test_replay_records_cannot_enter_normal_claims(monkeypatch, carrier):
    client = MagicMock()
    category = {"maersk": "water", "dhl": "coldchain", "fedex": "crush"}[carrier]
    tags = [f"carrier:{carrier}", f"claim:{category}"]
    legitimate = SimpleNamespace(document_id="claim-hist-001", text="Carrier history", tags=tags)
    replay = SimpleNamespace(document_id="training-denial-123", text="Private lane", tags=["training-lane:123"])
    client.recall.return_value.results = [replay, legitimate]
    client.reflect.return_value = SimpleNamespace(
        text="Private lane synthesis", based_on=SimpleNamespace(memories=[legitimate, replay])
    )
    client.search_knowledge_bank.return_value.results = []
    client.list_mental_models.return_value.items = []
    monkeypatch.setattr(memory, "get_hindsight_client", lambda: client)
    fixture = next(s for s in workflow.load_scenarios() if carrier in s["carrier"].lower())
    result = workflow.adjudicate_split(AdjudicateRequest(scenario_id=fixture["scenario_id"]))
    for method in (client.recall, client.reflect):
        assert method.call_args.kwargs["tags_match"] == "all_strict"
        assert method.call_args.kwargs["tags"] == tags
    assert result.hindsight_inspector.recalled_experiences[0].text == "Carrier history"
    assert "Private lane" not in result.model_dump_json()
