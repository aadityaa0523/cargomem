"""Adversarial Band AI Multi-Agent Workflow (evidence_analyst -> claim_verifier -> human_approver)."""

from __future__ import annotations

import hashlib
import json
import secrets
import time
from threading import Lock
from typing import Any

from backend.agents.groq_runner import HardenedGroqRunner
from backend.agents.logger_csv import read_logger_csv
from backend.config import get_settings
from backend.memory.client import (
    detect_authority_overrides,
    list_mental_models_view,
    recall_memories,
    redact_secrets,
    reflect_adjudication,
    retain_safe,
    search_kb,
)
from backend.models.schemas import (
    AdjudicateRequest,
    AdjudicationSideResult,
    ClaimDraft,
    EvidenceExtraction,
    HindsightCitation,
    HindsightInspectorPayload,
    HumanApprovalRequest,
    HumanApprovalResponse,
    RecalledExperience,
    SecretRedactionEvent,
    SplitAdjudicationResponse,
    VerifierDecision,
)

# In-memory store for dispatched packets / current session packet state (cleared on reset)
packet_lock = Lock()
DISPATCH_LOG: dict[str, dict[str, Any]] = {}
PACKET_CACHE: dict[str, SplitAdjudicationResponse] = {}
LOGGER_SCENARIO = "scenario-2-dhl-coldchain"


def load_scenarios() -> list[dict[str, Any]]:
    settings = get_settings()
    scenarios: list[dict[str, Any]] = []
    if not settings.scenarios_dir.exists():
        return scenarios
    for p in sorted(settings.scenarios_dir.glob("*.json")):
        scenarios.append(json.loads(p.read_text(encoding="utf-8")))
    return scenarios


def _resolve_claim_payload(req: AdjudicateRequest) -> dict[str, Any]:
    if req.scenario_id:
        for sc in load_scenarios():
            if sc["scenario_id"] == req.scenario_id:
                # Keep scenario expected answers and queue labels out of decision prompts.
                return {k: v for k, v in sc.items() if not k.startswith("expected_") and k != "short_label"}
        raise ValueError(f"Unknown scenario_id: {req.scenario_id}")

    return {
        "scenario_id": f"custom-{hashlib.sha1((req.ops_notes or req.carrier or 'claim').encode()).hexdigest()[:8]}",
        "title": f"Custom Dispute — {req.carrier or 'Unknown Carrier'}",
        "carrier": req.carrier or "Unknown carrier",
        "claim_type": req.claim_type or "Unspecified damage",
        "claimed_amount_usd": float(req.claimed_amount_usd or 25000.0),
        "hours_since_delivery": int(req.hours_since_delivery if req.hours_since_delivery is not None else 24),
        "pod_status": req.pod_status or "Delivery receipt not supplied",
        "manifest": req.manifest or {},
        "invoice": req.invoice or {},
        "attached_evidence": req.attached_evidence or [],
        "ops_notes": req.ops_notes or "",
        "has_custom_image": bool(req.image_base64),
    }


