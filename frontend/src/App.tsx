import './desk.css'
import { useEffect, useRef, useState } from 'react'
import {
  BarChart3,
  Plane,
  Layers3,
  Workflow,
  Settings2,
  Plus,
  RotateCcw,
  Database,
  ArrowRight,
  PanelLeft,
  X,
} from 'lucide-react'
import { BenchmarkTab } from './components/BenchmarkTab'
import { Flight } from './components/Flight'
import { HindsightInspectorPanel } from './components/HindsightInspectorPanel'
import { ScenarioTriggerPanel, ClaimForm, MemoryForm } from './components/ScenarioTriggerPanel'
import { SplitVerdictPanel } from './components/SplitVerdictPanel'
import { useMemory, cold } from './useMemory'
import { Replay } from './components/Replay'
import { Modal, api, title } from './ui'
import type { BenchmarkReport, ScenarioItem, SplitAdjudicationResponse } from './types'

const tabs = [
  { key: 'claims', label: 'Claims desk', icon: Layers3 },
  { key: 'replay', label: 'Memory replay', icon: Workflow },
  { key: 'benchmark', label: 'Benchmark', icon: BarChart3 },
  { key: 'flight', label: 'Flight test', icon: Plane },
] as const
type Health = { hindsight_configured: boolean; groq_configured: boolean }
type View = (typeof tabs)[number]['key']
type Popup = 'claim' | 'settings' | 'note' | 'queue' | null

