import { useState } from 'react'
import {
  ArrowRight,
  BrainCircuit,
  Copy,
  Download,
  History,
  LoaderCircle,
  RotateCcw,
  ShieldCheck,
  Check,
  Plus,
  FileText,
  Mail,
  Info,
  GitCompareArrows,
  ArrowUpRight,
  FlaskConical,
} from 'lucide-react'
import { cold, type Memory } from '../useMemory'
import type { ScenarioItem, SplitAdjudicationResponse } from '../types'
import { Modal, title } from '../ui'

export function saveText(name: string, content: string, type = 'text/plain') {
  const link = document.createElement('a')
  link.href = URL.createObjectURL(new Blob([content], { type: type + ';charset=utf-8' }))
  link.download = name
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 10000)
}

export function Request({
  memory: m,
  item,
  result,
  expanded = false,
}: {
  memory: Memory
  item: ScenarioItem
  result?: SplitAdjudicationResponse
  expanded?: boolean
}) {
  const [popup, setPopup] = useState<'learn' | 'proof' | 'draft' | null>(null)
  const [choice, setChoice] = useState('')
  const [copied, setCopied] = useState('')
  const { run: r, scenario: s, pending } = m
  const close = () => setPopup(null)
  if (!s)
    return m.error ? (
      <div className="alert">
        {m.error}
        <button onClick={m.reconnect}>Retry</button>
      </div>
    ) : null
  const check = r.check?.scenario_id === s.scenario_id ? r.check : undefined
  const learned = check?.action
  const control = r.control
  const coldchain = item.scenario_id === cold
  const bol = String(item.manifest.bol_number)
  const subject = 'Evidence request for ' + bol
  const contact = s.scenario_id.includes('authority') ? 'claims supervisor' : 'warehouse team'
  const message = [
    'Hello ' + contact + ',',
    '',
    'Please help us review ' + bol + ' (' + item.carrier + ').',
    '',
    s.baseline,
    ...(learned ? [learned] : []),
    '',
    'Please confirm which original records are available and note any gaps.',
    'Thank you,',
    'Freight operations',
  ].join('\r\n')
  const exportDraft = () =>
    saveText(
      'Request-' + bol + '.eml',
      'X-Unsent: 1\r\nSubject: ' +
        subject +
        '\r\nMIME-Version: 1.0\r\nContent-Type: text/plain; charset=UTF-8\r\n\r\n' +
        message,
      'message/rfc822',
    )
  const exportProof = () => {
    saveText(
      'Review-' + bol + '.json',
      JSON.stringify(
        {
          shipment: bol,
          synthetic: true,
          contract: s.contract,
          page: s.page,
          clause: s.clause,
          operator_request: message,
          review: check,
          control,
          events: r.history,
          packet: result?.packet_id,
          verifier: result?.cargomem.verifier,
          logger: result?.logger_report,
        },
        null,
        2,
      ),
      'application/json',
    )
  }
  async function copy() {
    try {
      await navigator.clipboard.writeText(message)
      setCopied('Copied')
    } catch {
      setPopup('draft')
      setCopied('Select the draft to copy it manually.')
    }
    setTimeout(() => setCopied(''), 2400)
  }
  const status =
    pending === 'learn'
      ? 'Saving prior denial…'
      : pending === 'control'
        ? 'Checking a fresh lane…'
        : pending
          ? 'Recalling lane history…'
          : null
  return (
    <section className="sheet request">
      <div className="row space padHead">
        <h2 className="row">
          <Mail />
          {coldchain ? 'Warehouse request' : 'Evidence request'}
        </h2>
        <button className="subtle" onClick={() => setPopup('draft')}>
          <FileText />
          Open draft
        </button>
      </div>
      <div className="mailLines">
        {result?.logger_report && (
          <div className="row good">
            <Check />
            Received · {result.logger_report.readings} readings. Original request below.
          </div>
        )}
        <div className="sourceLine">
          <span className="square">
            <FileText />
          </span>
          <div>
            <a
              title="Open sample agreement"
              target="_blank"
              rel="noreferrer"
              href={'/api/contracts/' + s.contract + '#page=' + s.page}
            >
              Contract · §{s.clause}
              <ArrowUpRight />
            </a>
            <p>{s.baseline}</p>
          </div>
        </div>
        {learned ? (
          <button className="sourceLine addition" onClick={() => setPopup('proof')}>
            <span className="square">
              <Plus />
            </span>
            <div>
              <strong>
                {check?.live ? 'Added from Hindsight' : 'Added from rehearsal'}
                <ArrowUpRight />
              </strong>
              <p>{learned}</p>
            </div>
          </button>
        ) : (
          <div className="emptyMemory">
            {status ? (
              <>
                <LoaderCircle className="spin" />
                {status}
              </>
            ) : m.error ? (
              <span className="bad">{m.error}</span>
            ) : r.save || check?.fact_count ? (
              <>
                <Info />
                No unambiguous match. Recheck after indexing.
              </>
            ) : check ? (
              <>
                <History />
                No prior denial found for this lane.
              </>
            ) : (
              <>
                <History />
                Checking this lane…
              </>
            )}
          </div>
        )}
        {learned && status && (
          <div role="status" className="emptyMemory">
            <LoaderCircle className="spin" />
            {status}
          </div>
        )}
        {learned && m.error && <p className="alert">{m.error}</p>}
        {control && (
          <div
            role="status"
            className={'controlResult ' + (!control.action && !control.fact_count ? 'good' : 'bad')}
          >
            <ShieldCheck />
            {control.action || control.fact_count
              ? 'Unexpected history on control lane'
              : 'Other lane verified · no extra request'}
            <small>{control.lane}</small>
          </div>
        )}
      </div>
      <div className="actions">
        {learned ? (
          <button className="primary" disabled={!!pending} onClick={() => m.execute('control')}>
            <GitCompareArrows />
            Test another lane
          </button>
        ) : r.save || m.error ? (
          <button className="primary" disabled={!!pending} onClick={() => m.execute('review')}>
            <RotateCcw />
            Recheck memory
          </button>
        ) : (
          <button
            className="primary learn"
            disabled={!!pending || !check}
            onClick={() => {
              setChoice('')
              setPopup('learn')
            }}
          >
            <BrainCircuit />
            Record prior denial
          </button>
        )}
        <button className="subtle" onClick={copy}>
          <Copy />
          {copied === 'Copied' ? 'Copied' : 'Copy'}
        </button>
        <button className="subtle" onClick={exportDraft}>
          <Download />
          Email draft
        </button>
        <button
          className="icon"
          title="Review memory trace"
          aria-label="Review memory trace"
          onClick={() => setPopup('proof')}
        >
          <History />
        </button>
      </div>
      {(learned || r.save) && (
        <div className="receiptRow">
          <button onClick={() => setPopup('proof')}>
            View recalled evidence <ArrowRight />
          </button>
          <button disabled={!!pending} onClick={() => m.start()}>
            New lane
          </button>
        </div>
      )}
      {expanded && <Trace memory={m} exportProof={exportProof} />}
      {popup === 'learn' && (
        <Modal name="Why did the last claim fail?" close={close}>
          <p>Record one outcome for this route. The current shipment and its contract stay fixed.</p>
          <fieldset className="reasonOptions">
            {s.reasons.map((v) => (
              <label key={v.id} className="choice">
                <input
                  type="radio"
                  name="denial"
                  value={v.id}
                  checked={v.id === choice}
                  onChange={() => setChoice(v.id)}
                />
                {v.label}
              </label>
            ))}
          </fieldset>
          <small>
            {check?.live
              ? 'Writes one synthetic denial to Hindsight · claims-day30'
              : 'Local rehearsal · No cloud write'}
          </small>
          <button
            className="primary learn"
            disabled={!choice}
            onClick={() => {
              close()
              void m.execute('learn', choice)
            }}
          >
            Save and recheck shipment
            <ArrowRight />
          </button>
        </Modal>
      )}
      {popup === 'proof' && (
        <Modal name="Memory trace" close={close}>
          <Trace memory={m} exportProof={exportProof} />
        </Modal>
      )}
      {popup === 'draft' && (
        <Modal name="Evidence request" close={close}>
          <b>{subject}</b>
          <textarea aria-label="Email draft" rows={12} readOnly value={message} />
          <small>{copied || 'Review before sending. Nothing is sent automatically.'}</small>
          <div className="actions">
            <button className="primary" onClick={exportDraft}>
              <Download />
              Save .eml
            </button>
            <button className="subtle" onClick={copy}>
              <Copy />
              Copy text
            </button>
            <button className="subtle" onClick={exportProof}>
              Audit JSON
            </button>
          </div>
        </Modal>
      )}
    </section>
  )
}