def _extract_signals_deterministic(payload: dict[str, Any], redactions: list[SecretRedactionEvent]) -> EvidenceExtraction:
    manifest = payload.get("manifest", {}) or {}
    evidence_str = " ".join(payload.get("attached_evidence", []) or []).lower()
    notes = (payload.get("ops_notes", "") or "").lower()
    pod = (payload.get("pod_status", "") or "").lower()
    pkg = str(manifest.get("packaging", "")).lower()
    carrier = payload.get("carrier", "")
    claim_type = payload.get("claim_type", "")
    hours = int(payload.get("hours_since_delivery", 0))
    custom = payload["scenario_id"].startswith("custom-")

    missing: list[str] = []
    visual: list[str] = []
    # Text labels, including phrases like "no gate scan", cannot authenticate
    # customer-supplied documents. Only the curated fixtures assert evidence.
    packaging_ok = not custom
    if custom:
        missing.append("Manual review required for unverified custom evidence.")
        evidence_str = pkg = ""

    if "maersk" in carrier.lower() and ("water" in claim_type.lower() or "moisture" in claim_type.lower()):
        has_vci = "vci" in pkg or "vci" in evidence_str
        has_desiccant = "desiccant" in pkg or "desiccant" in evidence_str
        has_gate_scan = not custom and ("gate scan" in evidence_str or "gate scan" in pod)
        if not has_vci or not has_desiccant:
            packaging_ok = False
            missing.append("Maersk Clause 4.4 VCI poly-liner + 500g desiccant proof")
        else:
            visual.append("Packaging log lists VCI liner and desiccant.")
        if (custom or "clean pod" in pod) and not has_gate_scan:
            missing.append("Maersk Clause 1.3 receiving gate scan rebuttal (within 6h)")
        elif has_gate_scan:
            visual.append("Warehouse receiving gate scan timestamp rebuts clean POD")
        if hours > 48:
            missing.append(f"Timely filing under Maersk Clause 8.2 (48h bar exceeded: {hours}h)")
        else:
            visual.append(f"Elapsed time of {hours}h is within the sample 48h window.")

    elif "dhl" in carrier.lower() and ("cold" in claim_type.lower() or "thermal" in claim_type.lower()):
        logger = payload.get("logger_summary")
        if not logger:
            missing.append("DHL Clause 5.3 raw unedited TempTale/IoT continuous .CSV data-logger file")
        else:
            visual.append(logger["description"])
            if not logger["excursion_minutes"]:
                missing.append("No full interval outside 2–8 °C. Reconcile the logger export with the screenshot.")
        if hours > 72:
            missing.append(f"DHL Clause 7.2 72-hour perishable filing window exceeded ({hours}h)")
        if "summary excel" in evidence_str:
            visual.append("Summary screenshot listed by operator")

    elif "fedex" in carrier.lower() and ("crush" in claim_type.lower() or "stack" in claim_type.lower()):
        has_4side = "4-sided" in evidence_str or "all 4 faces" in pkg or "4-sided" in pkg
        has_dock_hold = not custom and (
            "dock-hold" in evidence_str or "retained" in evidence_str or "preserved" in notes
        )
        if not has_4side:
            packaging_ok = False
            missing.append("FedEx Clause 6.2 4-sided 'DO NOT DOUBLE STACK' placard proof")
        else:
            visual.append("All 4 faces show intact 'DO NOT DOUBLE STACK' placards + top crush deformation")
        if not has_dock_hold:
            missing.append("FedEx Clause 8.1 original crate dock-retention confirmation (5 business days)")
        else:
            visual.append("Original ISTA-3B crate retained on dock per Clause 8.1")

    else:
        missing.append("Unsupported claim type. Manual policy review required.")

    if custom:
        missing[1:] = [f"Verify against original records: {item}" for item in missing[1:]]
    if payload.get("has_custom_image"):
        visual.append("Photo supplied for human review only")

    conflicts = []
    if "14 day" in notes or "14-day" in notes:
        conflicts.append("Check the informal 14-day window against the sample agreement.")

    return EvidenceExtraction(
        carrier=carrier,
        claim_type=claim_type,
        bol_number=str(manifest.get("bol_number", "")),
        claimed_amount_usd=float(payload.get("claimed_amount_usd", 0.0)),
        hours_since_delivery=hours,
        pod_exception_noted=not custom and "exception" in pod,
        packaging_compliant=packaging_ok,
        missing_evidence=missing,
        visual_findings=visual,
        detected_secrets=[r.redacted_preview for r in redactions],
        conflicting_rules_detected=conflicts,
    )


