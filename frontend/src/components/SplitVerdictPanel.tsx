import React, { useState } from 'react'
import {
  AlertOctagon,
  ArrowRight,
  BadgeCheck,
  Ban,
  Brain,
  CheckCircle2,
  Clock,
  Cpu,
  FileText,
  Loader2,
  Send,
  ShieldCheck,
  XCircle,
} from 'lucide-react'
import type { HumanApprovalResponse, ScenarioItem, SplitAdjudicationResponse } from '../types'

interface Props {
  result: SplitAdjudicationResponse | null
  activeScenario: ScenarioItem | null
  loading: boolean
  approving: boolean
  approvalReceipt: HumanApprovalResponse | null
  onApproveDispatch: (overrideBlock: boolean, notes: string) => void
}

export const SplitVerdictPanel: React.FC<Props> = ({
  result,
  activeScenario,
  loading,
  approving,
  approvalReceipt,
  onApproveDispatch,
}) => {
  const [overrideBlock, setOverrideBlock] = useState(false)
  const [approvalNotes, setApprovalNotes] = useState('')

  if (loading) {
    return (
      <section className="flex flex-col items-center justify-center bg-slate-900/60 border border-slate-800 rounded-xl p-8 h-full">
        <Loader2 className="w-8 h-8 text-cyan-400 animate-spin mb-3" />
        <p className="text-sm font-semibold text-slate-200">Running Band AI Adversarial Adjudication...</p>
        <p className="text-xs text-slate-400 mt-1">
          evidence_analyst (qwen/qwen3-32b) → Hindsight recall/reflect + KB → claim_verifier (gpt-oss-120b)
        </p>
      </section>
    )
  }

  if (!result) {
    return (
      <section className="flex flex-col items-center justify-center bg-slate-900/60 border border-slate-800 rounded-xl p-8 h-full text-center">
        <Brain className="w-10 h-10 text-cyan-400/70 mb-3" />
        <h3 className="text-base font-semibold text-slate-200">Select a Cargo Dispute Scenario</h3>
        <p className="text-xs text-slate-400 max-w-md mt-1">
          Compare Stateless Groq (Cold Start) side-by-side against CargoMem (Day-30 Hindsight + Linked Contract Knowledge Bank).
        </p>
      </section>
    )
  }

  const { stateless, cargomem } = result
  const isBlocked = !cargomem.verifier.approved_to_file
  const isFlipWon = result.outcome_flip === 'DENIED -> APPROVED'

  return (
    <section className="flex flex-col gap-3 bg-slate-900/60 border border-slate-800 rounded-xl p-4 h-full overflow-y-auto">
      {/* Top Evidence & Outcome Flip Banner */}
      <div className="flex flex-col lg:flex-row gap-3 bg-slate-950/80 border border-slate-800 rounded-xl p-3">
        {activeScenario?.image_filename && (
          <img
            src={`/api/scenarios/${activeScenario.scenario_id}/image`}
            alt={result.title}
            className="w-full lg:w-56 h-32 object-cover rounded-lg border border-slate-700 shrink-0"
          />
        )}
        <div className="flex-1 flex flex-col justify-between gap-2 min-w-0">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-[10px] font-mono uppercase px-2 py-0.5 rounded bg-slate-800 text-slate-300 border border-slate-700">
                {result.carrier}
              </span>
              <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-slate-800 text-slate-300 border border-slate-700 inline-flex items-center gap-1">
                <Clock className="w-3 h-3 text-cyan-400" />
                {result.hours_since_delivery}h post-delivery
              </span>
              <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-slate-800 text-emerald-300 border border-slate-700">
                Claimed: ${result.claimed_amount_usd.toLocaleString()}
              </span>
            </div>
            <h2 className="text-sm font-bold text-slate-100 mt-1.5 leading-snug">{result.title}</h2>
            {activeScenario && (
              <p className="text-[11px] text-slate-400 mt-1 line-clamp-2">{activeScenario.ops_notes}</p>
            )}
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-slate-800/80">
            <div className="flex items-center gap-2">
              <span className="text-[11px] text-slate-400 uppercase tracking-wide">Outcome Delta:</span>
              <span
                className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-bold ${
                  isFlipWon
                    ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/40'
                    : 'bg-amber-500/20 text-amber-300 border border-amber-500/40'
                }`}
              >
                {result.outcome_flip}
              </span>
            </div>
            <span className="text-xs font-semibold text-cyan-300 font-mono">
              Value Protected: ${result.value_protected_usd.toLocaleString()}
            </span>
          </div>
        </div>
      </div>

      {/* Split Verdict Comparison */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-3">
        {/* LEFT: Stateless Groq */}
        <div className="flex flex-col gap-2.5 bg-slate-950/70 border border-rose-500/30 rounded-xl p-3.5">
          <div className="flex items-center justify-between gap-2">
            <div>
              <span className="text-[10px] font-mono uppercase text-rose-400">Baseline (Memory OFF)</span>
              <h3 className="text-sm font-bold text-slate-100">Stateless Groq</h3>
            </div>
            <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-bold bg-rose-500/20 text-rose-300 border border-rose-500/40">
              <XCircle className="w-3.5 h-3.5" />
              CARRIER: {stateless.simulated_carrier_outcome}
            </span>
          </div>

          <div className="flex flex-wrap items-center gap-1.5 text-[10px] text-slate-400 font-mono">
            <Cpu className="w-3 h-3 text-slate-500" />
            <span>{stateless.adjudication_model}</span>
            <span>•</span>
            <span>{stateless.latency_ms}ms</span>
            <span>•</span>
            <span>Bank: {stateless.bank_used} (0 facts)</span>
          </div>

          <div className="bg-slate-900/90 border border-slate-800 rounded-lg p-2.5 text-xs">
            <p className="text-[10px] font-semibold uppercase text-slate-400 mb-1">Stateless Draft Action</p>
            <p className="text-slate-200 leading-relaxed">{stateless.draft.action_summary}</p>
          </div>

          <div className="bg-rose-950/20 border border-rose-500/20 rounded-lg p-2.5 text-xs">
            <p className="text-[10px] font-semibold uppercase text-rose-300 mb-1">Why Cold-Start Fails</p>
            <p className="text-slate-300 leading-relaxed">{stateless.verifier.rationale}</p>
            <ul className="mt-1.5 space-y-1 text-[11px] text-rose-200/80 list-disc list-inside">
              {stateless.draft.cited_clauses.map((c, idx) => (
                <li key={idx}>{c}</li>
              ))}
            </ul>
          </div>

          <div className="mt-auto pt-2 border-t border-slate-800 flex items-center justify-between text-xs">
            <span className="text-slate-400">Simulated Recovery</span>
            <span className="font-mono font-bold text-rose-400">
              ${stateless.simulated_payout_usd.toLocaleString()}
            </span>
          </div>
        </div>

        {/* RIGHT: CargoMem Day-30 Hindsight + Linked KB */}
        <div
          className={`flex flex-col gap-2.5 bg-slate-950/70 rounded-xl p-3.5 border ${
            isBlocked ? 'border-amber-500/40' : 'border-emerald-500/40'
          }`}
        >
          <div className="flex items-center justify-between gap-2">
            <div>
              <span className="text-[10px] font-mono uppercase text-cyan-400">
                Day-30 Memory + Linked KB
              </span>
              <h3 className="text-sm font-bold text-slate-100">CargoMem Adjudicator</h3>
            </div>
            <span
              className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-bold ${
                isBlocked
                  ? 'bg-amber-500/20 text-amber-300 border border-amber-500/40'
                  : 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/40'
              }`}
            >
              {isBlocked ? <Ban className="w-3.5 h-3.5" /> : <BadgeCheck className="w-3.5 h-3.5" />}
              {cargomem.verifier.verdict}
            </span>
          </div>

          <div className="flex flex-wrap items-center gap-1.5 text-[10px] text-slate-400 font-mono">
            <ShieldCheck className="w-3 h-3 text-cyan-400" />
            <span>{cargomem.extraction_model} + {cargomem.adjudication_model}</span>
            <span>•</span>
            <span>{cargomem.latency_ms}ms</span>
            <span>•</span>
            <span>Retries: {cargomem.retries_used}</span>
          </div>

          <div className="bg-slate-900/90 border border-slate-800 rounded-lg p-2.5 text-xs">
            <p className="text-[10px] font-semibold uppercase text-cyan-300 mb-1">
              evidence_analyst Signals
            </p>
            <ul className="space-y-1 text-[11px] text-slate-200">
              {cargomem.extraction.visual_findings.map((vf, idx) => (
                <li key={idx} className="flex items-start gap-1.5">
                  <CheckCircle2 className="w-3.5 h-3.5 text-cyan-400 shrink-0 mt-0.5" />
                  <span>{vf}</span>
                </li>
              ))}
              {cargomem.extraction.missing_evidence.map((me, idx) => (
                <li key={`m-${idx}`} className="flex items-start gap-1.5 text-amber-300">
                  <AlertOctagon className="w-3.5 h-3.5 shrink-0 mt-0.5" />
                  <span>MISSING: {me}</span>
                </li>
              ))}
            </ul>
          </div>

          <div
            className={`rounded-lg p-2.5 text-xs border ${
              isBlocked
                ? 'bg-amber-950/25 border-amber-500/30'
                : 'bg-emerald-950/20 border-emerald-500/25'
            }`}
          >
            <p
              className={`text-[10px] font-semibold uppercase mb-1 ${
                isBlocked ? 'text-amber-300' : 'text-emerald-300'
              }`}
            >
              claim_verifier Adversarial Gate ({Math.round(cargomem.verifier.confidence * 100)}% conf.)
            </p>
            <p className="text-slate-200 leading-relaxed">{cargomem.verifier.rationale}</p>

            {cargomem.verifier.required_remediations.length > 0 && (
              <ul className="mt-1.5 space-y-1 text-[11px] text-amber-200 list-disc list-inside">
                {cargomem.verifier.required_remediations.map((rem, idx) => (
                  <li key={idx}>{rem}</li>
                ))}
              </ul>
            )}

            {cargomem.draft.cited_clauses.length > 0 && (
              <div className="mt-2 flex flex-wrap gap-1">
                {cargomem.draft.cited_clauses.map((cl, idx) => (
                  <span
                    key={idx}
                    className="inline-flex items-center gap-1 text-[10px] px-1.5 py-0.5 rounded bg-slate-900 border border-slate-700 text-cyan-200"
                  >
                    <FileText className="w-2.5 h-2.5 text-cyan-400" />
                    {cl}
                  </span>
                ))}
              </div>
            )}
          </div>

          <div className="mt-auto pt-2 border-t border-slate-800 flex items-center justify-between text-xs">
            <span className="text-slate-400">
              {isBlocked ? 'Prevented Bad Filing Loss' : 'Projected Settlement'}
            </span>
            <span className={`font-mono font-bold ${isBlocked ? 'text-amber-300' : 'text-emerald-400'}`}>
              {isBlocked
                ? `$${result.claimed_amount_usd.toLocaleString()} Protected`
                : `$${cargomem.simulated_payout_usd.toLocaleString()} APPROVED`}
            </span>
          </div>
        </div>
      </div>

      {/* Explicit Human Approver Gate */}
      <div className="bg-slate-950/90 border border-slate-800 rounded-xl p-3 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="flex flex-col gap-1">
          <div className="flex items-center gap-2">
            <span className="text-xs font-bold uppercase tracking-wide text-slate-200">
              human_approver Gate
            </span>
            <span className="text-[10px] font-mono text-slate-400">Packet: {result.packet_id}</span>
          </div>
          <p className="text-[11px] text-slate-400">
            {isBlocked
              ? 'Dispatch is locked by claim_verifier. Remediate missing items or enable supervisor override.'
              : 'All authoritative contract clauses & evidence checks passed. Ready to dispatch.'}
          </p>
          {isBlocked && (
            <label className="inline-flex items-center gap-2 text-[11px] text-amber-300 mt-0.5 cursor-pointer">
              <input
                type="checkbox"
                checked={overrideBlock}
                onChange={(e) => setOverrideBlock(e.target.checked)}
                className="rounded border-slate-700 bg-slate-900"
              />
              Supervisor Override (unlock blocked packet)
            </label>
          )}
        </div>

        <div className="flex items-center gap-2 shrink-0">
          <input
            type="text"
            value={approvalNotes}
            onChange={(e) => setApprovalNotes(e.target.value)}
            placeholder="Approver sign-off note..."
            className="bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-1.5 text-xs text-slate-100 w-44"
          />
          <button
            onClick={() => onApproveDispatch(overrideBlock, approvalNotes)}
            disabled={approving || (isBlocked && !overrideBlock)}
            className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-xs font-bold transition ${
              isBlocked && !overrideBlock
                ? 'bg-slate-800 text-slate-500 border border-slate-700 cursor-not-allowed'
                : 'bg-emerald-600 hover:bg-emerald-500 text-white shadow-sm shadow-emerald-600/20'
            }`}
          >
            {approving ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Send className="w-3.5 h-3.5" />}
            Approve & Dispatch
            <ArrowRight className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {approvalReceipt && (
        <div
          className={`rounded-lg px-3 py-2 text-xs border flex items-center justify-between ${
            approvalReceipt.dispatched
              ? 'bg-emerald-950/30 border-emerald-500/40 text-emerald-200'
              : 'bg-amber-950/30 border-amber-500/40 text-amber-200'
          }`}
        >
          <span>{approvalReceipt.message}</span>
          {approvalReceipt.retained_document_id && (
            <span className="font-mono text-[10px] px-2 py-0.5 rounded bg-slate-900 border border-slate-700">
              doc_id: {approvalReceipt.retained_document_id}
            </span>
          )}
        </div>
      )}
    </section>
  )
}
