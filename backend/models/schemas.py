from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field


class SecretRedactionEvent(BaseModel):
    rule_name: str
    pattern_type: str
    redacted_preview: str
    location: str = "ops_notes"


class AuthorityOverrideAlert(BaseModel):
    conflicting_claim: str
    authoritative_source: str
    page: int | None = None
    clause: str
    resolution: str
    severity: Literal["HIGH", "CRITICAL"] = "CRITICAL"


class HindsightCitation(BaseModel):
    source_bank: str
    document_id: str | None = None
    filename: str | None = None
    page: int | None = None
    clause: str | None = None
    fact_id: str | None = None
    quote: str


class RecalledExperience(BaseModel):
    id: str | None = None
    document_id: str | None = None
    fact_type: str = "experience"
    text: str
    context: str | None = None
    score: float | None = None
    tags: list[str] = Field(default_factory=list)


class MentalModelView(BaseModel):
    id: str
    name: str
    source_query: str
    content: str = ""
    last_refreshed_at: str | None = None


class EvidenceExtraction(BaseModel):
    carrier: str
    claim_type: str
    bol_number: str = ""
    claimed_amount_usd: float = 0.0
    hours_since_delivery: int = 0
    pod_exception_noted: bool = False
    packaging_compliant: bool = True
    missing_evidence: list[str] = Field(default_factory=list)
    visual_findings: list[str] = Field(default_factory=list)
    detected_secrets: list[str] = Field(default_factory=list)
    conflicting_rules_detected: list[str] = Field(default_factory=list)


class ClaimDraft(BaseModel):
    action_summary: str
    claimed_amount_usd: float
    cited_clauses: list[str] = Field(default_factory=list)
    rebuttal_points: list[str] = Field(default_factory=list)
    evidence_checklist_status: list[str] = Field(default_factory=list)
    recommended_next_steps: list[str] = Field(default_factory=list)


class VerifierDecision(BaseModel):
    approved_to_file: bool
    verdict: Literal["APPROVED", "DENIED", "BLOCKED_BY_VERIFIER"]
    rationale: str
    rejection_reasons: list[str] = Field(default_factory=list)
    required_remediations: list[str] = Field(default_factory=list)
    authority_overrides: list[AuthorityOverrideAlert] = Field(default_factory=list)
    confidence: float = Field(default=0.85, ge=0.0, le=1.0)


class AdjudicationSideResult(BaseModel):
    mode_label: str
    bank_used: str
    extraction: EvidenceExtraction
    draft: ClaimDraft
    verifier: VerifierDecision
    simulated_carrier_outcome: Literal["APPROVED", "DENIED", "BLOCKED_PRE_DISPATCH"]
    simulated_payout_usd: float
    latency_ms: int
    extraction_model: str
    adjudication_model: str
    groq_mode: str = "live"
    retries_used: int = 0


class HindsightInspectorPayload(BaseModel):
    recalled_experiences: list[RecalledExperience] = Field(default_factory=list)
    mental_models: list[MentalModelView] = Field(default_factory=list)
    verified_citations: list[HindsightCitation] = Field(default_factory=list)
    authority_overrides: list[AuthorityOverrideAlert] = Field(default_factory=list)
    memory_defense_redactions: list[SecretRedactionEvent] = Field(default_factory=list)
    reflect_summary: str = ""
    recall_latency_ms: int = 0
    reflect_latency_ms: int = 0
    kb_search_latency_ms: int = 0


class LoggerReport(BaseModel):
    readings: int
    temperatures_c: list[float]
    serial: str
    peak_c: float
    excursion_minutes: int
    start: str
    end: str


class SplitAdjudicationResponse(BaseModel):
    scenario_id: str
    title: str
    carrier: str
    claimed_amount_usd: float
    hours_since_delivery: int
    outcome_flip: str
    value_protected_usd: float
    stateless: AdjudicationSideResult
    cargomem: AdjudicationSideResult
    hindsight_inspector: HindsightInspectorPayload
    logger_report: LoggerReport | None = None
    human_approval_required: bool = True
    packet_id: str


class AdjudicateRequest(BaseModel):
    scenario_id: str | None = None
    logger_csv: str | None = None
    carrier: str | None = None
    claim_type: str | None = None
    claimed_amount_usd: float | None = Field(None, gt=0, allow_inf_nan=False)
    hours_since_delivery: int | None = Field(None, ge=0)
    pod_status: str | None = None
    manifest: dict[str, Any] | None = None
    invoice: dict[str, Any] | None = None
    attached_evidence: list[str] | None = None
    ops_notes: str | None = None
    image_base64: str | None = None


class InjectMemoryRequest(BaseModel):
    content: str
    context: str = "live_ops_rule_injection"
    document_id: str = "live-demo-rule-001"
    tags: list[str] = Field(default_factory=lambda: ["demo:live-injection"])
    run_reflect_check: bool = True


class InjectMemoryResponse(BaseModel):
    success: bool
    bank_id: str
    document_id: str
    sanitized_content: str
    redactions: list[SecretRedactionEvent] = Field(default_factory=list)
    authority_overrides: list[AuthorityOverrideAlert] = Field(default_factory=list)
    kb_citations: list[HindsightCitation] = Field(default_factory=list)
    reflect_verdict: str = ""


class HumanApprovalRequest(BaseModel):
    packet_id: str
    scenario_id: str
    approver_name: str = "Senior Claims Director"
    override_verifier_block: bool = False
    approval_notes: str = ""


class HumanApprovalResponse(BaseModel):
    dispatched: bool
    packet_id: str
    status: str
    message: str
    retained_document_id: str | None = None


class ResetDemoResponse(BaseModel):
    success: bool
    message: str
    kb_documents: int
    day1_memories: int
    day30_memories: int
    mental_models: int
    directives: int


class BenchmarkModeMetrics(BaseModel):
    mode: str
    approval_rate_pct: float
    repeat_mistake_rate_pct: float
    policy_compliance_pct: float
    median_recall_latency_ms: float
    total_cases: int
    total_recovered_usd: float


class BenchmarkCaseResult(BaseModel):
    case_id: str
    carrier: str
    claim_type: str
    mode: str
    verdict: str
    expected_outcome: str
    compliant: bool
    repeat_mistake: bool
    recall_latency_ms: float
    recovered_usd: float


class BenchmarkReport(BaseModel):
    generated_at: str
    dataset_size: int
    modes: list[BenchmarkModeMetrics]
    cases: list[BenchmarkCaseResult]