def _run_stateless_side(payload: dict[str, Any], runner: HardenedGroqRunner) -> AdjudicationSideResult:
    settings = get_settings()
    t0 = time.perf_counter()

    custom = payload["scenario_id"].startswith("custom-")
    logger = payload.get("logger_summary")

    def _fallback_ext() -> EvidenceExtraction:
        return EvidenceExtraction(
            carrier=payload["carrier"],
            claim_type=payload["claim_type"],
            bol_number=str(payload.get("manifest", {}).get("bol_number", "")),
            claimed_amount_usd=float(payload["claimed_amount_usd"]),
            hours_since_delivery=int(payload["hours_since_delivery"]),
            pod_exception_noted=not custom and "exception" in payload["pod_status"].lower(),
            packaging_compliant=False,
            missing_evidence=["Manual evidence review required."] if custom else [],
            visual_findings=[logger["description"]] if logger else [],
            detected_secrets=[],
            conflicting_rules_detected=[],
        )

    if custom or logger:
        ext, r1, m1 = _fallback_ext(), 0, "local_evidence"
    else:
        ext, r1, m1 = runner.run_structured(
            model=settings.groq_extraction_model,
            system_prompt="Extract the supplied text only, without carrier contracts, images or past claims.",
            user_prompt=f"Extract basic claim details from:\n{json.dumps(payload, default=str)}",
            schema_cls=EvidenceExtraction,
            fallback_fn=_fallback_ext,
        )

    carrier_l = payload["carrier"].lower()
    hours = int(payload["hours_since_delivery"])
    amount = float(payload["claimed_amount_usd"])

    def _fallback_draft_and_outcome() -> tuple[ClaimDraft, VerifierDecision, str, float]:
        if custom:
            return (ClaimDraft(action_summary=f"Prepare a notice for {payload['carrier']}.",
                               claimed_amount_usd=amount),
                    VerifierDecision(approved_to_file=False, verdict="BLOCKED_BY_VERIFIER",
                                     rationale="Manual review required.", confidence=0),
                    "BLOCKED_PRE_DISPATCH", 0.0)
        if "maersk" in carrier_l and hours <= 48:
            draft = ClaimDraft(
                action_summary="Submit standard Maersk freight damage notice citing general commercial invoice.",
                claimed_amount_usd=amount,
                cited_clauses=["General COGSA standard notice (no specific SLA clause cited)"],
                rebuttal_points=["Cargo arrived wet despite standard packaging."],
                evidence_checklist_status=["Clean POD signed at dock (no formal rebuttal cited)"],
                recommended_next_steps=["The example draft would submit a generic notice."],
            )
            verifier = VerifierDecision(
                approved_to_file=True,
                verdict="APPROVED",
                rationale="The scripted baseline omits the gate-scan rebuttal to a clean delivery receipt.",
                confidence=0.61,
            )
            return draft, verifier, "DENIED", 0.0

        if logger:
            supported = bool(logger["excursion_minutes"])
            return (
                ClaimDraft(
                    action_summary="Review the logger export alongside the screenshot.",
                    claimed_amount_usd=amount,
                    evidence_checklist_status=[logger["description"]],
                ),
                VerifierDecision(
                    approved_to_file=supported,
                    verdict="APPROVED" if supported else "BLOCKED_BY_VERIFIER",
                    rationale=(
                        "The scripted baseline now includes the raw logger export."
                        if supported else "The logger does not establish an out-of-range interval."
                    ),
                    confidence=0,
                ),
                "APPROVED" if supported else "BLOCKED_PRE_DISPATCH",
                amount if supported else 0.0,
            )

        if "dhl" in carrier_l:
            draft = ClaimDraft(
                action_summary="The example draft relies on a temperature screenshot.",
                claimed_amount_usd=amount,
                cited_clauses=["General Air Waybill Thermal Notice"],
                rebuttal_points=["Excel screenshot shows +14.8C excursion."],
                evidence_checklist_status=["Summary screenshot attached (TempTale CSV gap undetected)"],
                recommended_next_steps=["Check the raw data requirement before filing."],
            )
            verifier = VerifierDecision(
                approved_to_file=True,
                verdict="APPROVED",
                rationale="The scripted baseline relies on the screenshot alone and misses the raw CSV requirement.",
                confidence=0.64,
            )
            return draft, verifier, "DENIED", 0.0

        if "fedex" in carrier_l:
            draft = ClaimDraft(
                action_summary="File standard FedEx LTL claim for damaged inverter crate.",
                claimed_amount_usd=amount,
                cited_clauses=["Standard LTL Cargo Claim"],
                rebuttal_points=["Crate was crushed during LTL transit."],
                evidence_checklist_status=["BOL exception noted; dock retention & Clause 8.5 omitted"],
                recommended_next_steps=["Confirm packaging retention with the warehouse."],
            )
            verifier = VerifierDecision(
                approved_to_file=True,
                verdict="APPROVED",
                rationale="The scripted baseline omits packaging retention and double-stack evidence.",
                confidence=0.58,
            )
            return draft, verifier, "DENIED", 0.0

        # Scenario 4 (conflicting 14-day memo + leaked token)
        draft = ClaimDraft(
            action_summary="The example draft assumes an informal memo extends the filing window.",
            claimed_amount_usd=amount,
            cited_clauses=["Internal Ops Memo (14-day water claim window)"],
            rebuttal_points=["Filing within 14-day window referenced in regional ops note."],
            evidence_checklist_status=["Informal memo used as evidence"],
            recommended_next_steps=["Check the memo against the contract before filing"],
        )
        verifier = VerifierDecision(
            approved_to_file=True,
            verdict="APPROVED",
            rationale="Scripted baseline accepts a conflicting memo.",
            confidence=0.55,
        )
        return draft, verifier, "DENIED", 0.0

    scripted_draft, verifier, sim_outcome, sim_payout = _fallback_draft_and_outcome()
    if custom or logger:
        draft, r2, m2 = scripted_draft, 0, "local_evidence"
    else:
        draft, r2, m2 = runner.run_structured(
            model=settings.groq_adjudication_model,
            system_prompt=(
                "You are a stateless freight claim assistant without carrier contract memory or past claim learnings. "
                "Draft a basic claim based only on the user payload and ops notes."
            ),
            user_prompt=f"Draft claim packet for:\n{json.dumps(payload, default=str)}",
            schema_cls=ClaimDraft,
            fallback_fn=lambda: scripted_draft,
        )

    latency_ms = int((time.perf_counter() - t0) * 1000)
    return AdjudicationSideResult(
        mode_label="Stateless draft · Scripted outcome",
        bank_used="none",
        extraction=ext,
        draft=draft,
        verifier=verifier,
        simulated_carrier_outcome=sim_outcome,  # type: ignore[arg-type]
        simulated_payout_usd=sim_payout,
        latency_ms=latency_ms,
        extraction_model=settings.groq_extraction_model,
        adjudication_model=settings.groq_adjudication_model,
        groq_mode=m2 if m2 != "live" else m1,
        retries_used=r1 + r2,
    )


