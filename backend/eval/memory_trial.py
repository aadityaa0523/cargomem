"""Controlled replay checks through the real FastAPI routes, offline by default.

python -m backend.eval.memory_trial --scenario-id scenario-2-dhl-coldchain

With --live each scenario writes one synthetic denial to Hindsight and performs
four reads. Add --recheck REPORT to use previous cloud receipts with three reads
and no writes. Each read starts a new HTTP session. No bank is cleared or reseeded.
"""

from __future__ import annotations

import argparse
import json
import secrets
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from typing import Any

from dotenv import dotenv_values
from fastapi.testclient import TestClient

from backend.config import get_settings
from backend.main import app
from backend.memory.replay import SCENARIOS, rehearsal

# The expected action is checked separately. A review receives no answer hint.
CASES = {
    "scenario-1-maersk-water": "seal",
    "scenario-2-dhl-coldchain": "clock",
    "scenario-3-fedex-crush": "footprint",
    "scenario-4-authority-defense": "waiver",
}
CONDITIONS = ("fresh_lane", "retain", "after_retain", "persistence", "isolated_lane")


def _call(condition: str, payload: dict[str, str]) -> dict[str, Any]:
    start = perf_counter()
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.post("/api/replay", json=payload)
    row = {
        "condition": condition,
        "http_status": response.status_code,
        "request_ms": round(1000 * (perf_counter() - start), 2),
    }
    if response.status_code != 200:
        row["status"] = "unavailable" if response.status_code >= 500 else "failed"
        row["error"] = f"Replay endpoint returned HTTP {response.status_code}"
    else:
        row.update(response.json())
    return row


def _check(row: dict, payload: dict, live: bool, expected: str, document: str | None) -> None:
    if "error" in row:
        return
    scenario = SCENARIOS[payload["scenario_id"]]
    problems = []
    if row["live"] != live or any(row[k] != payload[k] for k in ("lane", "scenario_id")):
        problems.append("Unexpected source, lane or shipment")
    for k in ("baseline", "contract", "page", "clause"):
        if row[k] != getattr(scenario, k):
            problems.append(f"Contract field changed ({k})")
    if row["condition"] in ("fresh_lane", "isolated_lane"):
        if any(row[k] for k in ("matched", "action", "fact", "fact_id", "fact_count", "document")):
            problems.append("Unexpected evidence on an empty lane")
    elif row["condition"] == "retain":
        if not row["document"] or not row["recorded_at"]:
            problems.append("Missing write receipt")
    else:
        if not row["matched"] or not row["fact"] or row["action"] != expected:
            problems.append("Expected evidence-backed request was absent or incorrect")
        if not row["fact_id"] or row["document"] != document:
            problems.append("Missing fact ID or document does not match the write")
    row["status"] = "failed" if problems else "passed"
    if problems:
        row["error"] = ". ".join(problems)


def _trial(scenario_id: str, live: bool, previous: dict | None = None) -> dict[str, Any]:
    reason = previous["reason"] if previous else CASES[scenario_id]
    expected = SCENARIOS[scenario_id].reasons[reason].action
    lane = previous["lane"] if previous else secrets.token_hex(6)
    control = previous["control_lane"] if previous else secrets.token_hex(6)
    checks = []
    if previous:
        # Keep the original empty-lane check and write receipt visible as history.
        checks = [dict(row, historical=True) for row in previous["checks"][:2]]
    document = checks[1]["document"] if previous else None
    local_tag = None
    for condition in CONDITIONS[len(checks):]:
        payload = {
            "scenario_id": scenario_id,
            "lane": control if condition == "isolated_lane" else lane,
            "action": "review",
        }
        if condition == "retain":
            payload.update(action="learn", reason=reason)
        row = _call(condition, payload)
        _check(row, payload, live, expected, document)
        checks.append(row)
        if condition == "retain":
            document = row.get("document")
            if not live:
                local_tag = row.get("tag")
        if condition in ("fresh_lane", "retain") and row["status"] != "passed":
            # An unconfirmed write cannot support a persistence claim.
            checks.extend({"condition": c, "status": "skipped"} for c in CONDITIONS[len(checks):])
            break
    if local_tag:
        rehearsal.pop(local_tag, None)
    states = {row["status"] for row in checks}
    status = "failed" if "failed" in states else "unavailable" if "unavailable" in states else "passed"
    return {
        "scenario_id": scenario_id, "reason": reason, "expected_action": expected,
        "lane": lane, "control_lane": control, "status": status, "checks": checks,
    }