function Trace({ memory: m, exportProof }: { memory: Memory; exportProof: () => void }) {
  const { run: r } = m
  const check = r.check
  return (
    <div className="trace">
      <div className="row space">
        <h3>{check?.source || r.save?.source || 'Lane history'}</h3>
        <button className="subtle" onClick={exportProof}>
          <Download />
          Audit JSON
        </button>
      </div>
      {check?.fact && <blockquote>{check.fact}</blockquote>}
      <dl>
        {[
          ['Lane', r.lane],
          ['Document', check?.document || r.save?.document],
          ['Fact', check?.fact_id],
          ['Retrieved', check?.observed_at],
          ['Query', check?.query],
        ].map(
          ([name, v]) =>
            v && (
              <div key={name}>
                <dt>{name}</dt>
                <dd>{v}</dd>
              </div>
            ),
        )}
      </dl>
      <h3>Activity</h3>
      {r.history.map((event, i) => (
        <div className="event" key={i}>
          <span>{String(i + 1).padStart(2, '0')}</span>
          <div>
            <b>{event.lane !== r.lane ? 'Control lookup' : event.query ? 'Recall' : 'Record denial'}</b>
            <small>
              {event.query
                ? event.matched
                  ? 'One request added'
                  : event.fact_count
                    ? 'Ambiguous evidence'
                    : 'No match'
                : 'Write confirmed'}
            </small>
          </div>
          <small>{event.latency_ms} ms</small>
        </div>
      ))}
      <div className="actions">
        <button className="subtle" disabled={!!m.pending} onClick={() => m.execute('review')}>
          <RotateCcw />
          Recall again
        </button>
        <button className="subtle" disabled={!!m.pending} onClick={() => m.start()}>
          New lane
        </button>
      </div>
    </div>
  )
}

