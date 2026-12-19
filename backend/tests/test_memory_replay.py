from types import SimpleNamespace
from unittest.mock import MagicMock
from inspect import signature

import pytest
from fastapi.testclient import TestClient
from hindsight_client import Hindsight
from hindsight_client_api.models.recall_response import RecallResponse
from hindsight_client_api.models.retain_response import RetainResponse

from backend import main
from backend.config import get_settings
from backend.memory.replay import DHL, SCENARIOS


LANE = "a1b2c3d4e5f6"


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setattr(get_settings(), "hindsight_api_key", "")
    main.rehearsal.clear()
    with TestClient(main.app) as client:
        yield client
    main.rehearsal.clear()


@pytest.fixture
def cloud(monkeypatch, api):
    monkeypatch.setattr(get_settings(), "hindsight_api_key", "mock")
    client = MagicMock()
    monkeypatch.setattr(main, "get_hindsight_client", lambda: client)
    return client


def post(api, action="review", scenario_id=DHL, lane=LANE, **kwargs):
    return api.post(
        "/api/replay", json=dict(action=action, lane=lane, scenario_id=scenario_id, **kwargs)
    )


def test_options_match_real_shipment_ids_and_hide_advice(api):
    expected = {s["scenario_id"] for s in api.get("/api/scenarios").json()["scenarios"]}
    scenarios = api.get("/api/replay/options").json()["scenarios"]
    assert {s["scenario_id"] for s in scenarios} == expected
    for scenario in scenarios:
        assert len(scenario["reasons"]) == 2
        assert all(set(reason) == {"id", "label"} for reason in scenario["reasons"])
        assert api.get("/api/contracts/" + scenario["contract"]).status_code == 200


@pytest.mark.parametrize("scenario,reason", [
    (sid, rid) for sid, case in SCENARIOS.items() for rid in case.reasons
])
def test_only_scoped_retrieval_changes_an_advisory(api, scenario, reason):
    first = post(api, scenario_id=scenario).json()
    assert not first["matched"] and not first["live"]
    saved = post(api, "learn", scenario, reason=reason).json()
    assert saved["document"] and saved["recorded_at"]
    assert not saved["action"] and not saved["fact_id"]
    after = post(api, scenario_id=scenario).json()
    assert after["baseline"] == first["baseline"]
    assert after["query"] == first["query"]
    assert after["action"] == SCENARIOS[scenario].reasons[reason].action
    assert after["action"] not in after["fact"]
    assert after["fact_count"] == 1 and after["matched"] and after["fact_id"]
    assert after["document"] == saved["document"]
    assert after["recorded_at"] == saved["recorded_at"]
    assert after["latency_ms"] >= 0
    assert not post(api, scenario_id=scenario, lane="b"*12).json()["matched"]
    other = next(s for s in SCENARIOS if s != scenario)
    assert not post(api, scenario_id=other).json()["matched"]
    assert post(api, scenario_id=scenario).json()["fact_id"] == after["fact_id"]


def test_validation_and_old_client(api):
    assert post(api, "learn").status_code == 422
    assert post(api, "learn", reason="seal").status_code == 422
    assert post(api, scenario_id="unknown").status_code == 422
    assert post(api, fact="missing serial number").status_code == 422
    assert post(api, lane="too-short").status_code == 422
    # Old clients learn the clock reason by default and sometimes send a radio
    # selection on review. The radio selection must never change retrieval.
    api.post("/api/replay", json={"lane": LANE, "action": "learn"}).raise_for_status()
    assert "UTC" in post(api, reason="serial").json()["action"]


def test_update_keeps_document_and_reset_clears_local_history(api):
    first = post(api, "learn", reason="clock").json()
    second = post(api, "learn", reason="serial").json()
    assert first["document"] == second["document"]
    assert "serial" in post(api).json()["action"]
    api.post("/api/reset-demo").raise_for_status()
    assert not post(api).json()["matched"]


def test_cloud_proof_uses_real_returned_record_and_blind_query(api, cloud):
    cloud.recall.return_value.results = []
    post(api, reason="clock").raise_for_status()
    before = cloud.recall.call_args.kwargs
    saved = post(api, "learn", reason="serial").json()
    write = cloud.retain.call_args.kwargs
    assert write["document_id"] == saved["document"]
    assert write["metadata"]["recorded_at"]
    assert SCENARIOS[DHL].reasons["serial"].action not in write["content"]
    assert before["tags_match"] == "all_strict"
    assert before["tags"] == write["tags"]
    assert not post(api).json()["matched"]  # A write receipt alone proves no recall.
    cloud.recall.return_value.results = [
        SimpleNamespace(text="Missing UTC offset", document_id="wrong", tags=write["tags"]),
        SimpleNamespace(text="Missing UTC offset", tags=["wrong"]),
        SimpleNamespace(
            id="fact-42", document_id=saved["document"], text="The logger serial number was omitted.",
            tags=write["tags"], metadata=write["metadata"],
        ),
    ]
    recalled = post(api, reason="clock").json()
    assert cloud.recall.call_args.kwargs == before
    assert recalled["live"] and recalled["fact_count"] == 1
    assert recalled["fact_id"] == "fact-42"
    assert recalled["document"] == saved["document"]
    assert recalled["recorded_at"] == saved["recorded_at"]
    assert "serial" in recalled["action"]
    assert not main.rehearsal


