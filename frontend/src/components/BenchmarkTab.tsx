import { useState, useEffect } from 'react'
import { ArrowDownToLine, Check, CircleAlert, X } from 'lucide-react'
import { api, Modal, titles } from '../ui'
import type { BenchmarkReport } from '../types'

export function BenchmarkTab({ report }: { report: BenchmarkReport | null }) {
  const [filter, setFilter] = useState('All claims')
  const [carrier, setCarrier] = useState('All carriers')
  if (!report)
    return (
      <div className="page">
        <h1>Benchmark</h1>
        <p>No report available. Run python -m backend.eval.run_benchmark to generate one.</p>
      </div>
    )
  const offline = report.modes[0].mode === 'File all'
  const last = report.modes[report.modes.length - 1]
  const rows = report.cases.filter((r) => r.mode === last.mode)
  const visible = rows.filter(
    (r) =>
      (filter === 'All claims' || !r.compliant) && (carrier === 'All carriers' || r.carrier === carrier),
  )
  return (
    <section className="page">
      <div className="pageHeading row space">
        <div>
          <h1>Benchmark</h1>
          <p>
            {''}
            {offline
              ? 'Saved live Hindsight trials and a separate offline rules test'
              : 'Groq with different retrieval contexts'}
          </p>
        </div>
        <a className="secondary" href="/api/benchmark" download="cargomem-report.json">
          <ArrowDownToLine />
          Export filing results
        </a>
      </div>
      <Trials />
      <h2>Filing rules · {report.dataset_size} synthetic cases</h2>
      <div className="steps metrics">
        {report.modes.map((m) => {
          const group = report.cases.filter((r) => r.mode === m.mode)
          return (
            <div key={m.mode} className="sheet metric">
              <h3>{m.mode}</h3>
              <div className="row space">
                <strong>{m.policy_compliance_pct}%</strong>
                <small>
                  {group.filter((r) => r.compliant).length} / {m.total_cases} matched
                </small>
              </div>
              <div className="track">
                <div style={{ width: m.policy_compliance_pct + '%' }} />
              </div>
              <p>
                {group.filter((r) => !r.compliant && r.verdict === 'APPROVED').length} false approvals ·{' '}
                {group.filter((r) => !r.compliant && r.verdict !== 'APPROVED').length} false blocks
              </p>
              {!offline && <small>Median retrieval {m.median_recall_latency_ms} ms</small>}
            </div>
          )
        })}
      </div>
      <div className="notice">
        <CircleAlert />
        <div>
          BM-18 needs review. The sample contract requires keeping the packaging for five business days.
          It does not establish a 120-hour filing deadline.
        </div>
      </div>
      <div className="sheet tableSheet">
        <div className="row space filters">
          <h2>
            Claim results <span className="count">{visible.length}</span>
          </h2>
          <div className="row">
            <select
              value={carrier}
              aria-label="Filter carrier"
              onChange={(e) => setCarrier(e.target.value)}
            >
              {['All carriers', ...new Set(rows.map((r) => r.carrier))].map((c) => (
                <option key={c}>{c}</option>
              ))}
            </select>
            <select
              aria-label="Filter results by final mode"
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
            >
              <option>All claims</option>
              <option>Final mode misses</option>
            </select>
          </div>
        </div>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>Claim</th>
                <th>Expected</th>
                {report.modes.map((m) => (
                  <th key={m.mode}>{m.mode}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {visible.map((r) => (
                <tr key={r.case_id}>
                  <td>
                    <b className="mono">{r.case_id}</b> {r.carrier.split(' ')[0]} · {r.claim_type}
                  </td>
                  <td>{r.expected_outcome === 'APPROVED' ? 'Approve' : 'Block'}</td>
                  {report.cases
                    .filter((c) => c.case_id === r.case_id)
                    .map((c) => (
                      <td key={c.mode}>
                        <span className={'row ' + (c.compliant ? 'good' : 'bad')}>
                          {c.compliant ? <Check /> : <X />}
                          {c.verdict === 'APPROVED' ? 'Approve' : 'Block'}
                        </span>
                      </td>
                    ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {!visible.length && <p className="notice">No results match these filters.</p>}
      </div>
      <p className="caption">
        Agreement with fixture labels · Generated {new Date(report.generated_at).toLocaleString()}
      </p>
    </section>
  )
}

type Trial = {
  generated_at: string
  summary: { passed: number; scenarios: number }
  trials: {
    scenario_id: string
    lane: string
    status: string
    checks: {
      condition: string
      status: string
      action: string
      fact: string
      document: string
      request_ms: number
      historical?: boolean
    }[]
  }[]
}
function Trials() {
  const [run, select] = useState('fresh')
  const [report, show] = useState<Trial>()
  const [selected, inspect] = useState<number>()
  const [error, fail] = useState('')
  useEffect(() => {
    let active = true
    show(undefined)
    fail('')
    api<Trial>('trials/' + run)
      .then((t) => {
        if (active) show(t)
      })
      .catch((e) => {
        if (active) fail(e.message)
      })
    return () => {
      active = false
    }
  }, [run])
  const trial = selected !== undefined ? report?.trials[selected] : undefined
  return (
    <div className="sheet trials">
      <div className="row space filters">
        <h2>
          Hindsight cloud ·{' '}
          {report && report.summary.passed + ' / ' + report.summary.scenarios + ' passed'}
        </h2>
        <select aria-label="Cloud trial" value={run} onChange={(e) => select(e.target.value)}>
          <option value="first">01 · Initial run</option>
          <option value="recheck">02 · Original lanes rechecked</option>
          <option value="fresh">03 · Fresh lanes</option>
        </select>
      </div>
      {error ? (
        <p className="alert">{error}</p>
      ) : (
        report && (
          <>
            <div className="scroll">
              <table>
                <thead>
                  <tr>
                    {['Shipment', 'Empty lane', 'Retain', 'Recall', 'New client', 'Other lane'].map(
                      (t) => (
                        <th key={t}>{t}</th>
                      ),
                    )}
                  </tr>
                </thead>
                <tbody>
                  {report.trials.map((t, i) => (
                    <tr key={t.lane}>
                      <td>
                        <button className="textLink" onClick={() => inspect(i)}>
                          {titles[Number(t.scenario_id.split('-')[1]) - 1]} ↗
                        </button>
                      </td>
                      {t.checks.map((c) => (
                        <td key={c.condition}>
                          <span className={'row ' + (c.status === 'passed' ? 'good' : 'bad')}>
                            {c.status === 'passed' ? <Check /> : <X />}
                            {c.historical ? 'Prior run' : (c.request_ms / 1000).toFixed(2) + 's'}
                          </span>
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="row space filters">
              <p>
                Saved {new Date(report.generated_at).toLocaleDateString()} · Synthetic denials. A new
                client uses the same server process.
              </p>
              <a className="subtle" href={'/api/trials/' + run} download={'memory-' + run + '.json'}>
                <ArrowDownToLine />
                Trial JSON
              </a>
            </div>
            {run !== 'fresh' && (
              <div className="notice">
                Summaries lost source IDs in the first run. The recheck uses the same writes and follows
                the underlying source facts.
              </div>
            )}
          </>
        )
      )}
      {trial && (
        <Modal name="Trial evidence" close={() => inspect(undefined)}>
          <b>Lane {trial.lane}</b>
          {trial.checks.map((c) => (
            <article key={c.condition}>
              <h3>
                {c.condition.replace(/_/g, ' ')} · {c.status}
              </h3>
              {c.fact && <p>{c.fact}</p>}
              {c.action && <div>{c.action}</div>}
              <small>{c.document}</small>
            </article>
          ))}
        </Modal>
      )}
    </div>
  )
}
