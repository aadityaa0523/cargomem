export interface ScenarioItem {
  scenario_id: string
  title: string
  short_label: string
  carrier: string
  claim_type: string
  claimed_amount_usd: number
  hours_since_delivery: number
  image_filename: string
  pod_status: string
  manifest: Record<string, unknown>
  invoice: Record<string, unknown>
  attached_evidence: string[]
  ops_notes: string
  expected_stateless_flaw: string
  expected_cargomem_outcome: string
}

export interface SecretRedactionEvent {
  rule_name: string
  pattern_type: string
  redacted_preview: string
  location: string
}

export interface AuthorityOverrideAlert {
  conflicting_claim: string
  authoritative_source: string
  page: number | null
  clause: string
  resolution: string
  severity: 'HIGH' | 'CRITICAL'
}

export interface HindsightCitation {
  source_bank: string
  document_id?: string | null
  filename?: string | null
  page?: number | null
  clause?: string | null
  fact_id?: string | null
  quote: string
}

export interface RecalledExperience {
  id?: string | null
  document_id?: string | null
  fact_type: string
  text: string
  context?: string | null
  score?: number | null
  tags: string[]
}

export interface MentalModelView {
  id: string
  name: string
  source_query: string
  content: string
  last_refreshed_at?: string | null
}

export interface EvidenceExtraction {
  carrier: string
  claim_type: string
  bol_number: string
  claimed_amount_usd: number
  hours_since_delivery: number
  pod_exception_noted: boolean
  packaging_compliant: boolean
  missing_evidence: string[]
  visual_findings: string[]
  detected_secrets: string[]
  conflicting_rules_detected: string[]
}

export interface ClaimDraft {
  action_summary: string
  claimed_amount_usd: number
  cited_clauses: string[]
  rebuttal_points: string[]
  evidence_checklist_status: string[]
  recommended_next_steps: string[]
}

export interface VerifierDecision {
  approved_to_file: boolean
  verdict: 'APPROVED' | 'DENIED' | 'BLOCKED_BY_VERIFIER'
  rationale: string
  rejection_reasons: string[]
  required_remediations: string[]
  authority_overrides: AuthorityOverrideAlert[]
  confidence: number
}

export interface AdjudicationSideResult {
  mode_label: string
  bank_used: string
  extraction: EvidenceExtraction
  draft: ClaimDraft
  verifier: VerifierDecision
  simulated_carrier_outcome: 'APPROVED' | 'DENIED' | 'BLOCKED_PRE_DISPATCH'
  simulated_payout_usd: number
  latency_ms: number
  extraction_model: string
  adjudication_model: string
  groq_mode: string
  retries_used: number
}

export interface HindsightInspectorPayload {
  recalled_experiences: RecalledExperience[]
  mental_models: MentalModelView[]
  verified_citations: HindsightCitation[]
  authority_overrides: AuthorityOverrideAlert[]
  memory_defense_redactions: SecretRedactionEvent[]
  reflect_summary: string
  recall_latency_ms: number
  reflect_latency_ms: number
  kb_search_latency_ms: number
}

export interface LoggerReport {
  readings: number
  temperatures_c: number[]
  serial: string
  peak_c: number
  excursion_minutes: number
  start: string
  end: string
}

export interface SplitAdjudicationResponse {
  logger_report?: LoggerReport | null
  scenario_id: string
  title: string
  carrier: string
  claimed_amount_usd: number
  hours_since_delivery: number
  outcome_flip: string
  value_protected_usd: number
  stateless: AdjudicationSideResult
  cargomem: AdjudicationSideResult
  hindsight_inspector: HindsightInspectorPayload
  human_approval_required: boolean
  packet_id: string
}

export interface InjectMemoryResponse {
  success: boolean
  bank_id: string
  document_id: string
  sanitized_content: string
  redactions: SecretRedactionEvent[]
  authority_overrides: AuthorityOverrideAlert[]
  kb_citations: HindsightCitation[]
  reflect_verdict: string
}

export interface HumanApprovalResponse {
  dispatched: boolean
  packet_id: string
  status: string
  message: string
  retained_document_id?: string | null
}

export interface BenchmarkModeMetrics {
  mode: string
  approval_rate_pct: number
  repeat_mistake_rate_pct: number
  policy_compliance_pct: number
  median_recall_latency_ms: number
  total_cases: number
  total_recovered_usd: number
}

export interface BenchmarkCaseResult {
  case_id: string
  carrier: string
  claim_type: string
  mode: string
  verdict: string
  expected_outcome: string
  compliant: boolean
  repeat_mistake: boolean
  recall_latency_ms: number
  recovered_usd: number
}

export interface BenchmarkReport {
  generated_at: string
  dataset_size: number
  modes: BenchmarkModeMetrics[]
  cases: BenchmarkCaseResult[]
}