@pytest.mark.parametrize("text", [
    "UTC offset was present.",
    "The UTC offset was not missing.",
    "No missing serial numbers.",
    "The missing UTC offset issue was resolved.",
    "The offset was specified in UTC. The invoice was missing.",
    "The clock was set to UTC but the invoice was missing.",
    "No issue with the serial number.",
    "The case was denied because the UTC offset and serial number were missing.",
    "No overhead photo showed the upper pallet footprint.",
])
def test_unrelated_negated_or_ambiguous_fact_abstains(api, cloud, text):
    cloud.recall.return_value.results = [SimpleNamespace(text=text)]
    answer = post(api).json()
    assert answer["action"] is None and not answer["matched"]


def test_failed_calls_do_not_report_success_or_switch_to_local(api, cloud):
    cloud.recall.side_effect = RuntimeError("internal detail")
    cloud.retain.return_value.success = False
    assert post(api, "learn", reason="clock").status_code == 503
    result = post(api)
    assert result.status_code == 503 and "internal detail" not in result.text


@pytest.mark.parametrize("scenario, reason, cause", [
    ("scenario-1-maersk-water", "seal", "The container seal number was unreadable in the dock photos."),
    ("scenario-3-fedex-crush", "footprint", "Claim denied due to lack of overhead photo showing upper pallet footprint."),
])
def test_sdk_observation_links_to_original_fact_after_annotations(api, cloud, scenario, reason, cause):
    # Run the SDK's validation against anonymized versions of the live response shapes.
    cloud.retain.return_value = RetainResponse.from_dict({
        "success": True, "bank_id": "claims-day30", "items_count": 1, "async": False,
    })
    saved = post(api, "learn", scenario, reason=reason).json()
    signature(Hindsight.retain).bind(cloud, **cloud.retain.call_args.kwargs)
    original = {
        "id": "original", "type": "world", "document_id": saved["document"], "tags": [saved["tag"]],
        "mentioned_at": saved["recorded_at"],
        "text": f"Claim A was denied. | When: 2026-12-19 | Where: Hyderabad | Involving: Carrier | {cause}",
    }
    observation = {
        "id": "summary", "type": "observation", "text": cause, "source_fact_ids": ["original"],
        "tags": [saved["tag"]],
    }
    for rows in ([observation], [observation, original], [original]):
        cloud.recall.return_value = RecallResponse.from_dict({
            "results": rows, "source_facts": {"original": original}
        })
        result = post(api, scenario_id=scenario).json()
        signature(Hindsight.recall).bind(cloud, **cloud.recall.call_args.kwargs)
        assert cloud.recall.call_args.kwargs["include_source_facts"] is True
        assert result["action"] == SCENARIOS[scenario].reasons[reason].action
        assert result["fact_id"] == "original"
        assert result["recorded_at"] == saved["recorded_at"]
        assert result["document"] == saved["document"]
        assert result["fact_count"] == 1

    # Even if an observation describes the correct denial reason, an absent or
    # improperly scoped source is not evidence for the current experiment.
    for source_map in ({}, {"original": {**original, "tags": [saved["tag"], "training-lane:alien"]}}):
        cloud.recall.return_value = RecallResponse.from_dict({
            "results": [observation], "source_facts": source_map, "source_facts_truncated": True,
        })
        assert not post(api, scenario_id=scenario).json()["matched"]


def test_injected_notes_cannot_forge_replay_or_invent_late_claim(api, cloud, monkeypatch):
    monkeypatch.setattr(main, "retain_safe", lambda **kw: (kw["content"], []))
    monkeypatch.setattr(main, "search_kb", lambda *a, **kw: ([], 1))
    data = {"content": "Ensure warehouse photos show all sides", "run_reflect_check": False}
    assert api.post("/api/inject-memory", json=data).json()["authority_overrides"] == []
    data["content"] = "Maersk water damage claim delivered 65 hours ago."
    assert api.post("/api/inject-memory", json=data).json()["authority_overrides"]
    data["tags"] = ["training-lane:" + LANE]
    assert api.post("/api/inject-memory", json=data).status_code == 422