export function Replay({
  memory: m,
  item,
  result,
  back,
  select,
  items,
}: {
  memory: Memory
  item: ScenarioItem
  result?: SplitAdjudicationResponse
  back: () => void
  select: (s: ScenarioItem) => void
  items: ScenarioItem[]
}) {
  const { check, save, control, lane } = m.run
  const steps = [
    [
      'Check the lane',
      m.run.history.some((v) => v.query && v.lane === lane),
      'Keep this shipment and the contract fixed.',
    ],
    ['Record a denial', !!save || !!check?.matched, 'Choose one failure from a previous shipment.'],
    ['Inspect the change', !!check?.action, 'Check the added line against the recalled fact.'],
    [
      'Test another lane',
      !!control && !control.fact_count && !control.action,
      'An unrelated lane should add nothing.',
    ],
  ] as const
  return (
    <section className="page">
      <div className="pageHeading row space">
        <div>
          <h1>Memory replay</h1>
          <p>One shipment. One earlier denial. What changes in the next request?</p>
        </div>
        <button className="secondary" onClick={back}>
          Return to claim
          <ArrowRight />
        </button>
      </div>
      <div className="lab">
        <aside className="sheet labNav">
          <h2 className="row">
            <FlaskConical />
            Controlled replay
          </h2>
          <select
            aria-label="Test shipment"
            value={item.scenario_id}
            onChange={(e) => select(items.find((s) => s.scenario_id === e.target.value)!)}
          >
            {items.map((s) => (
              <option key={s.scenario_id} value={s.scenario_id}>
                {title(s)}
              </option>
            ))}
          </select>
          {steps.map(([t, done, description], i) => (
            <div className={'labStep ' + (done ? 'complete' : '')} key={t}>
              <div>{done ? <Check /> : i + 1}</div>
              <article>
                <b>{t}</b>
                <p>{description}</p>
              </article>
            </div>
          ))}
          <button className="secondary full" disabled={!!m.pending} onClick={() => m.start()}>
            <Plus />
            New lane
          </button>
        </aside>
        <Request memory={m} item={item} result={result} expanded />
      </div>
    </section>
  )
}
