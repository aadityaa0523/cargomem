"""Checks against the in-process FastAPI replay endpoint. No cloud calls."""

from __future__ import annotations

import json
import pytest

from backend import main
from backend.config import get_settings
from backend.eval import memory_trial
from backend.memory.replay import DHL, rehearsal


def test_offline_checks_use_real_route_and_restore_configuration(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "hindsight_api_key", "must-stay-offline")
    monkeypatch.setattr(main, "get_hindsight_client", lambda: pytest.fail("Unexpected cloud request"))
    start = rehearsal.copy()
    report = memory_trial.run_trial()
    assert report["mode"] == "offline"
    assert report["summary"] == {"scenarios": 4, "passed": 4, "failed": 0, "unavailable": 0}
    assert settings.hindsight_api_key == "must-stay-offline"
    assert rehearsal == start
    for trial in report["trials"]:
        fresh, retain, after, repeat, control = trial["checks"]
        assert fresh["lane"] == after["lane"] != control["lane"]
        assert fresh["query"] == after["query"] == repeat["query"]
        assert fresh["action"] is control["action"] is None
        assert retain["document"] == after["document"] == repeat["document"]
        assert after["fact_id"] == repeat["fact_id"]
        assert all(c["request_ms"] >= 0 and c["latency_ms"] >= 0 for c in trial["checks"])


def test_empty_on_service_error_is_never_a_pass(monkeypatch):
    def unavailable(*args):
        raise RuntimeError("service unavailable")

    monkeypatch.setattr(main, "run_replay", unavailable)
    report = memory_trial.run_trial(scenario_id=DHL)
    assert report["summary"]["unavailable"] == 1
    first, *rest = report["trials"][0]["checks"]
    assert first["http_status"] == 503
    assert all(c["status"] == "skipped" for c in rest)


def test_retrieval_must_match_document_and_leave_control_empty(monkeypatch):
    call = memory_trial._call

    def corrupt(condition, payload):
        if condition != "retain":
            assert set(payload) == {"scenario_id", "lane", "action"}
        row = call(condition, payload)
        if condition == "after_retain":
            row["document"] = "unrelated"
        elif condition == "isolated_lane":
            row["fact_count"] = 1
        return row

    monkeypatch.setattr(memory_trial, "_call", corrupt)
    report = memory_trial.run_trial(scenario_id=DHL)
    assert report["summary"]["failed"] == 1
    assert [c["status"] for c in report["trials"][0]["checks"]] == [
        "passed", "passed", "failed", "passed", "failed"
    ]


def test_live_requires_an_explicit_credential(monkeypatch):
    monkeypatch.setattr(get_settings(), "hindsight_api_key", "")
    with pytest.raises(ValueError, match="HINDSIGHT_API_KEY"):
        memory_trial.run_trial(live=True, scenario_id=DHL)


def test_recheck_only_reads_and_accepts_a_different_fact_on_the_same_document(monkeypatch, tmp_path):
    # Use an offline fixture as a stand-in for an older cloud report.
    fixture = memory_trial.run_trial(scenario_id=DHL)
    fixture["mode"] = "live"
    trial = fixture["trials"][0]
    for check in trial["checks"]:
        check["live"] = True
    path = tmp_path / "prior.json"
    path.write_text(json.dumps(fixture), encoding="utf-8")
    calls = []

    def replay_read(condition, payload):
        assert payload["action"] == "review"
        calls.append(condition)
        row = next(c.copy() for c in trial["checks"] if c["condition"] == condition)
        assert row["lane"] == payload["lane"]
        if condition == "persistence":
            row["fact_id"] = "new-fact-id"
        return row

    monkeypatch.setattr(memory_trial, "_call", replay_read)
    monkeypatch.setattr(get_settings(), "hindsight_api_key", "never-used")
    with pytest.raises(ValueError, match="requires --live"):
        memory_trial.run_trial(recheck=path)
    report = memory_trial.run_trial(live=True, recheck=path)
    assert calls == ["after_retain", "persistence", "isolated_lane"]
    assert report["summary"]["passed"] == 1
    assert report["recheck_of"] == path.name
    assert all(row["historical"] for row in report["trials"][0]["checks"][:2])
    assert json.loads(path.read_text(encoding="utf-8")) == fixture
