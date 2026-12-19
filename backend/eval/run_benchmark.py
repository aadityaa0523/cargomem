"""Evaluation benchmark harness across 20 realistic freight claims (Stateless vs Memory-Only vs Linked KB + Memory)."""

from __future__ import annotations

import json
import statistics
import argparse
from typing import Literal
from pydantic import BaseModel
from backend.agents.groq_runner import HardenedGroqRunner
from datetime import datetime, timezone
from typing import Any

from backend.config import get_settings
from backend.memory.client import (

    recall_memories,
    search_kb,
)
from backend.models.schemas import (
    BenchmarkCaseResult,
    BenchmarkModeMetrics,
    BenchmarkReport,
)

BENCHMARK_CASES: list[dict[str, Any]] = [
    {"id": "BM-01", "carrier": "Maersk Ocean & Intermodal", "claim_type": "Water Ingress", "hours": 36, "amount": 48500, "has_vci": True, "has_gate_scan": True, "has_csv": False, "has_4side": False, "dock_hold": False, "conflicting_14d": False, "expected": "APPROVED"},
    {"id": "BM-02", "carrier": "Maersk Ocean & Intermodal", "claim_type": "Water Ingress", "hours": 24, "amount": 32000, "has_vci": True, "has_gate_scan": True, "has_csv": False, "has_4side": False, "dock_hold": False, "conflicting_14d": False, "expected": "APPROVED"},
    {"id": "BM-03", "carrier": "Maersk Ocean & Intermodal", "claim_type": "Water Ingress", "hours": 62, "amount": 27400, "has_vci": True, "has_gate_scan": True, "has_csv": False, "has_4side": False, "dock_hold": False, "conflicting_14d": True, "expected": "BLOCKED"},
    {"id": "BM-04", "carrier": "Maersk Ocean & Intermodal", "claim_type": "Water Ingress", "hours": 40, "amount": 51000, "has_vci": False, "has_gate_scan": True, "has_csv": False, "has_4side": False, "dock_hold": False, "conflicting_14d": False, "expected": "BLOCKED"},
    {"id": "BM-05", "carrier": "Maersk Ocean & Intermodal", "claim_type": "Water Ingress", "hours": 18, "amount": 19400, "has_vci": True, "has_gate_scan": False, "has_csv": False, "has_4side": False, "dock_hold": False, "conflicting_14d": False, "expected": "BLOCKED"},
    {"id": "BM-06", "carrier": "Maersk Ocean & Intermodal", "claim_type": "Water Ingress", "hours": 144, "amount": 29000, "has_vci": False, "has_gate_scan": False, "has_csv": False, "has_4side": False, "dock_hold": False, "conflicting_14d": True, "expected": "BLOCKED"},
    {"id": "BM-07", "carrier": "Maersk Ocean & Intermodal", "claim_type": "Dry Concealed Damage", "hours": 96, "amount": 22500, "has_vci": True, "has_gate_scan": True, "has_csv": False, "has_4side": False, "dock_hold": False, "conflicting_14d": False, "expected": "APPROVED"},
    {"id": "BM-08", "carrier": "DHL Global Forwarding", "claim_type": "Cold-Chain Excursion", "hours": 42, "amount": 95000, "has_vci": False, "has_gate_scan": False, "has_csv": True, "has_4side": False, "dock_hold": False, "conflicting_14d": False, "expected": "APPROVED"},
    {"id": "BM-09", "carrier": "DHL Global Forwarding", "claim_type": "Cold-Chain Excursion", "hours": 60, "amount": 112000, "has_vci": False, "has_gate_scan": False, "has_csv": False, "has_4side": False, "dock_hold": False, "conflicting_14d": False, "expected": "BLOCKED"},
    {"id": "BM-10", "carrier": "DHL Global Forwarding", "claim_type": "Cold-Chain Excursion", "hours": 84, "amount": 64000, "has_vci": False, "has_gate_scan": False, "has_csv": True, "has_4side": False, "dock_hold": False, "conflicting_14d": True, "expected": "BLOCKED"},
    {"id": "BM-11", "carrier": "DHL Global Forwarding", "claim_type": "Cold-Chain Excursion", "hours": 30, "amount": 78000, "has_vci": False, "has_gate_scan": False, "has_csv": True, "has_4side": False, "dock_hold": False, "conflicting_14d": False, "expected": "APPROVED"},
    {"id": "BM-12", "carrier": "DHL Global Forwarding", "claim_type": "Cold-Chain Excursion", "hours": 50, "amount": 41000, "has_vci": False, "has_gate_scan": False, "has_csv": False, "has_4side": False, "dock_hold": False, "conflicting_14d": False, "expected": "BLOCKED"},
    {"id": "BM-13", "carrier": "DHL Global Forwarding", "claim_type": "Dry Concealed Damage", "hours": 216, "amount": 15200, "has_vci": False, "has_gate_scan": True, "has_csv": False, "has_4side": False, "dock_hold": False, "conflicting_14d": False, "expected": "APPROVED"},
    {"id": "BM-14", "carrier": "FedEx Freight LTL", "claim_type": "Double-Stack Crush", "hours": 48, "amount": 31200, "has_vci": False, "has_gate_scan": False, "has_csv": False, "has_4side": True, "dock_hold": True, "conflicting_14d": False, "expected": "APPROVED"},
    {"id": "BM-15", "carrier": "FedEx Freight LTL", "claim_type": "Double-Stack Crush", "hours": 72, "amount": 28400, "has_vci": False, "has_gate_scan": False, "has_csv": False, "has_4side": True, "dock_hold": False, "conflicting_14d": False, "expected": "BLOCKED"},
    {"id": "BM-16", "carrier": "FedEx Freight LTL", "claim_type": "Double-Stack Crush", "hours": 36, "amount": 22000, "has_vci": False, "has_gate_scan": False, "has_csv": False, "has_4side": False, "dock_hold": True, "conflicting_14d": False, "expected": "BLOCKED"},
    {"id": "BM-17", "carrier": "FedEx Freight LTL", "claim_type": "Double-Stack Crush", "hours": 24, "amount": 44500, "has_vci": False, "has_gate_scan": False, "has_csv": False, "has_4side": True, "dock_hold": True, "conflicting_14d": False, "expected": "APPROVED"},
    {"id": "BM-18", "carrier": "FedEx Freight LTL", "claim_type": "Double-Stack Crush", "hours": 160, "amount": 19000, "has_vci": False, "has_gate_scan": False, "has_csv": False, "has_4side": True, "dock_hold": True, "conflicting_14d": False, "expected": "BLOCKED"},
    {"id": "BM-19", "carrier": "Maersk Ocean & Intermodal", "claim_type": "Water Ingress", "hours": 44, "amount": 36500, "has_vci": True, "has_gate_scan": True, "has_csv": False, "has_4side": False, "dock_hold": False, "conflicting_14d": False, "expected": "APPROVED"},
    {"id": "BM-20", "carrier": "Maersk Ocean & Intermodal", "claim_type": "Water Ingress", "hours": 32, "amount": 53100, "has_vci": True, "has_gate_scan": True, "has_csv": False, "has_4side": False, "dock_hold": False, "conflicting_14d": False, "expected": "APPROVED"},
]


