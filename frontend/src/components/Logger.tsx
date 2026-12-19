import { useRef, useState } from 'react'
import {
  Upload,
  ArrowUpRight,
  Download,
  LoaderCircle,
  Thermometer,
  CheckCircle2,
  RotateCcw,
  FileCheck2,
} from 'lucide-react'
import { Modal } from '../ui'
import { saveText } from './Replay'
import type { LoggerReport } from '../types'

// A deterministic, fictional 10-hour export. Each sample represents the next interval.
const example = [
  4.4, 4.8, 5, 4.1, 3.9, 4, 4.3, 4.9, 5.3, 4.7, 4.3, 4.7, 5.1, 5, 4.6, 4.3, 4.5, 5.1, 6.3, 7.5, 9.1,
  11.3, 13.1, 14.8, 13.2, 10.5, 7.7, 6.6, 5.7, 5.3, 4.8, 4.9, 4.3, 4.2, 4.4, 4.8, 4.7, 4.6, 4.9, 5, 5.1,
]
export const sampleCsv = [
  'timestamp,temperature_c,logger_serial',
  ...example.map(
    (v, i) => new Date(Date.UTC(2026, 11, 17, 5, 15 * i)).toISOString() + ',' + v + ',TT-HYD-204',
  ),
].join('\r\n')

