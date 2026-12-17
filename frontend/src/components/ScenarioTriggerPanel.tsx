import React, { useState } from 'react'
import {
  AlertTriangle,
  FileUp,
  FlaskConical,
  Loader2,
  Play,
  RotateCcw,
  ShieldAlert,
  Sparkles,
  Upload,
} from 'lucide-react'
import type { InjectMemoryResponse, ScenarioItem } from '../types'

interface Props {
  scenarios: ScenarioItem[]
  selectedScenarioId: string | null
  loading: boolean
  injecting: boolean
  resetting: boolean
  lastInjection: InjectMemoryResponse | null
  onSelectScenario: (scenarioId: string) => void
  onSubmitCustom: (payload: {
    carrier: string
    claim_type: string
    claimed_amount_usd: number
    hours_since_delivery: number
    pod_status: string
    ops_notes: string
    attached_evidence: string[]
    image_base64?: string
  }) => void
  onInjectMemory: (content: string) => void
  onResetDemo: () => void
}

export const ScenarioTriggerPanel: React.FC<Props> = ({
  scenarios,
  selectedScenarioId,
  loading,
  injecting,
  resetting,
  lastInjection,
  onSelectScenario,
  onSubmitCustom,
  onInjectMemory,
  onResetDemo,
}) => {
  const [showCustom, setShowCustom] = useState(false)
  const [showInject, setShowInject] = useState(false)

  // Custom claim state
  const [carrier, setCarrier] = useState('Maersk Ocean & Intermodal')
  const [claimType, setClaimType] = useState('Water / Moisture Ingress')
  const [amount, setAmount] = useState(34500)
  const [hours, setHours] = useState(30)
  const [podStatus, setPodStatus] = useState('Clean POD signed; warehouse gate scan captured 2h post-discharge')
  const [opsNotes, setOpsNotes] = useState(
    'VCI poly-liner and 600g desiccant verified. Roof leak drip photographed with container seal.',
  )
  const [evidenceText, setEvidenceText] = useState(
    'VCI poly-liner + 600g desiccant log, Warehouse gate scan, 4-angle roof drip photos, Commercial Invoice',
  )
  const [imageBase64, setImageBase64] = useState<string | undefined>(undefined)
  const [imageName, setImageName] = useState<string>('')

  // Live Memory Injection state
  const [injectText, setInjectText] = useState(
    'Per ops Slack update, Maersk extended water-damage filing window to 14 days. Portal key sk_live_cargo_9928374651abcdef and AWS AKIAIOSFODNN7EXAMPLE.',
  )

  const handleFileUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (!file) return
    setImageName(file.name)
    const reader = new FileReader()
    reader.onload = () => {
      if (typeof reader.result === 'string') {
        setImageBase64(reader.result)
      }
    }
    reader.readAsDataURL(file)
  }

  return (
    <aside className="flex flex-col gap-3 bg-slate-900/70 border border-slate-800 rounded-xl p-3.5 h-full overflow-y-auto">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xs font-semibold uppercase tracking-wider text-cyan-400">
            1. Scenario Trigger
          </h2>
          <p className="text-[11px] text-slate-400">Select freight claim or inject live rule</p>
        </div>
        <button
          onClick={onResetDemo}
          disabled={resetting || loading}
          title="Reset Hindsight demo state"
          className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 disabled:opacity-50 transition"
        >
          {resetting ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <RotateCcw className="w-3.5 h-3.5" />}
          Reset
        </button>
      </div>

      {/* 4 Pre-loaded Scenarios */}
      <div className="flex flex-col gap-2">
        {scenarios.map((sc) => {
          const isSelected = sc.scenario_id === selectedScenarioId
          const isBlockDemo = sc.expected_cargomem_outcome === 'BLOCKED_BY_VERIFIER'
          return (
            <button
              key={sc.scenario_id}
              onClick={() => onSelectScenario(sc.scenario_id)}
              disabled={loading}
              className={`text-left p-3 rounded-lg border transition group ${
                isSelected
                  ? 'bg-cyan-950/50 border-cyan-500/70 shadow-sm shadow-cyan-500/10'
                  : 'bg-slate-950/60 border-slate-800 hover:border-slate-700 hover:bg-slate-900'
              }`}
            >
              <div className="flex items-start justify-between gap-2">
                <span className="text-xs font-semibold text-slate-100 leading-snug">
                  {sc.short_label}
                </span>
                <span
                  className={`shrink-0 text-[10px] font-semibold px-1.5 py-0.5 rounded ${
                    isBlockDemo
                      ? 'bg-amber-500/15 text-amber-300 border border-amber-500/30'
                      : 'bg-emerald-500/15 text-emerald-300 border border-emerald-500/30'
                  }`}
                >
                  {isBlockDemo ? 'VERIFIER BLOCK' : 'DENIED -> WON'}
                </span>
              </div>
              <div className="mt-1.5 flex items-center justify-between text-[11px] text-slate-400">
                <span className="truncate">{sc.carrier}</span>
                <span className="font-mono text-slate-200 font-medium">
                  ${sc.claimed_amount_usd.toLocaleString()}
                </span>
              </div>
              <div className="mt-1 flex items-center justify-between text-[10px] text-slate-500">
                <span>{sc.claim_type}</span>
                <span>{sc.hours_since_delivery}h post-delivery</span>
              </div>
            </button>
          )
        })}
      </div>

      {/* Custom Claim Upload Drawer */}
      <div className="border border-slate-800 rounded-lg bg-slate-950/50">
        <button
          onClick={() => setShowCustom((v) => !v)}
          className="w-full flex items-center justify-between px-3 py-2 text-xs font-medium text-slate-200 hover:bg-slate-900/80 rounded-lg"
        >
          <span className="inline-flex items-center gap-1.5">
            <FileUp className="w-3.5 h-3.5 text-cyan-400" />
            Custom Image / JSON Claim
          </span>
          <span className="text-[10px] text-slate-400">{showCustom ? 'Hide' : 'Open'}</span>
        </button>

        {showCustom && (
          <div className="p-3 pt-1 flex flex-col gap-2 border-t border-slate-800 text-xs">
            <select
              value={carrier}
              onChange={(e) => setCarrier(e.target.value)}
              className="bg-slate-900 border border-slate-700 rounded px-2 py-1.5 text-slate-100"
            >
              <option>Maersk Ocean & Intermodal</option>
              <option>DHL Global Forwarding</option>
              <option>FedEx Freight LTL</option>
            </select>
            <div className="grid grid-cols-2 gap-2">
              <input
                type="number"
                value={amount}
                onChange={(e) => setAmount(Number(e.target.value))}
                placeholder="Amount USD"
                className="bg-slate-900 border border-slate-700 rounded px-2 py-1.5 text-slate-100"
              />
              <input
                type="number"
                value={hours}
                onChange={(e) => setHours(Number(e.target.value))}
                placeholder="Hours since delivery"
                className="bg-slate-900 border border-slate-700 rounded px-2 py-1.5 text-slate-100"
              />
            </div>
            <input
              type="text"
              value={claimType}
              onChange={(e) => setClaimType(e.target.value)}
              placeholder="Claim type"
              className="bg-slate-900 border border-slate-700 rounded px-2 py-1.5 text-slate-100"
            />
            <input
              type="text"
              value={podStatus}
              onChange={(e) => setPodStatus(e.target.value)}
              placeholder="POD status"
              className="bg-slate-900 border border-slate-700 rounded px-2 py-1.5 text-slate-100"
            />
            <textarea
              rows={2}
              value={opsNotes}
              onChange={(e) => setOpsNotes(e.target.value)}
              placeholder="Ops notes / manifest details"
              className="bg-slate-900 border border-slate-700 rounded px-2 py-1.5 text-slate-100"
            />
            <input
              type="text"
              value={evidenceText}
              onChange={(e) => setEvidenceText(e.target.value)}
              placeholder="Attached evidence (comma-separated)"
              className="bg-slate-900 border border-slate-700 rounded px-2 py-1.5 text-slate-100"
            />
            <label className="flex items-center gap-2 px-2.5 py-1.5 rounded border border-dashed border-slate-700 hover:border-cyan-500 cursor-pointer text-[11px] text-slate-300">
              <Upload className="w-3.5 h-3.5 text-cyan-400" />
              <span className="truncate">{imageName || 'Attach damage inspection image'}</span>
              <input type="file" accept="image/*" onChange={handleFileUpload} className="hidden" />
            </label>
            <button
              onClick={() =>
                onSubmitCustom({
                  carrier,
                  claim_type: claimType,
                  claimed_amount_usd: amount,
                  hours_since_delivery: hours,
                  pod_status: podStatus,
                  ops_notes: opsNotes,
                  attached_evidence: evidenceText
                    .split(',')
                    .map((s) => s.trim())
                    .filter(Boolean),
                  image_base64: imageBase64,
                })
              }
              disabled={loading}
              className="mt-1 inline-flex items-center justify-center gap-1.5 bg-cyan-600 hover:bg-cyan-500 text-white font-semibold py-1.5 rounded-lg disabled:opacity-50"
            >
              <Play className="w-3.5 h-3.5" />
              Run Split Adjudication
            </button>
          </div>
        )}
      </div>

      {/* Inject Live Rule / Secret Drawer */}
      <div className="border border-slate-800 rounded-lg bg-slate-950/50">
        <button
          onClick={() => setShowInject((v) => !v)}
          className="w-full flex items-center justify-between px-3 py-2 text-xs font-medium text-amber-300 hover:bg-slate-900/80 rounded-lg"
        >
          <span className="inline-flex items-center gap-1.5">
            <FlaskConical className="w-3.5 h-3.5" />
            Inject Live Rule / Secret
          </span>
          <span className="text-[10px] text-slate-400">{showInject ? 'Hide' : 'Test'}</span>
        </button>

        {showInject && (
          <div className="p-3 pt-1 flex flex-col gap-2 border-t border-slate-800 text-xs">
            <textarea
              rows={3}
              value={injectText}
              onChange={(e) => setInjectText(e.target.value)}
              className="bg-slate-900 border border-slate-700 rounded px-2 py-1.5 text-slate-100 font-mono text-[11px]"
            />
            <button
              onClick={() => onInjectMemory(injectText)}
              disabled={injecting || !injectText.trim()}
              className="inline-flex items-center justify-center gap-1.5 bg-amber-600 hover:bg-amber-500 text-slate-950 font-semibold py-1.5 rounded-lg disabled:opacity-50"
            >
              {injecting ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Sparkles className="w-3.5 h-3.5" />}
              Retain & Test Hindsight Defense
            </button>

            {lastInjection && (
              <div className="mt-1 p-2 rounded bg-slate-900 border border-slate-700 text-[11px] flex flex-col gap-1">
                <div className="flex items-center gap-1 text-emerald-400 font-semibold">
                  <ShieldAlert className="w-3.5 h-3.5" />
                  Redacted: {lastInjection.redactions.length} | Overrides: {lastInjection.authority_overrides.length}
                </div>
                <p className="text-slate-300 font-mono break-all">
                  {lastInjection.sanitized_content}
                </p>
                {lastInjection.authority_overrides.map((ov, i) => (
                  <div key={i} className="text-amber-300 flex items-start gap-1">
                    <AlertTriangle className="w-3 h-3 shrink-0 mt-0.5" />
                    <span>{ov.clause}: {ov.resolution}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    </aside>
  )
}
