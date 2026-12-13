import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  ArrowUpRight,
  CheckCircle2,
  Clock,
  Cpu,
  Database,
  RefreshCw,
  ShieldAlert,
  TrendingUp,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  LabelList,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api } from '../api';
import StatusBadge from '../components/StatusBadge';
import { SkeletonGrid, SteelSelect } from '../components/UI';

const GLASS_TOOLTIP = {
  backgroundColor: 'rgba(18, 18, 22, 0.94)',
  border: '1px solid rgba(255, 255, 255, 0.14)',
  borderRadius: '10px',
  color: '#F5F5F7',
  fontSize: '12.5px',
  boxShadow: '0 12px 32px rgba(0, 0, 0, 0.5)',
};

function formatUtcTimestamp(iso) {
  if (!iso) return 'Not Recorded';
  const clean = iso.replace('T', ' ').replace('Z', '');
  return `${clean} UTC`;
}

export default function OverviewPage({
  onNavigate,
  apiConfig,
  displayMode = 'auto',
  onDisplayModeChange,
  onStateChange,
}) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const load = async (modeOverride = displayMode) => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.dashboardOverview(modeOverride);
      setData(res);
      if (onStateChange) onStateChange();
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load(displayMode);
  }, [displayMode]);

  if (loading) {
    return (
      <div className="space-y-6">
        <div className="h-16 glass-panel animate-pulse" />
        <SkeletonGrid count={6} />
      </div>
    );
  }

  if (error) {
    return (
      <div className="glass-panel p-6 border-[#EF4444]/40 bg-[#EF4444]/10 space-y-3 text-[14px]">
        <div className="font-display font-semibold text-[#EF4444]">Unable to load Overview Dashboard</div>
        <div className="text-[#F5F5F7]/90 text-[13px]">{error}</div>
        <button
          onClick={() => load()}
          className="px-4 py-2 rounded-lg bg-[#1C1C20] border border-white/10 text-[13px] text-[#F5F5F7] hover:border-[#FFB020]/50"
        >
          Retry
        </button>
      </div>
    );
  }

  const m = data.metrics;
  const isBaseline = data.active_mode === 'deterministic_non_ai';
  const isAi = data.active_mode === 'gemini_api';
  const aiVal = data.latest_ai_validation;
  const baseVal = data.latest_baseline_validation;

  const totalStmts = (m.approved_statements || 0) + (m.pending_statements || 0);
  const stmtPct = totalStmts > 0 ? Math.round(((m.approved_statements || 0) / totalStmts) * 100) : 0;
  const recentRows = data.recent_incidents || [];

  const chartData = (data.hazard_counts || []).slice(0, 8).map((h) => ({
    ...h,
    display_name: h.is_ambiguous ? `${h.hazard} (Ambiguous)` : h.hazard,
  }));
  const maxChartVal = Math.max(10, ...chartData.map((d) => Number(d.total_occurrences || 0)));
  const xAxisDomain = [0, Math.ceil(maxChartVal * 1.15)];

  const cards = [
    {
      label: 'Total Synthetic Incidents',
      value: m.total_incidents,
      sub: m.needs_reprocessing > 0 ? `${m.needs_reprocessing} edited • reprocessing needed` : 'Stored in isolated SQLite dataset',
      icon: Database,
      accent: 'text-[#FFB020]',
    },
    {
      label: 'Processed Incidents',
      value: m.processed_incidents,
      sub: `${m.total_incidents ? Math.round((m.processed_incidents / m.total_incidents) * 100) : 0}% dataset coverage processed`,
      icon: TrendingUp,
      accent: 'text-[#FFB020]',
    },
    {
      label: 'Recurring Reported Hazards',
      value: m.recurring_hazards_count,
      sub: `${m.recurring_ambiguous_count} recurring ambiguous obs. separated`,
      icon: AlertTriangle,
      accent: 'text-[#FFB020]',
    },
    {
      label: 'Pending Supervisor Reviews',
      value: m.pending_reviews,
      sub: `${m.pending_statements} safety claims awaiting sign-off`,
      icon: Clock,
      accent: 'text-[#D97706]',
    },
    {
      label: 'Supervisor-Verified Reports',
      value: m.verified_reports,
      sub: `${m.approved_statements} of ${totalStmts} claims verified (${stmtPct}%)`,
      icon: CheckCircle2,
      accent: m.verified_reports > 0 ? 'text-[#22C55E]' : 'text-[#A1A1AA]',
    },
    {
      label: 'Validation Accuracy (35 Cases)',
      value: isAi ? (aiVal ? `${aiVal.strict_accuracy_pct}%` : 'Not Run') : baseVal ? `${baseVal.strict_accuracy_pct}%` : 'Not Run',
      sub: isAi
        ? aiVal
          ? `${aiVal.model_name}: ${aiVal.correct}/${aiVal.total_cases} strict • Raw ${aiVal.raw_ai_strict_accuracy_pct ?? '—'}%`
          : baseVal
          ? `Live AI Eval: Not Run • Recorded Baseline: ${baseVal.strict_accuracy_pct}%`
          : 'Live AI Eval: Not Run'
        : baseVal
        ? `Recorded Non-AI Baseline (${baseVal.correct}/${baseVal.total_cases}) • Live AI: ${aiVal ? `${aiVal.strict_accuracy_pct}%` : 'Not Run'}`
        : 'Execute held-out validation in Evaluation',
      icon: ShieldAlert,
      accent: aiVal ? 'text-[#22C55E]' : 'text-[#FFD580]',
    },
  ];

  const modeOptions = [
    { value: 'auto', shortLabel: 'Display: Auto (Stored)', label: 'Auto — Display stored Live AI if present, else Baseline' },
  ];
  if (data.available_modes?.gemini_api) {
    modeOptions.push({ value: 'gemini_api', shortLabel: 'Display: Live Gemini AI', label: 'Live Gemini AI stored results' });
  }
  if (data.available_modes?.deterministic_non_ai) {
    modeOptions.push({ value: 'deterministic_non_ai', shortLabel: 'Display: Non-AI Baseline', label: 'Deterministic Non-AI Baseline stored results' });
  }

  return (
    <div className="space-y-5">
      <div className="space-y-1">
        <h2 className="font-display text-[24px] sm:text-[28px] font-semibold tracking-tight text-[#F4F4F5]">
          Plant Intelligence Overview
        </h2>
        <p className="text-[13.5px] sm:text-[14px] text-[#A1A1AA]">
          Summarises the synthetic Jamshedpur manufacturing near-miss dataset, cross-shift hazard counts, and mandatory supervisor review progress.
        </p>
      </div>

      {/* Compact Glass Processing-Status Banner */}
      <div className="glass-amber px-4 py-3 sm:px-5 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3 min-w-0">
          <div className="p-2 rounded-xl bg-[#FFB020]/15 border border-[#FFB020]/35 text-[#FFB020] shrink-0">
            <Cpu className="w-4 h-4" />
          </div>
          <div className="space-y-0.5 min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-[12.5px] font-medium text-[#A1A1AA]">Stored Results Engine:</span>
              <StatusBadge
                label={data.engine_label}
                variant={isAi ? 'gemini_api' : isBaseline ? 'deterministic_non_ai' : 'Pending'}
              />
              {data.last_run && (
                <span className="text-[12px] text-[#A1A1AA] font-mono">
                  • {data.last_run.model_used} • {isBaseline ? 'Non-AI Rules' : data.last_run.prompt_id} • {formatUtcTimestamp(data.last_run.processed_at)}
                </span>
              )}
            </div>
            {!data.last_run ? (
              <div className="text-[12px] text-[#A1A1AA]">
                No pipeline processing executed yet for the selected engine. Use AI Prompt Pipeline to process records.
              </div>
            ) : !aiVal ? (
              <div className="text-[11.5px] text-[#A1A1AA]">
                {apiConfig?.configured
                  ? `API configured (${apiConfig.fast_model} / ${apiConfig.reasoning_model}) • ${
                      isAi
                        ? `Live AI coverage: ${m.processed_incidents}/${m.total_incidents} incidents${
                            m.processed_incidents < m.total_incidents ? ' (Partial)' : ''
                          }`
                        : data.available_modes?.gemini_api
                        ? 'Live AI results stored (switch view to Live AI)'
                        : 'Official Live AI batch: Not Run'
                    } • 35-case live AI evaluation: Not Run`
                  : 'Gemini API not configured: live AI batch processing awaits GEMINI_API_KEY setup.'}
              </div>
            ) : null}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 shrink-0">
          {modeOptions.length > 1 && onDisplayModeChange && (
            <SteelSelect value={displayMode} onChange={onDisplayModeChange} options={modeOptions} className="w-52" />
          )}
          <button
            type="button"
            onClick={() => onNavigate('pipeline')}
            className="h-[38px] px-4 rounded-lg bg-[#FFB020] text-[#09090B] text-[13px] font-semibold hover:bg-[#FFD580] transition-colors"
          >
            Open AI Pipeline
          </button>
          <button
            type="button"
            onClick={() => load()}
            className="h-[38px] px-3.5 rounded-lg border border-white/10 bg-[#111114] text-[13px] text-[#F4F4F5] hover:border-[#FFB020]/40 flex items-center gap-1.5 transition-colors"
          >
            <RefreshCw className="w-3.5 h-3.5" /> Refresh
          </button>
        </div>
      </div>

      {/* Six Equal-Dimension Metric Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4 items-stretch">
        {cards.map((c) => {
          const Icon = c.icon;
          return (
            <div key={c.label} className="glass-card-interactive p-5 flex flex-col justify-between min-h-[142px] h-full">
              <div className="flex items-center justify-between gap-2 min-h-[28px]">
                <span className="text-[13px] font-medium text-[#A1A1AA]">{c.label}</span>
                <div className="p-1.5 rounded-lg bg-white/[0.04] border border-white/10 shrink-0">
                  <Icon className={`w-4 h-4 ${c.accent}`} />
                </div>
              </div>
              <div className="font-display text-[32px] leading-none font-bold tracking-tight text-[#F4F4F5] tabular-nums my-2">
                {c.value}
              </div>
              <div className="text-[12px] text-[#A1A1AA] leading-snug min-h-[34px] flex items-end">{c.sub}</div>
            </div>
          );
        })}
      </div>

      {/* Concise Supervisor Review Progress Bar (Recorded Counts Only) */}
      <div className="glass-panel p-4 flex flex-wrap items-center justify-between gap-4">
        <div className="flex-1 min-w-[240px] space-y-1.5">
          <div className="flex items-center justify-between text-[12.5px]">
            <span className="font-medium text-[#F4F4F5]">
              Supervisor Verification Progress ({m.approved_statements} of {totalStmts} safety statements verified)
            </span>
            <span className={`font-mono tabular-nums ${stmtPct > 0 ? 'text-[#22C55E]' : 'text-[#A1A1AA]'}`}>{stmtPct}%</span>
          </div>
          <div className="w-full h-2 rounded-full bg-white/10 overflow-hidden">
            <div
              className={`h-full transition-all duration-300 ${
                stmtPct === 100
                  ? 'bg-[#22C55E]'
                  : stmtPct > 0
                  ? 'bg-gradient-to-r from-[#D97706] to-[#FFB020]'
                  : 'bg-white/20'
              }`}
              style={{ width: `${stmtPct}%` }}
            />
          </div>
        </div>
        <button
          type="button"
          onClick={() => onNavigate('review')}
          className="h-[36px] px-3.5 rounded-lg border border-[#FFB020]/40 bg-[#FFB020]/10 text-[#FFD580] text-[12.5px] font-medium hover:bg-[#FFB020]/20 shrink-0"
        >
          Open Supervisor Review →
        </button>
      </div>

      {/* Equal-Height Aligned Horizontal Charts (identical plot dimensions, domains, and footers) */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6 items-stretch">
        <div className="glass-panel p-5 sm:p-6 flex flex-col h-full">
          <div className="min-h-[54px] mb-3">
            <h3 className="font-display text-[17px] sm:text-[18px] font-semibold text-[#F4F4F5]">
              Observed Hazards & Observations (Top 8 by Frequency)
            </h3>
            <p className="text-[12.5px] text-[#A1A1AA] mt-0.5">
              Reported hazards and ambiguous observations sorted descending by total occurrences
            </p>
          </div>

          {chartData.length === 0 ? (
            <div className="h-[300px] flex flex-col items-center justify-center text-[13px] text-[#A1A1AA] border border-dashed border-white/10 rounded-xl">
              <p>No processed records yet.</p>
              <button onClick={() => onNavigate('pipeline')} className="mt-2 text-[#FFB020] underline">
                Execute the 4-stage pipeline to populate analytics
              </button>
            </div>
          ) : (
            <div className="h-[300px] w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData} layout="vertical" margin={{ top: 6, right: 36, left: 4, bottom: 6 }}>
                  <defs>
                    <linearGradient id="amberGrad" x1="0" y1="0" x2="1" y2="0">
                      <stop offset="0%" stopColor="#D97706" />
                      <stop offset="100%" stopColor="#FFB020" />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" horizontal={false} />
                  <XAxis type="number" height={26} domain={xAxisDomain} stroke="#A1A1AA" fontSize={12} allowDecimals={false} />
                  <YAxis
                    type="category"
                    dataKey="display_name"
                    width={205}
                    interval={0}
                    tick={{ fill: '#E4E4E7', fontSize: 12 }}
                    axisLine={{ stroke: 'rgba(255,255,255,0.1)' }}
                  />
                  <Tooltip contentStyle={GLASS_TOOLTIP} cursor={{ fill: 'rgba(255, 176, 32, 0.08)' }} />
                  <Bar dataKey="total_occurrences" name="Incidents" fill="url(#amberGrad)" radius={[0, 6, 6, 0]} barSize={20}>
                    <LabelList dataKey="total_occurrences" position="right" fill="#F4F4F5" fontSize={12} />
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}

          <div className="pt-3 mt-auto min-h-[38px] border-t border-white/10 flex items-center justify-between gap-2 text-[12px]">
            <span className="text-[#A1A1AA]">Ambiguous items are separated from confirmed hazards in Analytics.</span>
            <button
              type="button"
              onClick={() => onNavigate('analytics')}
              className="text-[#FFB020] hover:text-[#FFD580] flex items-center gap-1 font-medium shrink-0"
            >
              Full Analytics <ArrowUpRight className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>

        <div className="glass-panel p-5 sm:p-6 flex flex-col h-full">
          <div className="min-h-[54px] mb-3">
            <h3 className="font-display text-[17px] sm:text-[18px] font-semibold text-[#F4F4F5]">
              Shift Distribution (Top 8 by Frequency)
            </h3>
            <p className="text-[12.5px] text-[#A1A1AA] mt-0.5">
              Breakdown across Morning, Evening, Night, and Unknown production shifts
            </p>
          </div>

          {chartData.length === 0 ? (
            <div className="h-[300px] flex flex-col items-center justify-center text-[13px] text-[#A1A1AA] border border-dashed border-white/10 rounded-xl p-4 gap-2 text-center">
              <div>
                Raw Dataset Shift Counts ({m.total_incidents} loaded):{' '}
                {Object.entries(data.shift_distribution || {})
                  .map(([k, v]) => `${k}: ${v}`)
                  .join(' • ') || 'None'}
              </div>
              <div>Run the 4-stage pipeline to inspect shift comparisons.</div>
            </div>
          ) : (
            <div className="h-[300px] w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData} layout="vertical" margin={{ top: 6, right: 36, left: 4, bottom: 6 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" horizontal={false} />
                  <XAxis type="number" height={26} domain={xAxisDomain} stroke="#A1A1AA" fontSize={12} allowDecimals={false} />
                  <YAxis
                    type="category"
                    dataKey="display_name"
                    width={205}
                    interval={0}
                    tick={{ fill: '#E4E4E7', fontSize: 12 }}
                    axisLine={{ stroke: 'rgba(255,255,255,0.1)' }}
                  />
                  <Tooltip contentStyle={GLASS_TOOLTIP} cursor={{ fill: 'rgba(255, 176, 32, 0.08)' }} />
                  <Bar dataKey="morning" name="Morning" stackId="s" fill="#FFB020" barSize={20} />
                  <Bar dataKey="evening" name="Evening" stackId="s" fill="#D97706" barSize={20} />
                  <Bar dataKey="night" name="Night" stackId="s" fill="#60A5FA" barSize={20} />
                  <Bar dataKey="unknown_shift" name="Unknown" stackId="s" fill="#71717A" radius={[0, 5, 5, 0]} barSize={20} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}

          <div className="pt-3 mt-auto min-h-[38px] border-t border-white/10 flex flex-wrap items-center justify-between gap-3 text-[12px] text-[#A1A1AA]">
            <div className="flex flex-wrap items-center gap-3.5">
              <span className="inline-flex items-center gap-1.5"><span className="w-2.5 h-2.5 rounded-sm bg-[#FFB020]" /> Morning</span>
              <span className="inline-flex items-center gap-1.5"><span className="w-2.5 h-2.5 rounded-sm bg-[#D97706]" /> Evening</span>
              <span className="inline-flex items-center gap-1.5"><span className="w-2.5 h-2.5 rounded-sm bg-[#60A5FA]" /> Night</span>
              <span className="inline-flex items-center gap-1.5"><span className="w-2.5 h-2.5 rounded-sm bg-[#71717A]" /> Unknown</span>
            </div>
            <span className="text-[11.5px] text-[#A1A1AA]">Unknown shifts excluded from shift recurrence</span>
          </div>
        </div>
      </div>

      {/* Equal-Height Lower Dashboard Layout */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-stretch">
        <div className="lg:col-span-4 glass-panel p-5 sm:p-6 flex flex-col justify-between h-full">
          <div>
            <h3 className="font-display text-[17px] sm:text-[18px] font-semibold text-[#F4F4F5]">
              {isBaseline ? 'Baseline Processing & Verification' : 'AI Quality & Verification'}
            </h3>
            <p className="text-[12px] text-[#A1A1AA] mt-1 leading-relaxed">
              Zero automated quotation flags does not imply zero factual omissions in ground-truth evaluation.
            </p>
          </div>

          <div className="flex-1 flex flex-col justify-evenly py-2 text-[13px]">
            <div className="flex justify-between items-center py-2.5 border-b border-white/10">
              <span className="text-[#A1A1AA]">JSON Schema Compliance</span>
              <span className="font-mono font-semibold text-[#F4F4F5]">
                {m.schema_compliance_pct !== null ? `${m.schema_compliance_pct}%` : 'Not Run'}
              </span>
            </div>
            <div className="flex justify-between items-center py-2.5 border-b border-white/10">
              <span className="text-[#A1A1AA]">Evidence Quotation Match</span>
              <span className="font-mono font-semibold text-[#F4F4F5]">
                {m.evidence_quotation_match_pct !== null ? `${m.evidence_quotation_match_pct}%` : 'Not Run'}
              </span>
            </div>
            <div className="flex justify-between items-center py-2.5 border-b border-white/10">
              <span className="text-[#A1A1AA]">Automated Factual Flags</span>
              <span className={`font-mono font-semibold ${m.fact_flagged_count > 0 ? 'text-[#EF4444]' : 'text-[#F4F4F5]'}`}>
                {m.processed_incidents ? m.fact_flagged_count : 'Not Run'}
              </span>
            </div>
            <div className="flex justify-between items-center py-2.5 border-b border-white/10">
              <span className="text-[#A1A1AA]">Non-AI Baseline Validation</span>
              <span className="font-mono font-semibold text-[#FFD580]">
                {baseVal ? `${baseVal.strict_accuracy_pct}% (${baseVal.correct}/${baseVal.total_cases})` : 'Not Run'}
              </span>
            </div>
            <div className="flex justify-between items-center py-2.5 border-b border-white/10">
              <span className="text-[#A1A1AA]">Supervisor Verified Reports</span>
              <span className={`font-mono font-semibold ${m.verified_reports > 0 ? 'text-[#22C55E]' : 'text-[#A1A1AA]'}`}>
                {m.total_reports ? `${m.verified_reports} / ${m.total_reports}` : '0'}
              </span>
            </div>
            <div className="flex justify-between items-center py-2">
              <span className="text-[#A1A1AA]">Live Gemini Validation ({aiVal?.prompt_id || 'extraction_v3'})</span>
              <span className="font-mono font-semibold text-[#F4F4F5]">
                {aiVal ? `${aiVal.strict_accuracy_pct}% (${aiVal.correct}/${aiVal.total_cases} • ${aiVal.acceptable_accuracy_pct}% acceptable)` : 'Not Run'}
              </span>
            </div>
          </div>

          <div className="pt-3 border-t border-white/10 text-[12px] text-[#A1A1AA] flex items-center justify-between min-h-[34px]">
            <span>Evaluation Set: v1.0-original</span>
            <button
              type="button"
              onClick={() => onNavigate('evaluation')}
              className="text-[#FFB020] hover:text-[#FFD580] font-medium"
            >
              Audit Details →
            </button>
          </div>
        </div>

        <div className="lg:col-span-8 glass-table-wrap p-5 sm:p-6 flex flex-col justify-between h-full">
          <div>
            <div className="flex items-center justify-between mb-3.5">
              <h3 className="font-display text-[17px] sm:text-[18px] font-semibold text-[#F4F4F5]">
                Incident Records Snapshot (Ordered by ID)
              </h3>
              <button
                type="button"
                onClick={() => onNavigate('incidents')}
                className="text-[13px] text-[#FFB020] hover:text-[#FFD580] flex items-center gap-1"
              >
                View all {m.total_incidents} <ArrowUpRight className="w-3.5 h-3.5" />
              </button>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-[13.5px]">
                <thead>
                  <tr className="border-b border-white/10 text-[#A1A1AA] text-[12px]">
                    <th className="py-2.5 pr-4 font-medium">ID</th>
                    <th className="py-2.5 pr-4 font-medium">Shift</th>
                    <th className="py-2.5 pr-4 font-medium">Location</th>
                    <th className="py-2.5 pr-4 font-medium">Observed Hazard</th>
                    <th className="py-2.5 font-medium">Report Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/[0.06]">
                  {recentRows.map((row) => (
                    <tr key={row.incident_id} className="hover:bg-white/[0.03] transition-colors">
                      <td className="py-2.5 pr-4 font-mono text-[13px] text-[#FFB020] whitespace-nowrap">{row.incident_id}</td>
                      <td className="py-2.5 pr-4 whitespace-nowrap">
                        {row.shift || <span className="text-[#71717A]">Not provided</span>}
                      </td>
                      <td className="py-2.5 pr-4 text-[#A1A1AA]">{row.location || 'Not provided'}</td>
                      <td className="py-2.5 pr-4 text-[#F4F4F5]">
                        {row.observed_hazard || <span className="text-[#71717A]">Unprocessed</span>}
                      </td>
                      <td className="py-2.5">
                        {row.needs_reprocessing ? (
                          <StatusBadge label="Reprocess Required" variant="Rejected" />
                        ) : row.report_status ? (
                          <StatusBadge label={row.report_status} />
                        ) : (
                          <span className="text-[#71717A]">Not generated</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
          <div className="pt-3 mt-4 border-t border-white/10 text-[12px] text-[#A1A1AA] flex items-center justify-between min-h-[34px]">
            <span>
              Showing {recentRows.length} of {m.total_incidents} synthetic incidents (ordered ascending by Incident ID)
            </span>
            <button
              type="button"
              onClick={() => onNavigate('reports')}
              className="text-[#FFB020] hover:text-[#FFD580] font-medium"
            >
              Inspect Reports →
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