export default function App() {
  const [view, setView] = useState<View>(() =>
    window.location.hash === '#flight' ? 'flight' : 'claims',
  )
  const [popup, setPopup] = useState<Popup>(null)
  const [health, setHealth] = useState<Health>()
  const [queue, setQueue] = useState<ScenarioItem[]>([])
  const [claim, setClaim] = useState<ScenarioItem>()
  const [result, setResult] = useState<SplitAdjudicationResponse>()
  const [report, setReport] = useState<BenchmarkReport | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [epoch, setEpoch] = useState(0)
  const current = useRef(0)
  const [logger, setLogger] = useState('')
  const fixtures = queue.filter((s) => !s.scenario_id.startsWith('custom-'))
  const replayItem =
    claim && !claim.scenario_id.startsWith('custom-')
      ? claim
      : fixtures.find((s) => s.scenario_id === cold)
  const memory = useMemory(replayItem?.scenario_id || cold, epoch)
  async function checkLogger(text: string) {
    if (claim?.scenario_id !== cold) return
    const token = ++current.current
    setBusy(true)
    try {
      const updated = await api<SplitAdjudicationResponse>('adjudicate', {
        scenario_id: cold,
        logger_csv: text || undefined,
      })
      if (token === current.current) {
        setResult(updated)
        setLogger(text)
      }
    } finally {
      if (token === current.current) setBusy(false)
    }
  }
  const close = () => setPopup(null)
  function navigate(v: View) {
    setView(v)
    if (v === 'flight' || window.location.hash === '#flight') {
      const url = new URL(window.location.href)
      url.hash = v === 'flight' ? 'flight' : ''
      window.history.replaceState(window.history.state, '', url)
    }
    window.scrollTo(0, 0)
  }
  async function run(item: ScenarioItem, destination: View | null = 'claims', clear = false) {
    const token = ++current.current
    if (destination) {
      close()
      navigate(destination)
    }
    setBusy(true)
    setClaim(item)
    setResult(undefined)
    setError('')
    try {
      const payload = item.scenario_id.startsWith('custom-')
        ? {
            ...item,
            scenario_id: undefined,
            image_base64: item.image_filename,
          }
        : {
            scenario_id: item.scenario_id,
            logger_csv: !clear && item.scenario_id === cold && logger ? logger : undefined,
          }
      const r = await api<SplitAdjudicationResponse>('adjudicate', payload)
      if (current.current === token) setResult(r)
    } catch (e) {
      if (current.current === token) setError((e as Error).message)
    } finally {
      if (current.current === token) setBusy(false)
    }
  }
  useEffect(() => {
    function onHashChange() {
      setView(window.location.hash === '#flight' ? 'flight' : 'claims')
      window.scrollTo(0, 0)
    }
    window.addEventListener('hashchange', onHashChange)
    return () => window.removeEventListener('hashchange', onHashChange)
  }, [])
  useEffect(() => {
    let active = true
    api<Health>('health')
      .then((h) => active && setHealth(h))
      .catch(() => {})
    api<BenchmarkReport>('benchmark')
      .then((r) => active && setReport(r))
      .catch(() => {})
    api<{ scenarios: ScenarioItem[] }>('scenarios')
      .then(({ scenarios }) => {
        if (!active) return
        scenarios.sort((a, b) => Number(b.scenario_id === cold) - Number(a.scenario_id === cold))
        setQueue(scenarios)
        if (scenarios.length && !current.current) run(scenarios[0], null)
      })
      .catch(() => active && setError('Cannot load the claim queue. Check the API and reload.'))
    return () => {
      active = false
    }
  }, [])

  async function reset() {
    try {
      setBusy(true)
      await api('reset-demo', {})
      fixtures.forEach((s) => sessionStorage.removeItem('cargoLane:' + s.scenario_id))
      setLogger('')
      setEpoch((x) => x + 1)
      const initial = queue.filter((s) => !s.scenario_id.startsWith('custom-'))
      setQueue(initial)
      if (initial[0]) await run(initial[0], 'claims', true)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      close()
      setBusy(false)
    }
  }
  const queuePanel = (
    <ScenarioTriggerPanel
      items={queue}
      active={claim}
      choose={run}
      note={() => setPopup('note')}
      settings={() => setPopup('settings')}
    />
  )
  const cloud = health?.hindsight_configured
  return (
    <>
      <header className="top">
        <div className="topInner">
          <button className="brand" onClick={() => navigate('claims')}>
            <svg viewBox="0 0 36 38" width="34" height="36" aria-hidden="true">
              <path d="M1 9L18 0L35 9L18 18Z" fill="#ff8043" />
              <path d="M1 12L16.5 20V37L1 28.5Z" fill="#f65319" />
              <path d="M19.5 20L35 12V19L26 23.5V27L35 22.5V29L19.5 37Z" fill="#d9400c" />
            </svg>
            CargoMem
          </button>
          <nav>
            {tabs.map(({ label, key, icon: Icon }) => (
              <button
                key={key}
                className={key === 'flight' ? 'flightTab' : undefined}
                onClick={() => navigate(key)}
                aria-current={view === key ? 'page' : undefined}
              >
                <Icon />
                {label}
              </button>
            ))}
          </nav>
          <div className="topTools">
            <button className="connection" onClick={() => setPopup('settings')}>
              <i className={cloud ? 'connected' : ''} />
              {!health ? 'Checking API' : cloud ? 'Hindsight configured' : 'Local mode'}
            </button>
            <button
              className="icon"
              title="Session settings"
              aria-label="Session settings"
              onClick={() => setPopup('settings')}
            >
              <Settings2 />
            </button>
            <button className="primary new" onClick={() => setPopup('claim')}>
              <Plus />
              New claim
            </button>
          </div>
        </div>
      </header>
      {error && (
        <div className="alert row space" role="alert">
          {error}
          <button className="icon" onClick={() => setError('')}>
            <X />
          </button>
        </div>
      )}
      <main>
        <div hidden={view !== 'claims'}>
          <div className="desk">
            <div className="rail">{queuePanel}</div>
            <button className="switchClaim" onClick={() => setPopup('queue')}>
              <PanelLeft />
              Claim queue ({queue.length})<ArrowRight />
            </button>
            {claim ? (
              <div className="workspace">
                <SplitVerdictPanel
                  key={claim.scenario_id}
                  item={claim}
                  result={result}
                  busy={busy}
                  memory={memory}
                  attach={checkLogger}
                  rerun={() => run(claim)}
                />
                <HindsightInspectorPanel
                  key={result?.packet_id || claim.scenario_id}
                  result={result}
                  busy={busy}
                  item={claim}
                  fact={
                    memory.run.check?.scenario_id === claim.scenario_id ? memory.run.check : undefined
                  }
                  cloud={!!cloud}
                  note={() => setPopup('note')}
                  replay={() => navigate('replay')}
                />
              </div>
            ) : (
              <p className="loading">{error ? 'No claims available.' : 'Loading shipments…'}</p>
            )}
          </div>
        </div>
        <div hidden={view !== 'replay'}>
          {view === 'replay' && replayItem && (
            <Replay
              memory={memory}
              item={replayItem}
              items={fixtures}
              select={(s) => run(s, 'replay')}
              back={() => (claim === replayItem ? navigate('claims') : run(replayItem))}
              result={claim === replayItem ? result : undefined}
            />
          )}
        </div>
        {view === 'benchmark' && <BenchmarkTab report={report} />}
        <div hidden={view !== 'flight'}>
          <Flight cloud={cloud} />
        </div>
      </main>
      {popup === 'queue' && (
        <Modal name="Select a claim" close={close}>
          {queuePanel}
        </Modal>
      )}
      {popup === 'claim' && (
        <Modal name="New claim" close={close}>
          <ClaimForm
            submit={(s) => {
              setQueue((q) => [s, ...q])
              run(s)
            }}
          />
        </Modal>
      )}
      {popup === 'note' && (
        <Modal name="Add a memory" close={close}>
          <MemoryForm cloud={!!cloud} />
        </Modal>
      )}
      {popup === 'settings' && (
        <Modal name="Session settings" close={close}>
          <div className="notice">
            <Database />
            Synthetic claims · Simulated outcomes and dispatch
          </div>
          <p>
            Hindsight ·{' '}
            {cloud
              ? 'Configured for claims-day30 and carrier-contracts-kb'
              : 'Offline. Replay uses local memory.'}
          </p>
          <p>
            Groq ·{' '}
            {health?.groq_configured
              ? 'Configured. Each review shows the actual mode.'
              : 'Local rules and scripted drafts'}
          </p>
          {claim && <p>Selected claim · {title(claim)}</p>}
          <p>
            Reset clears local approvals, custom claims and rehearsal history. Cloud memories stay in
            place.
          </p>
          <button className="secondary" disabled={busy} onClick={reset}>
            <RotateCcw />
            Reset demo session
          </button>
        </Modal>
      )}
    </>
  )
}
