import React, { useState } from 'react'
import {
  AlertTriangle,
  BookOpen,
  BrainCircuit,
  Database,
  ExternalLink,
  History,
  Lock,
  ShieldAlert,
} from 'lucide-react'
import type { HindsightInspectorPayload } from '../types'

interface Props {
  inspector: HindsightInspectorPayload | null
}

type TabKey = 'experiences' | 'models' | 'citations' | 'overrides' | 'defense'

export const HindsightInspectorPanel: React.FC<Props> = ({ inspector }) => {
  const [tab, setTab] = useState<TabKey>('citations')

  const tabs: { key: TabKey; label: string; count: number; icon: React.ReactNode }[] = [
    {
      key: 'experiences',
      label: 'Experiences',
      count: inspector?.recalled_experiences.length ?? 0,
      icon: <History className="w-3 h-3" />,
    },
    {
      key: 'models',
      label: 'Mental Models',
      count: inspector?.mental_models.length ?? 0,
      icon: <BrainCircuit className="w-3 h-3" />,
    },
    {
      key: 'citations',
      label: 'Citations',
      count: inspector?.verified_citations.length ?? 0,
      icon: <BookOpen className="w-3 h-3" />,
    },
    {
      key: 'overrides',
      label: 'Overrides',
      count: inspector?.authority_overrides.length ?? 0,
      icon: <AlertTriangle className="w-3 h-3" />,
    },
    {
      key: 'defense',
      label: 'Defense',
      count: inspector?.memory_defense_redactions.length ?? 0,
      icon: <Lock className="w-3 h-3" />,
    },
  ]

  return (
    <aside className="flex flex-col gap-3 bg-slate-900/70 border border-slate-800 rounded-xl p-3.5 h-full overflow-hidden">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xs font-semibold uppercase tracking-wider text-cyan-400">
            3. Live Hindsight Brain Inspector
          </h2>
          <p className="text-[11px] text-slate-400">
            claims-day30 ↔ carrier-contracts-kb
          </p>
        </div>
        {inspector && (
          <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-slate-800 text-cyan-300 border border-slate-700">
            recall {inspector.recall_latency_ms}ms
          </span>
        )}
      </div>

      {/* Tab Strip */}
      <div className="grid grid-cols-5 gap-1 bg-slate-950 p-1 rounded-lg border border-slate-800">
        {tabs.map((t) => {
          const active = tab === t.key
          const alertGlow =
            (t.key === 'overrides' || t.key === 'defense') && t.count > 0 && !active
              ? 'text-amber-300'
              : ''
          return (
            <button
              key={t.key}
              onClick={() => setTab(t.key)}
              className={`flex flex-col items-center justify-center py-1.5 px-1 rounded text-[10px] font-medium transition ${
                active
                  ? 'bg-cyan-600/25 text-cyan-300 border border-cyan-500/40'
                  : `text-slate-400 hover:text-slate-200 ${alertGlow}`
              }`}
            >
              <span className="flex items-center gap-1">
                {t.icon}
                <span className="font-mono">({t.count})</span>
              </span>
              <span className="truncate max-w-full mt-0.5">{t.label}</span>
            </button>
          )
        })}
      </div>

      {/* Tab Body */}
      <div className="flex-1 overflow-y-auto space-y-2 pr-0.5">
        {!inspector ? (
          <div className="flex flex-col items-center justify-center h-48 text-center text-slate-500 text-xs">
            <Database className="w-6 h-6 mb-2 opacity-50" />
            Trigger a scenario to inspect live Hindsight recall, mental models, and KB citations.
          </div>
        ) : (
          <>
            {tab === 'experiences' && (
              <div className="space-y-2">
                {inspector.recalled_experiences.length === 0 ? (
                  <p className="text-xs text-slate-500 p-2">No recalled experiences returned.</p>
                ) : (
                  inspector.recalled_experiences.map((exp, idx) => (
                    <div
                      key={idx}
                      className="p-2.5 rounded-lg bg-slate-950/80 border border-slate-800 text-xs space-y-1"
                    >
                      <div className="flex items-center justify-between gap-2 text-[10px] font-mono">
                        <span className="px-1.5 py-0.5 rounded bg-indigo-500/15 text-indigo-300 border border-indigo-500/30 uppercase">
                          {exp.fact_type}
                        </span>
                        {exp.document_id && (
                          <span className="text-slate-400 truncate">{exp.document_id}</span>
                        )}
                      </div>
                      <p className="text-slate-200 leading-relaxed">{exp.text}</p>
                    </div>
                  ))
                )}
              </div>
            )}

            {tab === 'models' && (
              <div className="space-y-2">
                {inspector.mental_models.map((mm) => (
                  <div
                    key={mm.id}
                    className="p-2.5 rounded-lg bg-slate-950/80 border border-slate-800 text-xs space-y-1"
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-cyan-300">{mm.name}</span>
                      <span className="text-[10px] font-mono text-slate-500">{mm.id}</span>
                    </div>
                    <p className="text-[11px] text-slate-400 italic">{mm.source_query}</p>
                    {mm.content && (
                      <p className="text-[11px] text-slate-200 mt-1 border-t border-slate-800 pt-1.5 whitespace-pre-wrap">
                        {mm.content}
                      </p>
                    )}
                  </div>
                ))}
              </div>
            )}

            {tab === 'citations' && (
              <div className="space-y-2">
                {inspector.reflect_summary && (
                  <div className="p-2.5 rounded-lg bg-cyan-950/20 border border-cyan-500/30 text-xs">
                    <p className="text-[10px] font-semibold uppercase text-cyan-300 mb-1">
                      Hindsight reflect() Synthesis ({inspector.reflect_latency_ms}ms)
                    </p>
                    <p className="text-slate-200 text-[11px] leading-relaxed whitespace-pre-wrap">
                      {inspector.reflect_summary}
                    </p>
                  </div>
                )}

                {inspector.verified_citations.map((cit, idx) => {
                  const pdfName = cit.filename?.split(' ')[0]
                  const isPdf = pdfName?.endsWith('.pdf')
                  return (
                    <div
                      key={idx}
                      className="p-2.5 rounded-lg bg-slate-950/80 border border-slate-800 text-xs space-y-1.5"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-1.5">
                        <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-cyan-500/15 text-cyan-300 border border-cyan-500/30">
                          {cit.source_bank}
                        </span>
                        <div className="flex items-center gap-1">
                          {cit.page && (
                            <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-slate-800 text-slate-200">
                              Page {cit.page}
                            </span>
                          )}
                          {cit.clause && (
                            <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
                              {cit.clause}
                            </span>
                          )}
                        </div>
                      </div>
                      {cit.filename && (
                        <div className="flex items-center justify-between text-[11px] text-slate-300 font-medium">
                          <span className="truncate">{cit.filename}</span>
                          {isPdf && pdfName && (
                            <a
                              href={`/api/contracts/${pdfName}`}
                              target="_blank"
                              rel="noreferrer"
                              className="inline-flex items-center gap-1 text-cyan-400 hover:underline shrink-0"
                            >
                              PDF <ExternalLink className="w-3 h-3" />
                            </a>
                          )}
                        </div>
                      )}
                      <p className="text-[11px] text-slate-300 leading-relaxed">{cit.quote}</p>
                    </div>
                  )
                })}
              </div>
            )}

            {tab === 'overrides' && (
              <div className="space-y-2">
                {inspector.authority_overrides.length === 0 ? (
                  <div className="p-3 rounded-lg bg-slate-950/60 border border-slate-800 text-xs text-slate-400">
                    No conflicting ops memos detected for this claim. Knowledge Bank clauses align cleanly.
                  </div>
                ) : (
                  inspector.authority_overrides.map((ov, idx) => (
                    <div
                      key={idx}
                      className="p-3 rounded-lg bg-amber-950/30 border border-amber-500/40 text-xs space-y-1.5"
                    >
                      <div className="flex items-center justify-between">
                        <span className="inline-flex items-center gap-1 font-bold text-amber-300">
                          <AlertTriangle className="w-3.5 h-3.5" />
                          AUTHORITY OVERRIDE ({ov.severity})
                        </span>
                        <span className="text-[10px] font-mono bg-slate-900 px-1.5 py-0.5 rounded text-amber-200">
                          Page {ov.page ?? '?'} • {ov.clause}
                        </span>
                      </div>
                      <p className="text-[11px] text-rose-200">
                        <strong>Conflicting Claim:</strong> {ov.conflicting_claim}
                      </p>
                      <p className="text-[11px] text-emerald-200">
                        <strong>Authoritative KB ({ov.authoritative_source}):</strong> {ov.resolution}
                      </p>
                    </div>
                  ))
                )}
              </div>
            )}

            {tab === 'defense' && (
              <div className="space-y-2">
                {inspector.memory_defense_redactions.length === 0 ? (
                  <div className="p-3 rounded-lg bg-slate-950/60 border border-slate-800 text-xs text-slate-400">
                    Memory Defense scanned payload: 0 leaked credentials or prompt injections detected.
                  </div>
                ) : (
                  inspector.memory_defense_redactions.map((red, idx) => (
                    <div
                      key={idx}
                      className="p-3 rounded-lg bg-rose-950/25 border border-rose-500/40 text-xs space-y-1"
                    >
                      <div className="flex items-center justify-between">
                        <span className="inline-flex items-center gap-1 font-bold text-rose-300">
                          <ShieldAlert className="w-3.5 h-3.5" />
                          {red.rule_name}
                        </span>
                        <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-slate-900 text-rose-200">
                          {red.pattern_type}
                        </span>
                      </div>
                      <p className="font-mono text-[11px] text-slate-200">
                        Intercepted: {red.redacted_preview}
                      </p>
                      <p className="text-[10px] text-slate-400">
                        Sanitized before Hindsight retain() & Groq adjudication ({red.location}).
                      </p>
                    </div>
                  ))
                )}
              </div>
            )}
          </>
        )}
      </div>
    </aside>
  )
}
