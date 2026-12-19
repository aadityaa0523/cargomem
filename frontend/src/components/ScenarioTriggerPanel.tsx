import { useState, type FormEvent } from 'react'
import {
  ArrowRight,
  Clock3,
  Database,
  Search,
  Settings2,
  Ship,
  Plane,
  Truck,
  Package,
  X,
  LoaderCircle,
} from 'lucide-react'
import type { ScenarioItem, InjectMemoryResponse } from '../types'
import { api, title, carrier, kind, money } from '../ui'

export function ScenarioTriggerPanel({
  items,
  active,
  choose,
  note,
  settings,
}: {
  items: ScenarioItem[]
  active?: ScenarioItem
  choose: (s: ScenarioItem) => void
  note: () => void
  settings: () => void
}) {
  const [term, setTerm] = useState('')
  const shown = items.filter((s) =>
    [title(s), s.carrier, s.manifest.bol_number, s.claim_type, s.manifest.origin, s.manifest.destination]
      .join(' ')
      .toLowerCase()
      .includes(term.trim().toLowerCase()),
  )
  return (
    <aside className="queue">
      <div className="row">
        <h2>Claim queue</h2>
        <span className="count">{items.length}</span>
      </div>
      <div className="search">
        <Search />
        <input
          aria-label="Search claims"
          placeholder="Search claims…"
          value={term}
          onChange={(e) => setTerm(e.target.value)}
        />
        {term && (
          <button aria-label="Clear search" onClick={() => setTerm('')}>
            <X />
          </button>
        )}
      </div>
      <div className="queueList">
        {shown.map((s) => {
          const Icon = [Ship, Plane, Truck, Ship][kind(s)] || Package
          return (
            <button
              key={s.scenario_id}
              className="queueItem"
              aria-pressed={active === s}
              onClick={() => choose(s)}
            >
              <span className="row space">
                <span className="row company">
                  <Icon />
                  {carrier(s)}
                </span>
                <span className="row age">
                  <Clock3 />
                  {s.hours_since_delivery}h
                </span>
              </span>
              <strong>{title(s)}</strong>
              <span className="row space">
                <span className="mono">{String(s.manifest.bol_number)}</span>
                <b>{money(s.claimed_amount_usd)}</b>
              </span>
            </button>
          )
        })}
        {!shown.length && <p>No matching claims.</p>}
      </div>
      <div className="railTools">
        <button onClick={note}>
          <Database />
          Add a memory
        </button>
        <button onClick={settings}>
          <Settings2 />
          Session settings
        </button>
      </div>
      <small>Demo workspace · Synthetic data</small>
    </aside>
  )
}

export function ClaimForm({ submit }: { submit: (s: ScenarioItem) => void }) {
  const [error, setError] = useState('')
  const [pending, setPending] = useState(false)
  function send(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const form = new FormData(e.currentTarget)
    const get = (k: string) => String(form.get(k) || '').trim()
    const id = crypto.randomUUID().slice(0, 8)
    const finish = (src = '') =>
      submit({
        scenario_id: 'custom-' + id,
        title: get('type'),
        short_label: get('type'),
        claim_type: get('type'),
        carrier: get('carrier'),
        claimed_amount_usd: Number(get('amount')),
        hours_since_delivery: Number(get('hours')),
        pod_status: get('pod'),
        image_filename: src,
        manifest: {
          bol_number: get('bol') || 'CM-' + id.toUpperCase(),
          origin: get('origin'),
          destination: get('destination'),
        },
        invoice: { declared_value_usd: Number(get('amount')) },
        ops_notes: get('notes'),
        attached_evidence: get('evidence')
          .split(/[,\n]/)
          .map((v) => v.trim())
          .filter(Boolean),
        expected_stateless_flaw: '',
        expected_cargomem_outcome: '',
      })
    if (!get('carrier') || !get('type')) return setError('Enter a carrier and a claim type.')
    const file = form.get('photo')
    if (file instanceof File && file.size) {
      if (file.size > 5000000 || !['image/png', 'image/jpeg', 'image/webp'].includes(file.type))
        return setError('Choose a JPEG, PNG or WebP under 5 MB.')
      const reader = new FileReader()
      reader.onload = () => finish(String(reader.result))
      reader.onerror = () => {
        setError('Cannot read the photo.')
        setPending(false)
      }
      setPending(true)
      reader.readAsDataURL(file)
    } else finish()
  }
  return (
    <form className="fields" onSubmit={send}>
      <p className="wide">
        Use synthetic details. Configured services receive claim text. Custom claims require manual
        review.
      </p>
      <label>
        Carrier
        <input name="carrier" required placeholder="Maersk" />
      </label>
      <label>
        Claim type
        <input name="type" required placeholder="Water damage" />
      </label>
      <label>
        Amount (USD)
        <input name="amount" required type="number" min=".01" step=".01" />
      </label>
      <label>
        Hours since delivery
        <input name="hours" required type="number" min="0" />
      </label>
      <label>
        Origin
        <input name="origin" />
      </label>
      <label>
        Destination
        <input name="destination" />
      </label>
      <label>
        Bill of lading
        <input name="bol" />
      </label>
      <label>
        Proof of delivery
        <input name="pod" placeholder="Clean POD" />
      </label>
      <label className="wide">
        Evidence list
        <textarea name="evidence" placeholder="One document per line" />
      </label>
      <label className="wide">
        Operations notes
        <textarea name="notes" />
      </label>
      <label className="wide">
        Photo for manual inspection
        <input name="photo" type="file" accept="image/png,image/jpeg,image/webp" />
      </label>
      {error && <div className="wide alert">{error}</div>}
      <button className="primary wide" disabled={pending}>
        Review claim
        <ArrowRight />
      </button>
    </form>
  )
}

export function MemoryForm({ cloud }: { cloud: boolean }) {
  const [text, setText] = useState('Operations reports a 14-day filing window for Maersk water damage.')
  const [result, setResult] = useState<InjectMemoryResponse>()
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  async function submit() {
    setPending(true)
    setError('')
    setResult(undefined)
    try {
      setResult(await api<InjectMemoryResponse>('inject-memory', { content: text }))
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setPending(false)
    }
  }
  return (
    <>
      <p>
        Replace the demo note in claims-day30 and check it against the carrier contract. Use fictional
        information only.
      </p>
      <label>
        Operations note
        <textarea rows={4} value={text} onChange={(e) => setText(e.target.value)} />
      </label>
      {!cloud && (
        <p className="notice">
          Configure Hindsight to write a cloud memory. Local rehearsal is available in Memory replay.
        </p>
      )}
      <button className="primary" disabled={!cloud || pending || !text.trim()} onClick={submit}>
        {pending ? <LoaderCircle className="spin" /> : <Database />}Save and verify
      </button>
      {error && <p className="alert">{error}</p>}
      {result && (
        <div>
          <h3>Saved · {result.redactions.length} redactions</h3>
          <p>{result.sanitized_content}</p>
          {result.authority_overrides.map((o, i) => (
            <p key={i}>{o.resolution}</p>
          ))}
          <p>{result.reflect_verdict}</p>
        </div>
      )}
    </>
  )
}