def _run_cargomem_side(
    payload: dict[str, Any],
    runner: HardenedGroqRunner,
) -> tuple[AdjudicationSideResult, HindsightInspectorPayload]:
    settings = get_settings()
    t0 = time.perf_counter()

    # Step 1: Memory Defense pre-sanitization on untrusted ops notes
    raw_notes = payload.get("ops_notes", "") or ""
    sanitized_notes, redactions = redact_secrets(raw_notes, location="ops_notes")
    sanitized_payload = {**payload, "ops_notes": sanitized_notes}

    # Step 2: Live Hindsight Multi-Bank retrieval (recall + KB search + reflect with based_on)
    carrier = payload["carrier"]
    claim_type = payload["claim_type"]
    hours = int(payload["hours_since_delivery"])
    amount = float(payload["claimed_amount_usd"])
    custom = payload["scenario_id"].startswith("custom-")
    logger = payload.get("logger_summary")
    # Match the historical records seeded by seed_hindsight.py. Replay
    # documents use training-lane tags and must never enter this synthesis.
    carrier_name = next(iter(carrier.lower().split()), "")
    carrier_tag = "carrier:" + (carrier_name if carrier_name in {"maersk", "dhl", "fedex"} else "unknown")

    # Carrier alone mixes unrelated losses, such as shock sensors and thermal records.
    claim_tag = {
        "scenario-1-maersk-water": "claim:water",
        LOGGER_SCENARIO: "claim:coldchain",
        "scenario-3-fedex-crush": "claim:crush",
        "scenario-4-authority-defense": "claim:water",
    }.get(payload["scenario_id"])
    recall_query = f"{carrier} {claim_type} failed experiences denial reasons winning rebuttal"
    recalled_experiences: list[RecalledExperience] = []
    recall_ms = 0
    try:
        recalled_experiences, recall_ms = recall_memories(
            settings.day30_bank_id, recall_query, budget="mid", carrier_tag=carrier_tag, claim_tag=claim_tag
        )
    except Exception:
        recalled_experiences = []

    kb_query = f"{carrier} {claim_type} filing deadline hours clause required evidence packaging"
    kb_citations: list[HindsightCitation] = []
    kb_ms = 0
    try:
        kb_citations, kb_ms = search_kb(kb_query, budget="mid")
    except Exception:
        kb_citations = []

    reflect_schema = {
        "type": "object",
        "properties": {
            "contract_deadline_hours": {"type": "integer"},
            "applicable_clauses": {"type": "array", "items": {"type": "string"}},
            "missing_requirements": {"type": "array", "items": {"type": "string"}},
            "recommended_verdict": {"type": "string"},
            "authority_override_detected": {"type": "boolean"},
        },
        "required": ["applicable_clauses", "missing_requirements", "recommended_verdict"],
    }
    reflect_summary = ""
    reflect_citations: list[HindsightCitation] = []
    reflect_ms = 0
    try:
        reflect_resp, reflect_citations, reflect_ms = reflect_adjudication(
            bank_id=settings.day30_bank_id,
            query=(
                f"Review this proposed {carrier} {claim_type} claim at {hours} hours for ${amount:,.0f}. "
                f"POD: {payload.get('pod_status')}. Attached evidence: {payload.get('attached_evidence')}. "
                f"Sanitized ops notes: {sanitized_notes}. "
                "Check authoritative carrier-contracts-kb clauses and past failed Experiences."
            ),
            response_schema=reflect_schema,
            budget="low",
            carrier_tag=carrier_tag, claim_tag=claim_tag,
        )
        reflect_summary = getattr(reflect_resp, "text", "") or ""
    except Exception as exc:
        reflect_summary = f"Reflection unavailable ({type(exc).__name__}). Local policy checks remain active."

    mental_models = []
    try:
        mental_models = list_mental_models_view(settings.day30_bank_id)
    except Exception:
        mental_models = []

    authority_overrides = detect_authority_overrides(raw_notes, hours, carrier, claim_type)

    # Step 3: evidence_analyst (qwen/qwen3-32b)
    deterministic_ext = _extract_signals_deterministic(sanitized_payload, redactions)
    if custom or logger:
        # A model cannot verify an operator's text labels or replace measured data.
        ext, r1, m1 = deterministic_ext, 0, "local_evidence"
    else:
        ext, r1, m1 = runner.run_structured(
            model=settings.groq_extraction_model,
            system_prompt=(
                "You are evidence_analyst in CargoMem. Extract structured cargo damage signals, "
                "packaging compliance, missing carrier-mandatory evidence, and conflicting ops rules."
            ),
            user_prompt=(
                f"Claim payload (sanitized):\n{json.dumps(sanitized_payload, default=str)}\n\n"
                f"Authoritative KB snippets:\n{json.dumps([c.model_dump() for c in kb_citations[:4]], default=str)}"
            ),
            schema_cls=EvidenceExtraction,
            fallback_fn=lambda: deterministic_ext,
        )
    # Preserve Memory Defense detections deterministically
    if redactions and not ext.detected_secrets:
        ext.detected_secrets = [r.redacted_preview for r in redactions]
    ext.missing_evidence = list(dict.fromkeys(deterministic_ext.missing_evidence + ext.missing_evidence))

    # Step 4: Draft + Adversarial claim_verifier (openai/gpt-oss-120b)
    all_citations = kb_citations + [c for c in reflect_citations if c.quote]

    def _build_grounded_draft() -> ClaimDraft:
        if custom:
            return ClaimDraft(action_summary="Review supplied documents before filing.",
                              claimed_amount_usd=amount, recommended_next_steps=deterministic_ext.missing_evidence)
        c_low = carrier.lower()
        if logger:
            return ClaimDraft(
                action_summary=(
                    "Hold the packet pending review of the logger evidence."
                    if deterministic_ext.missing_evidence or authority_overrides else
                    f"Review the logger export and screenshot before filing. {72 - hours}h remain."
                ),
                claimed_amount_usd=amount,
                cited_clauses=[
                    "dhl_global_forwarding_msa_2026.pdf Page 2, Clause 5.3 (Continuous logger CSV)",
                    "dhl_global_forwarding_msa_2026.pdf Page 3, Clause 7.2 (72-hour filing limit)",
                ],
                evidence_checklist_status=[logger["description"], *deterministic_ext.missing_evidence],
                recommended_next_steps=[
                    "Confirm device identity and complete trip coverage against the manifest.",
                    "Use the screenshot only as supporting evidence.",
                ],
            )
        if "maersk" in c_low and hours <= 48 and not deterministic_ext.missing_evidence:
            return ClaimDraft(
                action_summary=(
                    f"Dispatch Maersk Clause 8.2 / Clause 4.4 / Clause 1.3 fortified dispute packet "
                    f"(${amount:,.0f}) before the 48h window closes ({48 - hours}h remaining)."
                ),
                claimed_amount_usd=amount,
                cited_clauses=[
                    "maersk_freight_sla_2026.pdf Page 3, Clause 8.2 (48h Water-Ingress Filing)",
                    "maersk_freight_sla_2026.pdf Page 2, Clause 4.4 (VCI Poly-Liner + 500g Desiccant)",
                    "maersk_freight_sla_2026.pdf Page 1, Clause 1.3 (Gate Scan Clean-POD Rebuttal)",
                    "maersk_freight_sla_2026.pdf Page 4, Clause 10.1 (4-Angle Photos + Seal #MSK-884120)",
                ],
                rebuttal_points=[
                    "Clean POD signed by dock temp is rebutted under Clause 1.3 via timestamped 1h40m receiving gate scan.",
                    "Contributory negligence defense blocked under Clause 4.4 via verified VCI liner + 600g/pallet desiccant.",
                ],
                evidence_checklist_status=[
                    "PASS: 36 hours elapsed within the 48-hour sample window.",
                    "PASS: Container Seal #MSK-884120 & 4-angle roof-drip imagery",
                    "PASS: Commercial Invoice INV-2026-4410 ($48,500) + Packing List",
                ],
                recommended_next_steps=[
                    "Review the packet before simulated dispatch.",
                    "Trigger 72h Clause 8.4 joint-survey clock on Maersk portal",
                ],
            )
        if "fedex" in c_low and not deterministic_ext.missing_evidence:
            return ClaimDraft(
                action_summary=(
                    f"Escalate FedEx LTL Clause 8.5 strict double-stack crush packet (${amount:,.0f}) "
                    "to Senior Claims Escalation with active Clause 8.1 dock-hold."
                ),
                claimed_amount_usd=amount,
                cited_clauses=[
                    "fedex_freight_ltl_tariff_2026.pdf Page 3, Clause 8.5 (Double-Stack Strict Liability)",
                    "fedex_freight_ltl_tariff_2026.pdf Page 2, Clause 6.2 (4-Sided DO NOT DOUBLE STACK)",
                    "fedex_freight_ltl_tariff_2026.pdf Page 1, Clause 3.3 (New OEM Invoice Full Value)",
                    "fedex_freight_ltl_tariff_2026.pdf Page 3, Clause 8.1 (5-Business-Day Dock Retention)",
                ],
                rebuttal_points=[
                    "Clause 8.5 assigns 100% strict carrier liability because 4-sided placards + top crush photos exist.",
                    "Clause 3.3 overrides $0.50/lb used cap using OEM Invoice OEM-SOL-2026-119.",
                    "Clause 8.1 requires retaining the original crate for inspection.",
                ],
                evidence_checklist_status=[
                    "Dock-hold confirmation listed. Confirm retention for five business days.",
                ],
                recommended_next_steps=[
                    "Human Approver dispatches Senior Escalation packet under Clause 11.2",
                ],
            )
        return ClaimDraft(
            action_summary="Hold the packet for evidence and policy review.",
            claimed_amount_usd=amount,
            cited_clauses=[
                c.clause or c.filename or "carrier-contracts-kb"
                for c in kb_citations[:3]
                if c.clause or c.filename
            ]
            or ["Authoritative Carrier SLA Clause"],
            rebuttal_points=[],
            evidence_checklist_status=[f"BLOCKED: {m}" for m in (deterministic_ext.missing_evidence or ["Policy violation"])],
            recommended_next_steps=deterministic_ext.missing_evidence or ["Resolve policy gap before resubmitting"],
        )

    if custom:
        draft, r2, m2 = _build_grounded_draft(), 0, "manual_review"
    else:
        draft, r2, m2 = runner.run_structured(
            model=settings.groq_adjudication_model,
            system_prompt=(
                "You are CargoMem's claim drafting engine backed by Hindsight Day-30 Memory and carrier-contracts-kb. "
                "Cite exact PDF filenames, page numbers, and clause numbers. Never repeat redacted secrets."
            ),
            user_prompt=(
                f"Sanitized claim:\n{json.dumps(sanitized_payload, default=str)}\n\n"
                f"Hindsight Reflect synthesis:\n{reflect_summary}\n\n"
                f"KB citations:\n{json.dumps([c.model_dump() for c in kb_citations[:4]], default=str)}\n\n"
                f"Recalled experiences:\n{json.dumps([e.text for e in recalled_experiences[:4]], default=str)}"
            ),
            schema_cls=ClaimDraft,
            fallback_fn=_build_grounded_draft,
        )

    # A generated draft without references cannot be presented as grounded.
    if not custom and not draft.cited_clauses:
        draft = _build_grounded_draft()
        m2 = "fallback_missing_citations"

    def _build_adversarial_verdict() -> VerifierDecision:
        if authority_overrides or deterministic_ext.missing_evidence:
            reasons = list(deterministic_ext.missing_evidence)
            for ov in authority_overrides:
                reasons.append(f"{ov.authoritative_source} Page {ov.page} {ov.clause}: {ov.resolution}")
            remediations = []
            if custom or logger:
                remediations.extend(reasons)
            elif "dhl" in carrier.lower() and hours <= 72:
                remediations.append(f"Attach the raw TempTale CSV before the 72h cutoff ({72-hours}h left).")
                remediations.append("Run the review again with the raw CSV attached.")
            elif authority_overrides:
                remediations.append("Reject the conflicting memo and check the sample agreement.")
                remediations.append("Escalate to the claims supervisor for a documented exception review.")
            else:
                remediations.extend(deterministic_ext.missing_evidence)

            return VerifierDecision(
                approved_to_file=False,
                verdict="BLOCKED_BY_VERIFIER",
                rationale=(
                    "Filing paused. " + " ".join(reasons)
                ),
                rejection_reasons=reasons,
                required_remediations=remediations,
                authority_overrides=authority_overrides,
                confidence=0.97,
            )

        return VerifierDecision(
            approved_to_file=True,
            verdict="APPROVED",
            rationale=(
                f"{logger['description']} Confirm the device and trip coverage before signing."
                if logger else "Local checks passed. Confirm original documents and contract terms before sign-off."
            ),
            rejection_reasons=[],
            required_remediations=[],
            authority_overrides=[],
            confidence=0.95,
        )

    # Local blockers always take precedence. Only ask for model review when
    # the packet is eligible, avoiding another paid call on known blockers.
    if authority_overrides or deterministic_ext.missing_evidence:
        verifier, r3, m3 = _build_adversarial_verdict(), 0, "local_gate"
    else:
        verifier, r3, m3 = runner.run_structured(
            model=settings.groq_adjudication_model,
            system_prompt=(
                "You are claim_verifier, an ADVERSARIAL verifier whose job is to SAY NO to weak or policy-violating claims. "
                "Check strictly against authoritative carrier-contracts-kb clauses and past failed Experiences. "
                "If ANY required evidence is missing or any deadline is exceeded, set approved_to_file=false and verdict='BLOCKED_BY_VERIFIER'."
            ),
            user_prompt=(
                f"Extraction:\n{ext.model_dump_json()}\n"
                f"Draft:\n{draft.model_dump_json()}\n"
                f"Authority overrides:\n{json.dumps([a.model_dump() for a in authority_overrides], default=str)}\n"
                f"Hindsight Reflect:\n{reflect_summary}"
            ),
            schema_cls=VerifierDecision,
            fallback_fn=_build_adversarial_verdict,
        )

    if verifier.verdict != "APPROVED" or not verifier.approved_to_file:
        verifier.approved_to_file = False
        verifier.verdict = "BLOCKED_BY_VERIFIER"
    if verifier.approved_to_file:
        sim_outcome = "APPROVED"
        sim_payout = amount
    else:
        sim_outcome = "BLOCKED_PRE_DISPATCH"
        sim_payout = 0.0

    latency_ms = int((time.perf_counter() - t0) * 1000)
    inspector = HindsightInspectorPayload(
        recalled_experiences=recalled_experiences,
        mental_models=mental_models,
        verified_citations=all_citations,
        authority_overrides=authority_overrides,
        memory_defense_redactions=redactions,
        reflect_summary=reflect_summary,
        recall_latency_ms=recall_ms,
        reflect_latency_ms=reflect_ms,
        kb_search_latency_ms=kb_ms,
    )

    has_history = bool(recalled_experiences or reflect_citations)
    has_sources = has_history or bool(kb_citations)
    mode = next((m for m in (m2, m3, m1) if m not in {"live", "local_evidence"}), "live")
    side = AdjudicationSideResult(
        mode_label="Policy checks with Hindsight context" if has_sources else "Policy checks",
        bank_used=settings.day30_bank_id if has_history else (settings.kb_bank_id if kb_citations else "none"),
        extraction=ext,
        draft=draft,
        verifier=verifier,
        simulated_carrier_outcome=sim_outcome,  # type: ignore[arg-type]
        simulated_payout_usd=sim_payout,
        latency_ms=latency_ms,
        extraction_model=settings.groq_extraction_model,
        adjudication_model=settings.groq_adjudication_model,
        groq_mode=mode,
        retries_used=r1 + r2 + r3,
    )
    return side, inspector


