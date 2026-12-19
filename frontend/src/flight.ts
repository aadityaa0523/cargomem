import { api } from './ui'
import { cold, type RecordResult } from './useMemory'

export type Reason = 'clock' | 'serial' | 'empty'
const choices: Reason[] = ['clock', 'serial', 'empty']
const actions = {
  clock: 'Request a timestamp export with the UTC offset.',
  serial: 'Match the logger serial number to the shipment manifest.',
}
const signals = {
  clock: /\b(utc|time[ -]?zone|time offset)\b/i,
  serial: /\b(serial|logger (?:id|identifier))\b/i,
}

export function shuffle(): Reason[] {
  const plan = [...choices]
  for (let i = plan.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1))
    ;[plan[i], plan[j]] = [plan[j], plan[i]]
  }
  return plan
}

function blank(row: RecordResult) {
  return row.matched === false && row.fact_count === 0 && row.fact === null &&
    row.fact_id === null && row.document === null && row.action === null
}

export async function flight(plan: Reason[], progress: (message: string) => void): Promise<{
  before: RecordResult[]
  writes: (RecordResult | null)[]
  after: RecordResult[]
  passed: boolean[]
}> {
  const order = [...plan]
  if (order.length !== 3 || !choices.every((reason) => order.includes(reason)))
    throw Error('Choose one clock, one serial and one empty lane.')
  const lanes = order.map(() => crypto.randomUUID().replace(/-/g, '').slice(0, 12))
  if (new Set(lanes).size !== 3) throw Error('Duplicate lane generated. Retry the test.')
  const before: RecordResult[] = []
  const writes: (RecordResult | null)[] = []
  const after: RecordResult[] = []

  async function request(lane: string, reason?: 'clock' | 'serial') {
    const payload = reason ? { action: 'learn', reason } : { action: 'review' }
    const row = await api<RecordResult>('replay', { lane, scenario_id: cold, ...payload })
    if (row.lane !== lane || row.scenario_id !== cold || row.tag !== 'training-lane:' + lane)
      throw Error('The response belongs to another lane or shipment.')
    const first = before[0] ?? row
    const source = row.live ? 'Hindsight · ' + row.bank : 'Local rehearsal · no cloud'
    if (row.source !== source || row.source !== first.source || row.live !== first.live ||
      (row.live === true ? !row.bank : row.live !== false || row.bank !== null) ||
      !row.baseline || row.baseline !== first.baseline)
      throw Error('Inconsistent memory source or shipment baseline.')
    return row
  }

  progress('Checking three fresh lanes')
  for (const lane of lanes) {
    const row = await request(lane)
    if (!blank(row) || !row.query?.includes(lane))
      throw Error('Could not verify an empty starting lane. No denials were written.')
    before.push(row)
  }
  progress('Recording two different denials')
  for (const [i, reason] of order.entries()) {
    if (reason === 'empty') {
      writes.push(null)
      continue
    }
    const receipt = await request(lanes[i], reason)
    if (receipt.document !== 'training-denial-' + lanes[i] || receipt.query !== null ||
      receipt.matched !== false || receipt.action !== null)
      throw Error('Could not verify the denial receipt.')
    writes.push(receipt)
  }
  progress('Reviewing all three lanes without denial hints')
  for (const lane of lanes) after.push(await request(lane))
  const passed = after.map((row, i) => {
    if (row.query !== before[i].query) return false
    const reason = order[i]
    if (reason === 'empty') return blank(row)
    const fact = row.fact?.split(' | ')
      .filter((part) => !/^(When|Where|Involving):/.test(part)).join(' | ')
    return row.matched === true && row.action === actions[reason] &&
      row.document === writes[i]?.document && row.fact_count > 0 && !!row.fact_id &&
      after.every((other, j) => i === j || other.fact_id !== row.fact_id) &&
      !!fact && signals[reason].test(fact) &&
      !signals[reason === 'clock' ? 'serial' : 'clock'].test(fact) &&
      lanes.every((lane, j) => i === j || !row.fact?.includes(lane))
  })
  return { before, writes, after, passed }
}