const clock = (d: string) => new Date(d).toISOString().slice(11, 16)
function Chart({ report: r }: { report: LoggerReport }) {
  const v = r.temperatures_c
  const bottom = Math.min(0, ...v) - 1,
    top = Math.max(12, ...v) + 2
  const y = (t: number) => 122 - ((t - bottom) / (top - bottom)) * 110
  const x = (i: number) => 28 + i * (545 / (v.length - 1))
  const points = v.map((t, i) => x(i) + ',' + y(t)).join(' ')
  const [index, at] = useState(v.indexOf(Math.max(...v)))
  const time = new Date(Date.parse(r.start) + index * 900000).toISOString()
  return (
    <div className="chart">
      <div className="row space">
        <b>
          {clock(time)} UTC · {v[index]} °C
        </b>
        <small>{r.readings} readings · 15 min</small>
      </div>
      <svg
        aria-label="Temperature measurements. Green band marks the two to eight degree target."
        viewBox="0 0 590 150"
        onPointerMove={(e) => {
          const b = e.currentTarget.getBoundingClientRect()
          at(
            Math.max(
              0,
              Math.min(
                v.length - 1,
                Math.round(((((e.clientX - b.left) / b.width) * 590 - 28) / 545) * (v.length - 1)),
              ),
            ),
          )
        }}
      >
        <rect x="28" y={y(8)} width="545" height={y(2) - y(8)} fill="#dbf5ec" />
        {[8, 2].map((t) => (
          <g key={t}>
            <text x="1" y={y(t) + 4}>
              {t}°
            </text>
            <path d={'M28 ' + y(t) + 'h545'} stroke="#72bcad" strokeDasharray="3 3" />
          </g>
        ))}
        <polyline
          points={points}
          fill="none"
          stroke="#107e63"
          strokeWidth="2.6"
          strokeLinejoin="round"
        />
        {v.map((t, i) =>
          i < v.length - 1 && (t > 8 || t < 2 || v[i + 1] > 8 || v[i + 1] < 2) ? (
            <line
              key={i}
              x1={x(i)}
              y1={y(t)}
              x2={x(i + 1)}
              y2={y(v[i + 1])}
              stroke="#e66222"
              strokeWidth="2.9"
            />
          ) : null,
        )}
        <path d={'M' + x(index) + ' 6v116'} stroke="#475569" strokeDasharray="4 4" />
        <circle cx={x(index)} cy={y(v[index])} fill="#17202b" r="5" stroke="white" strokeWidth="2" />
        <text x="28" y="143">
          {clock(r.start)}
        </text>
        <text x="573" y="143" textAnchor="end">
          {clock(r.end)}
        </text>
      </svg>
    </div>
  )
}
export function Logger({
  report,
  apply,
  busy,
  ready,
  serial,
}: {
  serial: boolean
  report?: LoggerReport | null
  apply: (text: string) => Promise<void>
  busy: boolean
  ready?: boolean
}) {
  const invalid = serial ? sampleCsv.replace('TT-HYD-204', '') : sampleCsv.replace('Z,4.4,', ',4.4,')
  const [open, show] = useState(false)
  const [error, problem] = useState('')
  const [working, wait] = useState(false)
  const [name, setName] = useState('')
  const input = useRef<HTMLInputElement>(null)
  async function run(text: string, label: string) {
    problem('')
    wait(true)
    try {
      await apply(text)
      setName(label)
      show(false)
      if (text)
        window.setTimeout(
          () =>
            document.querySelector('.logger')?.scrollIntoView({ behavior: 'smooth', block: 'center' }),
          100,
        )
    } catch (e) {
      problem((e as Error).message)
    } finally {
      wait(false)
    }
  }
  const upload = () => {
    problem('')
    show(true)
  }
  return (
    <section className="sheet logger">
      <div className="row space">
        <div className="row">
          <span className={'badgeIcon ' + (report ? 'ok' : '')}>
            <Thermometer />
          </span>
          <div>
            <h3>{report ? 'Logger CSV checked' : 'Raw logger CSV missing'}</h3>
            <small>
              {report
                ? report.serial + ' · ' + (name || 'Attached export')
                : '14.8°C peak on screenshot · Duration unknown'}
            </small>
          </div>
        </div>
        <button className="secondary" disabled={working || busy} onClick={upload}>
          {report ? <RotateCcw /> : <Upload />}
          {report ? 'Replace' : 'Attach CSV'}
        </button>
      </div>
      {report && (
        <>
          <Chart key={report.start + report.serial + report.readings} report={report} />
          <div className="traceStats">
            <div>
              <small>Peak</small>
              <b>{report.peak_c} °C</b>
            </div>
            <div>
              <small>Outside 2–8°C</small>
              <b>~{report.excursion_minutes} min</b>
            </div>
            <div>
              <small>Verifier</small>
              <b className={ready ? 'good' : 'hold'}>{ready ? 'Ready for review' : 'On hold'}</b>
            </div>
          </div>
          <p>
            Each sample represents the following 15 minutes. The final reading adds no time. Confirm
            device identity and trip coverage before filing.
          </p>
          <button className="textLink" onClick={() => run('', '')} disabled={busy || working}>
            <RotateCcw />
            Remove CSV
          </button>
        </>
      )}
      {open && (
        <Modal name="Check the logger export" close={() => !working && show(false)}>
          <p>
            Upload a synthetic CSV, or run the sample. The verifier checks the timestamps, device serial,
            temperature and reading intervals. Only the summary goes to configured AI services.
          </p>
          <input
            ref={input}
            type="file"
            hidden
            accept=".csv,text/csv"
            onChange={async (e) => {
              const f = e.currentTarget.files?.[0]
              e.currentTarget.value = ''
              if (!f) return
              if (f.size > 150000 || !f.size) {
                problem('Use a non-empty CSV up to 150 KB.')
                return
              }
              try {
                await run(await f.text(), f.name)
              } catch {
                problem('Could not read this file.')
              }
            }}
          />
          <button className="drop" disabled={working} onClick={() => input.current?.click()}>
            <FileCheck2 />
            Choose CSV file<small>timestamp, temperature_c, logger_serial</small>
          </button>
          <button className="subtle" onClick={() => saveText('DHL-example.csv', sampleCsv, 'text/csv')}>
            <Download />
            Download example · 41 readings
          </button>
          <div className="demoRows">
            <button disabled={working} className="secondary" onClick={() => run(invalid, 'invalid.csv')}>
              {serial ? 'Test missing serial' : 'Test missing offset'}
            </button>
            <button
              disabled={working}
              className="primary"
              onClick={() => run(sampleCsv, 'DHL-example.csv')}
            >
              <CheckCircle2 />
              Use valid sample
            </button>
          </div>
          {working && (
            <p className="row">
              <LoaderCircle className="spin" />
              Checking file and re-running the verifier…
            </p>
          )}
          {error && (
            <div role="alert" className="alert">
              {error}
            </div>
          )}
          <a
            className="textLink"
            href="/api/contracts/dhl_global_forwarding_msa_2026.pdf#page=2"
            target="_blank"
            rel="noreferrer"
          >
            Sample agreement · §5.3
            <ArrowUpRight />
          </a>
        </Modal>
      )}
    </section>
  )
}