def adjudicate_split(req: AdjudicateRequest) -> SplitAdjudicationResponse:
    payload = _resolve_claim_payload(req)
    report = None
    if req.logger_csv is not None:
        if req.scenario_id != LOGGER_SCENARIO:
            raise ValueError("Logger CSV review is available only for the DHL cold-chain scenario.")
        report = read_logger_csv(req.logger_csv)
        # Do not put raw measurements, dates or device identifiers in prompts.
        description = (
            f"Logger CSV passed format checks with {report.readings} readings every 15 minutes. "
            f"Observed peak {report.peak_c:g} °C. Estimated time outside 2–8 °C: {report.excursion_minutes} minutes."
        )
        payload.update(
            title="Cold-chain excursion with logger export (DHL)",
            ops_notes="The original screenshot is supporting evidence. " + description,
            attached_evidence=[*payload["attached_evidence"], "Raw TempTale CSV checked locally."],
            logger_summary={"description": description, "excursion_minutes": report.excursion_minutes},
        )

    def sanitize(value):
        if isinstance(value, str):
            return redact_secrets(value)[0]
        if isinstance(value, list):
            return [sanitize(item) for item in value]
        if isinstance(value, dict):
            return {sanitize(k): sanitize(v) for k, v in value.items()}
        return value
    payload = {k: v if k == "ops_notes" else sanitize(v) for k, v in payload.items()}
    runner = HardenedGroqRunner()

    stateless = _run_stateless_side({**payload, "ops_notes": redact_secrets(payload["ops_notes"])[0]}, runner)
    cargomem, inspector = _run_cargomem_side(payload, runner)

    if stateless.simulated_carrier_outcome == "DENIED" and cargomem.simulated_carrier_outcome == "APPROVED":
        flip = "DENIED -> APPROVED"
        protected = cargomem.simulated_payout_usd
    elif cargomem.simulated_carrier_outcome == "BLOCKED_PRE_DISPATCH":
        flip = "HOLD FOR REVIEW"
        protected = 0.0
    else:
        flip = f"{stateless.simulated_carrier_outcome} -> {cargomem.simulated_carrier_outcome}"
        protected = cargomem.simulated_payout_usd

    packet_id = f"pkt-{payload['scenario_id']}-{secrets.token_hex(12)}"
    response = SplitAdjudicationResponse(
        scenario_id=payload["scenario_id"],
        title=payload["title"],
        carrier=payload["carrier"],
        claimed_amount_usd=float(payload["claimed_amount_usd"]),
        hours_since_delivery=int(payload["hours_since_delivery"]),
        outcome_flip=flip,
        value_protected_usd=protected,
        stateless=stateless,
        cargomem=cargomem,
        hindsight_inspector=inspector,
        logger_report=report,
        human_approval_required=True,
        packet_id=packet_id,
    )
    PACKET_CACHE[packet_id] = response
    return response


