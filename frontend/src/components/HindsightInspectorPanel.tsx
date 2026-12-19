import type { RecordResult } from '../useMemory'
import { useState } from 'react'
import {
  BrainCircuit,
  BookOpen,
  History,
  ChevronDown,
  Network,
  ArrowUpRight,
  Plus,
  Send,
  LockKeyhole,
  ShieldCheck,
  ShieldAlert,
  Sparkles,
  ArrowRight,
  FileText,
  LoaderCircle,
  CircleCheck,
} from 'lucide-react'
import type { ScenarioItem, HumanApprovalResponse, SplitAdjudicationResponse } from '../types'
import { Modal, kind, api, money } from '../ui'

const files = [
  'maersk_freight_sla_2026.pdf',
  'dhl_global_forwarding_msa_2026.pdf',
  'fedex_freight_ltl_tariff_2026.pdf',
]
const local = [
  [
    ['8.2', 'Water damage filing limit', 3],
    ['4.4', 'Moisture protection', 2],
    ['1.3', 'Gate scan rebuttal', 1],
    ['10.1', 'Inspection photos', 4],
  ],
  [
    ['5.3', 'Continuous logger CSV', 2],
    ['7.2', 'Perishable filing limit', 3],
  ],
  [
    ['8.5', 'Double-stack liability', 3],
    ['6.2', 'Stacking placards', 2],
    ['8.1', 'Packaging retention', 3],
  ],
  [['8.2', 'Water damage filing limit', 3]],
]

