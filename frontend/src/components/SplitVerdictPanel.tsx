import { useState } from 'react'
import {
  ArrowRight,
  BrainCircuit,
  Check,
  ChevronRight,
  CircleCheck,
  CircleX,
  Clock3,
  Eye,
  FileText,
  Image,
  Layers,
  LoaderCircle,
  Plane,
  Ship,
  Truck,
  Package,
  RefreshCw,
  ShieldAlert,
  Snowflake,
} from 'lucide-react'
import { Request } from './Replay'
import { Logger } from './Logger'
import type { Memory } from '../useMemory'
import { money, title, route, carrier, kind, List, Modal } from '../ui'
import type { ScenarioItem, AdjudicationSideResult, SplitAdjudicationResponse } from '../types'

function Decision({
  side,
  memory = false,
  repaired = false,
  item,
}: {
  side: AdjudicationSideResult
  memory?: boolean
  repaired?: boolean
  item: ScenarioItem
}) {
  const [open, setOpen] = useState(false)
  const state = side.simulated_carrier_outcome
  const approved = state === 'APPROVED'
  const denied = state === 'DENIED'
  const Status = approved ? CircleCheck : denied ? CircleX : ShieldAlert
  const label = memory ? 'Policy verifier' : 'Scripted baseline'
  const explanation = [
    [
      'A clean delivery receipt leaves the water damage unchallenged.',
      'The gate scan challenges the clean receipt. Packaging records support the claim.',
    ],
    [
      'A screenshot alone does not prove the full temperature excursion.',
      'Request the raw logger CSV before the 72-hour filing deadline.',
    ],
    [
      'The draft omits the inspection hold and stacking restrictions.',
      'Four-sided warnings and retained packaging support the crush claim.',
    ],
    [
      'The draft relies on an informal 14-day extension.',
      'The 48-hour contract limit overrides the informal extension.',
    ],
  ][kind(item)]
  const summary = repaired
    ? side.verifier.rationale
    : !memory
      ? explanation?.[0]
      : approved === (kind(item) === 0 || kind(item) === 2)
        ? explanation?.[1]
        : undefined
  return (
    <article className={'decision ' + (memory ? 'with' : '')}>
      <div className="row decisionMode">
        {memory ? <BrainCircuit /> : <Layers />}
        {label}
      </div>
      <div className={'row outcome ' + (approved ? 'good' : denied ? 'bad' : 'hold')}>
        <Status />
        {approved ? 'Approved' : denied ? 'Denied' : 'On hold'}
      </div>
      <p>{summary || side.verifier.rationale}</p>
      <button className="textLink" onClick={() => setOpen(true)}>
        View analysis
        <ChevronRight />
      </button>
      {open && (
        <Modal name={label} close={() => setOpen(false)}>
          <p className="notice">
            {side.groq_mode === 'live' ? 'Groq · ' + side.adjudication_model : 'Rules fallback'} ·{' '}
            {side.latency_ms} ms · {side.retries_used} retries
          </p>
          <p>
            {memory
              ? 'The verifier checks the draft before human review.'
              : 'The baseline outcome is scripted for comparison.'}{' '}
            Carrier outcomes are simulated.
          </p>
          <h3>Review rationale</h3>
          <p>{side.verifier.rationale}</p>
          <List items={side.verifier.rejection_reasons} />
          <List items={side.verifier.required_remediations} />
          <h3>Draft</h3>
          <p>{side.draft.action_summary}</p>
          <List items={side.draft.cited_clauses} />
          <List items={side.draft.rebuttal_points} />
          <h3>Evidence review</h3>
          <List
            items={[
              ...side.extraction.visual_findings,
              ...side.extraction.missing_evidence,
              ...side.draft.evidence_checklist_status,
            ]}
          />
          <List items={side.draft.recommended_next_steps} />
        </Modal>
      )}
    </article>
  )
}

