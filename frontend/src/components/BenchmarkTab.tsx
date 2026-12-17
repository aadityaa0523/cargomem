import React from 'react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { Activity, Award, CheckCircle2, Clock, ShieldCheck } from 'lucide-react'
import type { BenchmarkReport } from '../types'

interface Props {
  report: BenchmarkReport | null
}

export const BenchmarkTab: React.FC<Props> = ({ report }) => {
  if (!report) {
    return (
      <div className="p-8 text-center text-slate-400 text-sm">
        Benchmark report not loaded yet. Run <code className="text-cyan-300">python -m backend.eval.run_benchmark</code>.
      </div>
    )
  }

  const chartData = report.modes.map((m) => ({
    name: m.mode.replace(' (No Memory)', '').replace(' (claims-day30)', '').replace(' (Day-30 Memory + Linked KB)', ' + KB'),
    'Approval Rate %': m.approval_rate_pct,
    'Policy Compliance %': m.policy_compliance_pct,
    'Repeat-Mistake Rate %': m.repeat_mistake_rate_pct,
  }))

  const latencyData = report.modes.map((m) => ({
    name: m.mode.split(' ')[0],
    'Median Recall Latency (ms)': m.median_recall_latency_ms,
    'Recovered ($k)': Math.round(m.total_recovered_usd / 1000),
  }))

  const cargomem = report.modes[report.modes.length - 1]
  const stateless = report.modes[0]

  return (
    <div className="flex flex-col gap-4 h-full overflow-y-auto pr-1">
      {/* KPI Strip */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-3.5">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>CargoMem Approval Rate</span>
            <Award className="w-4 h-4 text-emerald-400" />
          </div>
          <p className="text-2xl font-bold text-emerald-400 mt-1 font-mono">
            {cargomem.approval_rate_pct}%
          </p>
          <p className="text-[11px] text-slate-400 mt-0.5">
            vs {stateless.approval_rate_pct}% Stateless Groq
          </p>
        </div>

        <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-3.5">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Repeat-Mistake Rate</span>
            <Activity className="w-4 h-4 text-cyan-400" />
          </div>
          <p className="text-2xl font-bold text-cyan-300 mt-1 font-mono">
            {cargomem.repeat_mistake_rate_pct}%
          </p>
          <p className="text-[11px] text-slate-400 mt-0.5">
            Down from {stateless.repeat_mistake_rate_pct}% cold-start
          </p>
        </div>

        <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-3.5">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Policy Compliance</span>
            <ShieldCheck className="w-4 h-4 text-indigo-400" />
          </div>
          <p className="text-2xl font-bold text-indigo-300 mt-1 font-mono">
            {cargomem.policy_compliance_pct}%
          </p>
          <p className="text-[11px] text-slate-400 mt-0.5">
            Across {report.dataset_size} freight dispute cases
          </p>
        </div>

        <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-3.5">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Median Recall + KB Latency</span>
            <Clock className="w-4 h-4 text-amber-400" />
          </div>
          <p className="text-2xl font-bold text-amber-300 mt-1 font-mono">
            {cargomem.median_recall_latency_ms} ms
          </p>
          <p className="text-[11px] text-slate-400 mt-0.5">
            Recovered ${cargomem.total_recovered_usd.toLocaleString()}
          </p>
        </div>
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-4">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-300 mb-3">
            Accuracy & Error Reduction Across 20 Claims
          </h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="name" stroke="#94a3b8" fontSize={11} />
                <YAxis stroke="#94a3b8" fontSize={11} domain={[0, 100]} />
                <Tooltip
                  contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155', fontSize: 12 }}
                />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="Approval Rate %" fill="#10b981" radius={[4, 4, 0, 0]} />
                <Bar dataKey="Policy Compliance %" fill="#06b6d4" radius={[4, 4, 0, 0]} />
                <Bar dataKey="Repeat-Mistake Rate %" fill="#f43f5e" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-4">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-300 mb-3">
            Recovered Value ($k) & Recall Latency (ms)
          </h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={latencyData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="name" stroke="#94a3b8" fontSize={11} />
                <YAxis stroke="#94a3b8" fontSize={11} />
                <Tooltip
                  contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155', fontSize: 12 }}
                />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="Recovered ($k)" fill="#6366f1" radius={[4, 4, 0, 0]} />
                <Bar dataKey="Median Recall Latency (ms)" fill="#f59e0b" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Mode Comparison Table */}
      <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-4">
        <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-300 mb-3">
          Architecture Ablation Summary ({report.dataset_size} Claim Cases)
        </h3>
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead>
              <tr className="border-b border-slate-800 text-slate-400">
                <th className="py-2 pr-4">Architecture</th>
                <th className="py-2 px-3">Approval Rate</th>
                <th className="py-2 px-3">Repeat Mistakes</th>
                <th className="py-2 px-3">Policy Compliance</th>
                <th className="py-2 px-3">Median Recall Latency</th>
                <th className="py-2 pl-3 text-right">Recovered USD</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {report.modes.map((m) => (
                <tr key={m.mode} className="text-slate-200">
                  <td className="py-2.5 pr-4 font-semibold flex items-center gap-1.5">
                    <CheckCircle2 className="w-3.5 h-3.5 text-cyan-400" />
                    {m.mode}
                  </td>
                  <td className="py-2.5 px-3 font-mono text-emerald-400">{m.approval_rate_pct}%</td>
                  <td className="py-2.5 px-3 font-mono text-rose-400">{m.repeat_mistake_rate_pct}%</td>
                  <td className="py-2.5 px-3 font-mono text-cyan-300">{m.policy_compliance_pct}%</td>
                  <td className="py-2.5 px-3 font-mono">{m.median_recall_latency_ms} ms</td>
                  <td className="py-2.5 pl-3 font-mono text-right font-semibold">
                    ${m.total_recovered_usd.toLocaleString()}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