function Approval({ result }: { result: SplitAdjudicationResponse }) {
  const [open, setOpen] = useState(false)
  const [notes, setNotes] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [receipt, setReceipt] = useState<HumanApprovalResponse>()
  const ready = result.cargomem.verifier.approved_to_file
  async function sign() {
    setBusy(true)
    setError('')
    try {
      const r = await api<HumanApprovalResponse>('approve-dispatch', {
        packet_id: result.packet_id,
        scenario_id: result.scenario_id,
        approval_notes: notes,
      })
      setReceipt(r)
      setOpen(false)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <section className="sheet approval">
      <h3 className="row">
        <ShieldCheck />
        Human approval
      </h3>
      <p>
        {receipt?.message ||
          (ready
            ? 'Review the evidence before signing this packet.'
            : 'Resolve the verifier’s concerns before filing.')}
      </p>
      <button
        className="primary full"
        disabled={!ready || receipt?.dispatched}
        onClick={() => setOpen(true)}
      >
        {receipt?.dispatched ? (
          <>
            <CircleCheck />
            Signed
          </>
        ) : ready ? (
          <>
            Review & sign
            <ArrowRight />
          </>
        ) : (
          <>
            <LockKeyhole />
            Dispatch locked
          </>
        )}
      </button>
      {open && (
        <Modal name="Sign the review" close={() => !busy && setOpen(false)}>
          <div className="notice">Simulated dispatch only. No carrier will be contacted.</div>
          <h3>
            {result.carrier} · {money(result.claimed_amount_usd)}
          </h3>
          <p>{result.cargomem.draft.action_summary}</p>
          <label>
            Approval notes
            <textarea
              rows={3}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Optional review notes"
            />
          </label>
          <small>Configured Hindsight sessions retain the sign-off and notes.</small>
          {error && <p className="alert">{error}</p>}
          <button className="primary" onClick={sign} disabled={busy}>
            {busy ? <LoaderCircle className="spin" /> : <Send />}Simulate dispatch
          </button>
        </Modal>
      )}
    </section>
  )
}

export function HindsightInspectorPanel({
  result,
  busy,
  item,
  cloud,
  note,
  replay,
  fact,
}: {
  result?: SplitAdjudicationResponse
  busy: boolean
  item: ScenarioItem
  cloud: boolean
  note: () => void
  replay: () => void
  fact?: RecordResult
}) {
  const m = result?.hindsight_inspector
  const sources = m?.verified_citations ?? []
  const k = kind(item)
  const pdf = files[k === 3 ? 0 : k]
  const entries = local[k] ?? []
  const experiences = m?.recalled_experiences ?? []
  const models = m?.mental_models ?? []
  const overrides = m?.authority_overrides ?? []
  const defense = m?.memory_defense_redactions ?? []
  const [open, setOpen] = useState('Contracts')
  const hasSources = sources.length + experiences.length + models.length > 0
  const groups = [
    {
      name: 'Contracts',
      icon: BookOpen,
      count: entries.length,
      content: entries.map(([clause, description, page]) => (
        <a
          className="citation"
          key={clause}
          target="_blank"
          rel="noreferrer"
          href={'/api/contracts/' + pdf + '#page=' + page}
        >
          <FileText />
          <div>
            <b>{description}</b>
            <small>
              Clause {clause} · Page {page}
            </small>
          </div>
          <ArrowUpRight />
        </a>
      )),
    },
    {
      name: 'Recalled facts',
      icon: History,
      count: experiences.length,
      content: experiences.map((e, i) => (
        <article key={i}>
          {e.text}
          <small>{e.document_id || e.fact_type}</small>
        </article>
      )),
    },
    {
      name: 'Source excerpts',
      icon: FileText,
      count: sources.length,
      content: sources.map((c, i) => (
        <article key={i}>
          {c.quote}
          <small>
            {[c.source_bank, c.clause, c.page && 'p. ' + c.page].filter(Boolean).join(' · ')}
          </small>
          {c.filename && files.includes(c.filename) && (
            <a
              target="_blank"
              rel="noreferrer"
              href={'/api/contracts/' + c.filename + '#page=' + (c.page || 1)}
            >
              Open contract ↗
            </a>
          )}
        </article>
      )),
    },
    {
      name: 'Mental models',
      icon: Network,
      count: models.length,
      content: models.map((r) => (
        <article key={r.id}>
          <b>{r.name}</b>
          <p>{r.content}</p>
          <small>{r.source_query}</small>
        </article>
      )),
    },
    {
      name: 'Overrides',
      icon: ShieldAlert,
      count: overrides.length,
      content: overrides.map((o, i) => (
        <article key={i}>
          <b>{o.clause}</b>
          <p>{o.conflicting_claim}</p>
          {o.resolution}
        </article>
      )),
    },
    {
      name: 'Defense',
      icon: ShieldCheck,
      count: defense.length,
      content: defense.map((d, i) => (
        <article key={i}>
          <b>{d.rule_name}</b>
          <small>Redacted in {d.location}</small>
        </article>
      )),
    },
    {
      name: 'Reflection',
      icon: Sparkles,
      count: m?.reflect_summary && !m.reflect_summary.startsWith('Reflection unavailable') ? 1 : 0,
      content: <article>{m?.reflect_summary}</article>,
    },
  ]
  return (
    <aside className="inspector">
      {result && !busy && <Approval result={result} />}
      <section className="sheet">
        <div className="inspectHead">
          <div className="row">
            <BrainCircuit />
            <h2>Memory inspector</h2>
          </div>
          <small className="row">
            <i className={hasSources ? 'connected' : ''} />
            {busy
              ? 'Review in progress'
              : hasSources
                ? 'Hindsight · Day 30'
                : cloud
                  ? 'No cloud sources returned'
                  : 'Local references'}
          </small>
        </div>
        {fact?.fact && (
          <div className="factQuote">
            <b>{fact.live ? 'Recalled from Hindsight' : 'Local rehearsal'}</b>
            <p>{fact.fact}</p>
            <small>
              {fact.document || fact.fact_id} · {fact.latency_ms} ms
            </small>
          </div>
        )}
        {groups.map(({ name, icon: Icon, count, content }) => (
          <div className="group" key={name}>
            <button
              className="toggle"
              aria-expanded={open === name}
              onClick={() => setOpen(open === name ? '' : name)}
            >
              <Icon />
              {name}
              <span
                className={
                  'count ' + (count && (name === 'Defense' || name === 'Overrides') ? 'warn' : '')
                }
              >
                {count}
              </span>
              <ChevronDown />
            </button>
            {open === name && (
              <div className="details">
                {name === 'Contracts' && entries.length > 0 && (
                  <small>Sample agreement · Local PDF</small>
                )}
                {count ? content : <p>{busy ? 'Waiting for review…' : 'No entries for this claim.'}</p>}
                {hasSources && m && (
                  <small>
                    {name === 'Recalled facts'
                      ? 'Recall · ' + m.recall_latency_ms + ' ms'
                      : name === 'Source excerpts'
                        ? 'Search · ' + m.kb_search_latency_ms + ' ms'
                        : name === 'Reflection'
                          ? 'Reflect · ' + m.reflect_latency_ms + ' ms'
                          : ''}
                  </small>
                )}
              </div>
            )}
          </div>
        ))}
        <div className="inspectFoot">
          <button className="textLink" onClick={note}>
            <Plus />
            Add a memory
          </button>
          <button className="textLink" onClick={replay}>
            Replay
            <ArrowRight />
          </button>
        </div>
      </section>
    </aside>
  )
}
