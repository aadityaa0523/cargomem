import { useEffect, useState } from 'react'
import { BarChart3, Brain, Container, Layers, ShieldCheck } from 'lucide-react'
import { BenchmarkTab } from './components/BenchmarkTab'
import { HindsightInspectorPanel } from './components/HindsightInspectorPanel'
import { ScenarioTriggerPanel } from './components/ScenarioTriggerPanel'
import { SplitVerdictPanel } from './components/SplitVerdictPanel'
import type {
  BenchmarkReport,
  HumanApprovalResponse,
  InjectMemoryResponse,
  ScenarioItem,
  SplitAdjudicationResponse,
} from './types'

export function App() {
  const [activeTab, setActiveTab] = useState<'console' | 'benchmark'>('console')
  const [scenarios, setScenarios] = useState<ScenarioItem[]>([])
  const [selectedScenarioId, setSelectedScenarioId] = useState<string | null>(null)
  const [adjudication, setAdjudication] = useState<SplitAdjudicationResponse | null>(null)
  const [benchmark, setBenchmark] = useState<BenchmarkReport | null>(null)
  const [lastInjection, setLastInjection] = useState<InjectMemoryResponse | null>(null)
  const [approvalReceipt, setApprovalReceipt] = useState<HumanApprovalResponse | null>(null)

  const [loading, setLoading] = useState(false)
  const [injecting, setInjecting] = useState(false)
  const [resetting, setResetting] = useState(false)
  const [approving, setApproving] = useState(false)
  const [errorMsg, setErrorMsg] = useState<string | null>(null)

  useEffect(() => {
    fetch('/api/scenarios')
      .then((r) => r.json())
      .then((data) => {
        const list: ScenarioItem[] = data.scenarios || []
        setScenarios(list)
        if (list.length > 0) {
          runScenario(list[0].scenario_id)
        }
      })
      .catch((err) => setErrorMsg(`Failed to load scenarios: ${err.message}`))

    fetch('/api/benchmark')
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (data) setBenchmark(data)
      })
      .catch(() => {})
  }, [])

  const runScenario = async (scenarioId: string) => {
    setSelectedScenarioId(scenarioId)
    setLoading(true)
    setApprovalReceipt(null)
    setErrorMsg(null)
    try {
      const res = await fetch('/api/adjudicate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ scenario_id: scenarioId }),
      })
      if (!res.ok) throw new Error(await res.text())
      const data: SplitAdjudicationResponse = await res.json()
      setAdjudication(data)
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : 'Adjudication failed')
    } finally {
      setLoading(false)
    }
  }

  const runCustomClaim = async (payload: Record<string, unknown>) => {
    setSelectedScenarioId(null)
    setLoading(true)
    setApprovalReceipt(null)
    setErrorMsg(null)
    try {
      const res = await fetch('/api/adjudicate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      })
      if (!res.ok) throw new Error(await res.text())
      const data: SplitAdjudicationResponse = await res.json()
      setAdjudication(data)
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : 'Custom adjudication failed')
    } finally {
      setLoading(false)
    }
  }

  const handleInjectMemory = async (content: string) => {
    setInjecting(true)
    setErrorMsg(null)
    try {
      const res = await fetch('/api/inject-memory', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ content }),
      })
      if (!res.ok) throw new Error(await res.text())
      const data: InjectMemoryResponse = await res.json()
      setLastInjection(data)
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : 'Memory injection failed')
    } finally {
      setInjecting(false)
    }
  }

  const handleResetDemo = async () => {
    setResetting(true)
    setErrorMsg(null)
    try {
      const res = await fetch('/api/reset-demo', { method: 'POST' })
      if (!res.ok) throw new Error(await res.text())
      setLastInjection(null)
      setApprovalReceipt(null)
      if (scenarios.length > 0) {
        await runScenario(scenarios[0].scenario_id)
      }
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : 'Reset failed')
    } finally {
      setResetting(false)
    }
  }

  const handleApproveDispatch = async (overrideBlock: boolean, notes: string) => {
    if (!adjudication) return
    setApproving(true)
    setErrorMsg(null)
    try {
      const res = await fetch('/api/approve-dispatch', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          packet_id: adjudication.packet_id,
          scenario_id: adjudication.scenario_id,
          override_verifier_block: overrideBlock,
          approval_notes: notes,
        }),
      })
      if (!res.ok) throw new Error(await res.text())
      const data: HumanApprovalResponse = await res.json()
      setApprovalReceipt(data)
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : 'Dispatch failed')
    } finally {
      setApproving(false)
    }
  }

  const activeScenario = scenarios.find((s) => s.scenario_id === selectedScenarioId) ?? null

  return (
    <div className="min-h-screen lg:h-screen flex flex-col bg-slate-950 text-slate-100">
      {/* Top Operations Header */}
      <header className="shrink-0 border-b border-slate-800 bg-slate-950/95 px-4 py-2.5 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-lg bg-gradient-to-br from-cyan-500 to-indigo-600 flex items-center justify-center shadow-lg shadow-cyan-500/20">
            <Container className="w-5 h-5 text-white" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-base font-bold tracking-tight text-white">CargoMem</h1>
              <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-cyan-500/15 text-cyan-300 border border-cyan-500/30">
                Freight Dispute Operations Console
              </span>
            </div>
            <p className="text-[11px] text-slate-400">
              Band AI Adversarial Workflow • Hindsight Multi-Bank Memory • Groq Hardened Inference
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2 flex-wrap">
          <div className="hidden md:flex items-center gap-1.5 text-[10px] font-mono mr-2">
            <span className="px-2 py-1 rounded bg-slate-900 border border-slate-800 text-emerald-300 inline-flex items-center gap-1">
              <ShieldCheck className="w-3 h-3" /> carrier-contracts-kb
            </span>
            <span className="px-2 py-1 rounded bg-slate-900 border border-slate-800 text-slate-400">
              claims-day1 (0)
            </span>
            <span className="px-2 py-1 rounded bg-slate-900 border border-slate-800 text-cyan-300 inline-flex items-center gap-1">
              <Brain className="w-3 h-3" /> claims-day30
            </span>
          </div>

          <div className="flex bg-slate-900 border border-slate-800 rounded-lg p-0.5">
            <button
              onClick={() => setActiveTab('console')}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-semibold transition ${
                activeTab === 'console'
                  ? 'bg-cyan-600 text-white'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              <Layers className="w-3.5 h-3.5" />
              Operations Console
            </button>
            <button
              onClick={() => setActiveTab('benchmark')}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-semibold transition ${
                activeTab === 'benchmark'
                  ? 'bg-cyan-600 text-white'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              <BarChart3 className="w-3.5 h-3.5" />
              Benchmark & Eval
            </button>
          </div>
        </div>
      </header>

      {errorMsg && (
        <div className="mx-4 mt-2 px-3 py-2 rounded-lg bg-rose-950/60 border border-rose-500/40 text-xs text-rose-200">
          {errorMsg}
        </div>
      )}

      {/* Main Content */}
      <main className="flex-1 min-h-0 p-3.5">
        {activeTab === 'console' ? (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-3.5 h-full">
            <div className="lg:col-span-3 min-h-0 h-full">
              <ScenarioTriggerPanel
                scenarios={scenarios}
                selectedScenarioId={selectedScenarioId}
                loading={loading}
                injecting={injecting}
                resetting={resetting}
                lastInjection={lastInjection}
                onSelectScenario={runScenario}
                onSubmitCustom={runCustomClaim}
                onInjectMemory={handleInjectMemory}
                onResetDemo={handleResetDemo}
              />
            </div>

            <div className="lg:col-span-5 min-h-0 h-full">
              <SplitVerdictPanel
                result={adjudication}
                activeScenario={activeScenario}
                loading={loading}
                approving={approving}
                approvalReceipt={approvalReceipt}
                onApproveDispatch={handleApproveDispatch}
              />
            </div>

            <div className="lg:col-span-4 min-h-0 h-full">
              <HindsightInspectorPanel inspector={adjudication?.hindsight_inspector ?? null} />
            </div>
          </div>
        ) : (
          <BenchmarkTab report={benchmark} />
        )}
      </main>
    </div>
  )
}

export default App
