import { useEffect, useRef, type ReactNode } from 'react'
import { X } from 'lucide-react'
import type { ScenarioItem } from './types'

export const money = (n: number) => '$' + n.toLocaleString('en-US', { maximumFractionDigits: 2 })
export const titles = [
  'Water-damaged pallet',
  'Cold-chain excursion',
  'Crushed inverter crate',
  'Conflicting filing memo',
]
export function kind(s: ScenarioItem) {
  return s.scenario_id.startsWith('custom-') ? -1 : Number(s.scenario_id.split('-')[1]) - 1
}
export function title(s: ScenarioItem) {
  return titles[kind(s)] || s.title
}
export const carrier = (s: ScenarioItem) => (kind(s) === -1 ? s.carrier : s.carrier.split(' ')[0])
export const route = (s: ScenarioItem) =>
  [s.manifest.origin, s.manifest.destination].map((t) =>
    kind(s) === -1 ? String(t || 'Unknown') : String(t || 'Unknown').split(' ')[0],
  )
export async function api<T>(path: string, body?: unknown): Promise<T> {
  const res = await fetch(
    '/api/' + path,
    body === undefined
      ? {}
      : {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(body),
        },
  )
  if (!res.ok) {
    const info = await res.json().catch(() => ({}))
    throw Error(
      typeof info.detail === 'string'
        ? info.detail
        : res.status === 422
          ? 'Check the required fields and amounts.'
          : 'Request failed. Check your connection and try again.',
    )
  }
  return res.json()
}
export function Modal({
  name,
  close,
  children,
}: {
  name: string
  close: () => void
  children: ReactNode
}) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const el = ref.current!
    el.showModal()
    return () => el.close()
  }, [])
  return (
    <dialog
      ref={ref}
      aria-label={name}
      onCancel={close}
      onClick={(e) => {
        if (e.target === ref.current) close()
      }}
    >
      <div className="dialogBody">
        <div className="row space">
          <h2>{name}</h2>
          <button className="icon" aria-label="Close" onClick={close}>
            <X />
          </button>
        </div>
        {children}
      </div>
    </dialog>
  )
}
export function List({ items }: { items: string[] }) {
  return items.length ? (
    <ul>
      {items.map((t, i) => (
        <li key={i}>{t}</li>
      ))}
    </ul>
  ) : null
}