export function SplitVerdictPanel({
  item,
  result,
  busy,
  rerun,
  memory,
  attach,
}: {
  item: ScenarioItem
  result?: SplitAdjudicationResponse
  busy: boolean
  rerun: () => void
  memory: Memory
  attach: (text: string) => Promise<void>
}) {
  const [open, setOpen] = useState(false)
  const [from, to] = route(item)
  const k = kind(item)
  const custom = item.scenario_id.startsWith('custom-')
  const hours = item.hours_since_delivery
  const limit = [48, 72, 0, 48][k]
  const src = custom ? item.image_filename : '/api/scenarios/' + item.scenario_id + '/image'
  const report = result?.logger_report
  const Transport = [Ship, Plane, Truck, Ship][k] || Package
  const proof = report
    ? [...item.attached_evidence, 'Continuous temperature log · ' + report.readings + ' readings']
    : item.attached_evidence
  const ready = result?.cargomem.verifier.approved_to_file
  return (
    <section className="review">
      <div className="summaryV2">
        <div className="row space">
          <div className="row mono">
            <Transport />
            {carrier(item)}
            <span>/</span>
            {String(item.manifest.bol_number)}
          </div>
          <span className={'caseState ' + (busy ? 'checking' : ready ? 'ready' : '')}>
            <i />
            {busy
              ? 'Verifying'
              : !result
                ? 'Retry review'
                : ready
                  ? 'Ready for review'
                  : limit && hours > limit
                    ? 'Expired'
                    : 'On hold'}
          </span>
        </div>
        <div className="heroText">
          <h1>{title(item)}</h1>
          <strong>{money(item.claimed_amount_usd)}</strong>
        </div>
        <div className="row journeyText">
          {from}
          <ArrowRight />
          {to}
        </div>
        <div className="timeLine">
          <div className="row space">
            <span className="row">
              <Clock3 />
              {hours}h since delivery
            </span>
            <b>
              {!limit
                ? 'Confirm filing window'
                : limit < hours
                  ? 'Expired ' + (hours - limit) + 'h ago'
                  : limit - hours + 'h left'}
              {limit ? ' · ' + limit + 'h limit' : ''}
            </b>
          </div>
          {!!limit && (
            <div className="deadline">
              <span style={{ width: Math.min(100, (hours / limit) * 100) + '%' }} />
            </div>
          )}
        </div>
      </div>
      {!custom && <Request memory={memory} item={item} result={result} />}
      {k === 1 && (
        <Logger
          serial={!!memory.run.check?.action?.toLowerCase().includes('serial')}
          report={report}
          apply={attach}
          busy={busy}
          ready={ready}
        />
      )}
      <div className="row space sectionTitle">
        <h2>Verdict comparison</h2>
        <button className="textLink" disabled={busy} onClick={rerun}>
          <RefreshCw className={busy ? 'spin' : ''} />
          {busy ? 'Running' : 'Run again'}
        </button>
      </div>
      {result ? (
        <div className="comparison">
          <Decision repaired={!!report} side={result.stateless} item={item} />
          <Decision repaired={!!report} side={result.cargomem} memory item={item} />
        </div>
      ) : (
        <div role="status" className="sheet pending">
          {busy && <LoaderCircle className="spin" />}
          {busy ? 'Checking shipment evidence and memory…' : 'Review unavailable. Run again to retry.'}
        </div>
      )}
      <div className="caption">
        Simulated carrier outcomes{' '}
        {result && ' · ' + (result.cargomem.groq_mode === 'live' ? 'Groq draft' : 'Rules fallback')}
      </div>
      <div className="sheet proof">
        <div className="row space">
          <div className="row">
            <h2>Evidence</h2>
            <span className="count">{proof.length}</span>
          </div>
          <button className="textLink" onClick={() => setOpen(true)}>
            <Eye />
            View packet
          </button>
        </div>
        {result?.cargomem.extraction.missing_evidence.map((s, i) => (
          <div key={i} className="file warning">
            <ShieldAlert />
            {s}
          </div>
        ))}
        {proof.map((s, i) => {
          const Icon = /photo|scan|screenshot/i.test(s)
            ? Image
            : /thermal|temperature/i.test(s)
              ? Snowflake
              : FileText
          return (
            <button key={i} className="file" onClick={() => setOpen(true)}>
              <Icon />
              <span>{s}</span>
              <Check />
            </button>
          )
        })}
        {!proof.length && <p>No supporting documents listed.</p>}
      </div>
      {open && (
        <Modal name="Shipment packet" close={() => setOpen(false)}>
          <p>
            {item.carrier} · {item.claim_type}
          </p>
          {src && <img src={src} alt="Shipment inspection evidence" />}
          <h3>Proof of delivery</h3>
          <p>{item.pod_status || 'No receipt details'}</p>
          <h3>Manifest & invoice</h3>
          <dl>
            {Object.entries({ ...item.manifest, ...item.invoice }).map(([key, value]) => (
              <div key={key}>
                <dt>{key.replace(/_/g, ' ')}</dt>
                <dd>{String(value)}</dd>
              </div>
            ))}
          </dl>
          <h3>Operations notes</h3>
          <p>
            {report
              ? 'Logger received. Original screenshot retained as supporting evidence.'
              : item.ops_notes.replace(/\b(?:sk_live_|gsk_|hsk_|AKIA)[\w-]+/g, '[redacted]') ||
                'No notes'}
          </p>
          <List items={proof} />
        </Modal>
      )}
    </section>
  )
}
