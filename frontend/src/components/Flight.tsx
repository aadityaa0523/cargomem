import { useState } from 'react'
import { Download, Shuffle, ArrowRight, ScanBarcode, Clock3, CircleDashed, Check, X, RotateCcw } from 'lucide-react'
import { flight, shuffle, type Reason } from '../flight'
import { saveText } from './Replay'
import './flight.css'

const labels = { clock: 'Missing UTC offset', serial: 'Missing serial number', empty: 'No previous denial' }
const icons = { clock: Clock3, serial: ScanBarcode, empty: CircleDashed }
const letters = ['A', 'B', 'C']
type Report = Awaited<ReturnType<typeof flight>>

export function Flight({ cloud }: { cloud?: boolean }) {
  const [plan, setPlan] = useState<Reason[]>(['clock','serial','empty'])
  const [report, setReport] = useState<Report>()
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  function deal() {
    let next = shuffle()
    if (next.join() === plan.join()) next = [plan[1],plan[2],plan[0]]
    setPlan(next)
    setReport(undefined)
    setError('')
  }
  async function run() {
    setError('')
    try { setReport(await flight(plan, setBusy)) }
    catch(e) { setError((e as Error).message) }
    finally { setBusy('') }
  }
  const count = report?.passed.filter(Boolean).length
  return <div className={'ft '+(busy ? 'ftWorking' : '')}>
    <div className="ftInner">
      <div className="ftMeta"><span>FRA &nbsp; → &nbsp; HYD &nbsp; / &nbsp; DGF–771204</span>
        <span>{report?.after[0].source ?? (cloud === undefined ? 'Checking source' : cloud ? 'Hindsight configured' : 'Local rehearsal · no cloud')}</span>
      </div>
      <div className="ftIntro">
        <div><h1>One shipment.<br/><em>Three histories.</em></h1>
          <p>Same $112,000 claim. Same contract. Give two lanes different reasons for a denial. Can the third stay silent?</p></div>
        <div className="ftControls">
          {!report ? <><button onClick={deal} disabled={!!busy}><Shuffle/> Shuffle histories</button>
          <button className="ftGo" onClick={run} disabled={!!busy || cloud===undefined}>{busy ? 'Testing…' : 'Run flight test'} <ArrowRight/></button></> :
          <><button onClick={deal}><RotateCcw/> New test</button>
          <button className="ftGo" onClick={()=>saveText('CargoMem-flight-'+report.after[0].lane+'.json',JSON.stringify({synthetic:true,plan,...report},null,2),'application/json')}><Download/> Download audit</button></>}
        </div>
      </div>
      <div className="ftRun" aria-live="polite">
        <strong>{report ? count+' of 3 verified' : (busy || 'The first email')}</strong>
        <span>{report ? report.before[0].baseline : 'All three start with the same request for the raw logger CSV.'}</span>
      </div>
      <svg viewBox="0 0 900 84" className="journey ftPaths" aria-hidden="true" preserveAspectRatio="none">
        {[150,450,750].map((end,i)=><g key={end} stroke={['#ff915b','#70e4cf','#bfa6ff'][i]} fill="none">
          <path d={'M450 0 C450 46 '+end+' 22 '+end+' 84'} strokeOpacity=".3" strokeWidth="4"/>
          <path className="ftDash" d={'M450 0 C450 46 '+end+' 22 '+end+' 84'} strokeDasharray="6 5" strokeWidth="2"/>
          <path d={'M'+(end-6)+' 70l6 7 6-7'} strokeWidth="2.5"/>
        </g>)}
      </svg>
      <div className="ftTickets">
        {plan.map((reason,i)=>{
          const Icon=icons[reason], row=report?.after[i], ok=report?.passed[i]
          return <section className="ftTicket" key={letters[i]+reason}>
            <div className="ftStub"><b>LANE {letters[i]}</b><i/>{row && <span className={ok?'ftOK':'ftBad'}>{ok?<Check/>:<X/>}{ok?'Verified':'Mismatch'}</span>}</div>
            <div className="ftReason"><Icon/>{labels[reason]}</div>
            <div className="ftAnswer">
              <small>{row ? 'EMAIL CHANGE' : 'EXPECTED CHANGE'}</small>
              <p>{row ? (row.action || (row.fact_count ? 'Evidence returned without a clear action.' : 'No extra request.')) :
                reason==='empty'?'Keep the original request.':reason==='clock'?'Ask for the time offset.':'Match the device to the manifest.'}</p>
            </div>
            {row && <details><summary>Inspect lookup</summary><p>{row.query}</p><p>{row.fact || 'No matching fact returned.'}</p>
              <code>Lane {row.lane}<br/>Document {row.document || '—'}<br/>Fact {row.fact_id || '—'}<br/>{row.latency_ms} ms</code></details>}
          </section>
        })}
      </div>
      {error && <p role="alert" className="ftError">{error} No score. Retry with fresh lanes.</p>}
      <div className="ftFoot"><span>01 &nbsp; Check three empty lanes</span><span>02 &nbsp; Save two synthetic denials</span><span>03 &nbsp; Repeat the original queries</span></div>
      <p className="ftNote">{report ? 'A pass requires the right follow-up and source document on each taught lane, and zero facts on the untouched lane.' : cloud ? 'Running this test stores two synthetic denials in Hindsight. Each run uses fresh lane IDs.' : 'Rehearsal uses temporary server memory.'} No email is sent.</p>
    </div>
  </div>
}