def _previous(path: Path, selected: str | None) -> dict[str, dict]:
    if not path.is_file():
        raise ValueError("Missing source report for --recheck")
    source = json.loads(path.read_text(encoding="utf-8-sig"))
    if source.get("mode") != "live":
        raise ValueError("A recheck requires an earlier live report")
    records = {}
    for trial in source.get("trials", []):
        key = trial.get("scenario_id")
        if selected and key != selected:
            continue
        rows = trial.get("checks", [])[:2]
        if (key not in CASES or key in records or trial.get("reason") not in SCENARIOS[key].reasons
                or not trial.get("lane") or not trial.get("control_lane")
                or trial["lane"] == trial["control_lane"]
                or [row.get("condition") for row in rows] != ["fresh_lane", "retain"]
                or not rows[1].get("document")
                or any(row.get("status") != "passed" or not row.get("live")
                       or row.get("lane") != trial["lane"] or row.get("scenario_id") != key
                       for row in rows)):
            raise ValueError(f"Missing or invalid baseline or write receipt for {key}")
        records[key] = trial
    if not records:
        raise ValueError("No matching scenarios in the source report")
    return records


def run_trial(*, live: bool = False, scenario_id: str | None = None,
              env_file: Path | None = None, recheck: Path | None = None) -> dict:
    """Run in a standalone process. Restore its cached configuration even on errors."""
    settings = get_settings()
    original = settings.hindsight_api_key, settings.hindsight_base_url
    if not live and env_file:
        raise ValueError("--env-file requires --live")
    if recheck and not live:
        raise ValueError("--recheck requires --live")
    prior = _previous(recheck, scenario_id) if recheck else {}
    if env_file and not env_file.is_file():
        raise ValueError("Missing environment file")
    config = dotenv_values(env_file) if env_file else {}
    try:
        if not live:
            settings.hindsight_api_key = ""
        elif env_file:
            settings.hindsight_api_key = config.get("HINDSIGHT_API_KEY") or ""
            settings.hindsight_base_url = config.get("HINDSIGHT_BASE_URL") or settings.hindsight_base_url
        if live and not settings.hindsight_api_key.strip():
            raise ValueError("--live requires HINDSIGHT_API_KEY")
        selected = prior.keys() if prior else ([scenario_id] if scenario_id else CASES)
        trials = [_trial(s, live, prior.get(s)) for s in selected]
    finally:
        settings.hindsight_api_key, settings.hindsight_base_url = original
    return {
        "mode": "live" if live else "offline",
        "recheck_of": recheck.name if recheck else None,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "scope": ("Read-only recheck. The first two rows are historical. "
                  "The new reads measure later availability, not immediate recall. " if recheck else
                  "Synthetic replay checks. ") + "Persistence means a new HTTP client in the same process.",
        "summary": {
            "scenarios": len(trials),
            **{s: sum(t["status"] == s for t in trials) for s in ("passed", "failed", "unavailable")},
        },
        "trials": trials,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario-id", choices=CASES, help="Default is all four shipments")
    parser.add_argument("--live", action="store_true", help="Use Hindsight. Writes one denial per scenario unless using --recheck.")
    parser.add_argument("--env-file", type=Path, help="Optional cloud credentials file with --live")
    parser.add_argument("--recheck", type=Path, help="Read-only repeat of a prior live report")
    parser.add_argument("--output", type=Path, help="Write JSON to this file instead of stdout")
    args = parser.parse_args()
    try:
        if args.recheck and args.output and args.recheck.resolve() == args.output.resolve():
            parser.error("Keep the original report. Choose a separate --output path.")
        report = run_trial(live=args.live, scenario_id=args.scenario_id, env_file=args.env_file,
                           recheck=args.recheck)
    except ValueError as exc:
        parser.error(str(exc))
    output = json.dumps(report, indent=2)
    if args.output:
        args.output.write_text(output + "\n", encoding="utf-8")
        print(json.dumps(report["summary"]))
    else:
        print(output)
    return int(report["summary"]["passed"] != report["summary"]["scenarios"])


if __name__ == "__main__":
    raise SystemExit(main())