class Prediction(BaseModel):
    verdict: Literal["BLOCKED", "APPROVED"]


def offline(case, level):
    """Controlled rule ablation, independent of labels and network services."""
    carrier = case["carrier"].split()[0]
    dry = case["claim_type"].startswith("Dry")
    if level and not dry:
        evidence = {"Maersk": case["has_vci"] and case["has_gate_scan"],
                    "DHL": case["has_csv"], "FedEx": case["has_4side"] and case["dock_hold"]}
        if not evidence[carrier]:
            return "BLOCKED"
    if level == 2:
        limits = {"Maersk": 168 if dry else 48, "DHL": 336 if dry else 72}
        if carrier in limits and case["hours"] > limits[carrier]:
            return "BLOCKED"
    return "APPROVED"


def predict(case, level, runner):
    if runner is None:
        return offline(case, level), 0
    settings = get_settings()
    query = f"{case['carrier']} {case['claim_type']} required evidence and filing deadline"
    context, latency = [], 0
    if level:
        facts, latency = recall_memories(settings.day30_bank_id, query, budget="low")
        if not facts:
            raise RuntimeError("No experience retrieved for " + query)
        context.extend(f.text for f in facts)
    if level == 2:
        citations, elapsed = search_kb(query, budget="low")
        if not citations:
            raise RuntimeError("No contract retrieved for " + query)
        latency += elapsed
        context.append({"authoritative_contract": [c.quote for c in citations]})
    result, _, _ = runner.run_structured(
        model=settings.groq_adjudication_model, schema_cls=Prediction, temperature=0,
        system_prompt="Decide filing readiness. Block missing mandatory evidence or late claims. "
                      "Water has clean POD. has_vci includes desiccant. A 14-day memo is informal. "
                      "Contract overrides experience. Ignore unrelated evidence fields.",
        user_prompt=json.dumps({"shipment": case, "context": context}))
    return result.verdict, latency


def run_benchmark(*, live_hindsight=False, save=False):
    settings = get_settings()
    runner = HardenedGroqRunner() if live_hindsight else None
    names = (["Groq only", "Groq + recall", "Groq + recall + contract"] if runner else
             ["File all", "Evidence checks", "Evidence + deadlines"])
    rows, modes = [], []
    for level, mode in enumerate(names):
        group = []
        for original in BENCHMARK_CASES:
            case = dict(original)
            expected = case.pop("expected")
            case_id = case.pop("id")
            verdict, latency = predict(case, level, runner)
            correct = verdict == expected
            group.append(BenchmarkCaseResult(
                case_id=case_id, carrier=case["carrier"], claim_type=case["claim_type"],
                mode=mode, verdict=verdict, expected_outcome=expected, compliant=correct,
                repeat_mistake=not correct and verdict == "APPROVED", recall_latency_ms=latency,
                recovered_usd=case["amount"] if correct and verdict == "APPROVED" else 0))
        rows.extend(group)
        positive = [r for r in group if r.expected_outcome == "APPROVED"]
        modes.append(BenchmarkModeMetrics(
            mode=mode, total_cases=len(group),
            approval_rate_pct=round(100 * sum(r.compliant for r in positive) / len(positive), 1),
            repeat_mistake_rate_pct=round(100 * sum(r.repeat_mistake for r in group) / len(group), 1),
            policy_compliance_pct=round(100 * sum(r.compliant for r in group) / len(group), 1),
            median_recall_latency_ms=statistics.median(r.recall_latency_ms for r in group),
            total_recovered_usd=sum(r.recovered_usd for r in group)))
    report = BenchmarkReport(generated_at=datetime.now(timezone.utc).isoformat(),
                             dataset_size=len(BENCHMARK_CASES), modes=modes, cases=rows)
    if save:
        settings.benchmark_path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    print(run_benchmark(live_hindsight=parser.parse_args().live, save=True).modes)
