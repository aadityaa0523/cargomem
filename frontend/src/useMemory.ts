import { useEffect, useRef, useState } from 'react'
import { api } from './ui'

export const cold = 'scenario-2-dhl-coldchain'
export type Scenario = {
  scenario_id: string
  baseline: string
  contract: string
  clause: string
  page: number
  reasons: { id: string; label: string }[]
}
export type RecordResult = {
  source: string
  live: boolean
  scenario_id: string
  lane: string
  baseline: string
  document: string | null
  fact: string | null
  fact_id: string | null
  fact_count: number
  action: string | null
  query: string | null
  tag: string
  matched: boolean
  latency_ms: number
  observed_at: string
  recorded_at: string | null
  bank: string | null
}
type Run = {
  lane: string
  history: RecordResult[]
  check?: RecordResult
  save?: RecordResult
  control?: RecordResult
  reason?: string
}
type Command = 'review' | 'learn' | 'control'
const newId = () => crypto.randomUUID().replace(/-/g, '').slice(0, 12)
const laneKey = (id: string) => 'cargoLane:' + id
function fresh(id: string, renew = false): Run {
  const key = laneKey(id)
  const lane = (!renew && sessionStorage.getItem(key)) || newId()
  sessionStorage.setItem(key, lane)
  return { lane, history: [] }
}

export function useMemory(id: string, epoch: number) {
  const [options, setOptions] = useState<Scenario[]>([])
  const [problem, setProblem] = useState('')
  const [run, setRun] = useState<Run>(() => fresh(id))
  const [pending, setPending] = useState<Command>()
  const [error, setError] = useState('')
  const generation = useRef(0)
  const [refresh, setRefresh] = useState(0)
  useEffect(() => {
    let valid = true
    api<{ scenarios: Scenario[] }>('replay/options')
      .then((v) => {
        if (valid) {
          setOptions(v.scenarios)
          setProblem('')
        }
      })
      .catch(() => valid && setProblem('Memory service unavailable. Check the server version.'))
    return () => {
      valid = false
    }
  }, [refresh])
  const scenario = options.find((o) => o.scenario_id === id)
  async function execute(command: Command, reason?: string, state = run) {
    const token = ++generation.current
    setPending(command)
    setError('')
    try {
      const lane = command === 'control' ? newId() : state.lane
      const payload =
        command === 'learn'
          ? { lane, scenario_id: id, action: 'learn', reason }
          : { lane, scenario_id: id, action: 'review' }
      const result = await api<RecordResult>('replay', payload)
      if (token !== generation.current) return
      if (result.scenario_id !== id || result.lane !== lane)
        throw Error('Mismatched lane. Review again.')
      const updated = { ...state, history: [...state.history, result].slice(-12) }
      if (command === 'learn') {
        const saved = { ...updated, save: result, reason, check: undefined, control: undefined }
        setRun(saved)
        await execute('review', undefined, saved)
      } else if (command === 'control') setRun({ ...updated, control: result })
      else setRun({ ...updated, check: result })
    } catch (e) {
      if (token === generation.current) setError((e as Error).message)
    } finally {
      if (token === generation.current) setPending(undefined)
    }
  }
  function start(renew = true) {
    const next = fresh(id, renew)
    setRun(next)
    void execute('review', undefined, next)
  }
  useEffect(() => {
    generation.current++
    setRun(fresh(id))
    setError('')
    setPending(undefined)
    if (scenario) start(false)
    return () => {
      generation.current++
    }
  }, [id, scenario, epoch])
  return {
    run,
    pending,
    error: problem || error,
    scenario,
    execute,
    start,
    reconnect: () => setRefresh((n) => n + 1),
  }
}
export type Memory = ReturnType<typeof useMemory>