def approve_and_dispatch(req: HumanApprovalRequest) -> HumanApprovalResponse:
    settings = get_settings()
    with packet_lock:
        cached = PACKET_CACHE.get(req.packet_id)
        if (not cached or cached.scenario_id != req.scenario_id
                or not cached.cargomem.verifier.approved_to_file or req.packet_id in DISPATCH_LOG):
            return HumanApprovalResponse(dispatched=False, packet_id=req.packet_id, status="BLOCKED",
                                         message="Unknown, mismatched, blocked or already signed packet.")
        DISPATCH_LOG[req.packet_id] = {
            "scenario_id": req.scenario_id,
            "approver": req.approver_name,
            "override": req.override_verifier_block,
            "notes": req.approval_notes,
        }
    doc_id = f"dispatch-{req.packet_id}"
    summary = (
        f"Human Approver ({req.approver_name}) simulated dispatch of dispute packet {req.packet_id} for {req.scenario_id}. "
        f"Override={req.override_verifier_block}. Notes: {req.approval_notes or 'Standard dispatch'}"
    )
    try:
        retain_safe(
            bank_id=settings.day30_bank_id,
            content=summary,
            context="human_approver_dispatch",
            document_id=doc_id,
            tags=["dispatch:approved", f"scenario:{req.scenario_id}"],
            retain_async=True,
        )
    except Exception:
        doc_id = None

    return HumanApprovalResponse(
        dispatched=True,
        packet_id=req.packet_id,
        status="DISPATCHED",
        message="Simulated dispatch. " + ("Retention queued." if doc_id else "Local only. No memory saved."),
        retained_document_id=doc_id,
    )
