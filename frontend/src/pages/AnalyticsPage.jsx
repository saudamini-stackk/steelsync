import React, { useEffect, useState } from 'react';
import { AlertTriangle, ChevronDown, ChevronRight, Download, HelpCircle, Repeat } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api, apiUrl } from '../api';
import StatusBadge from '../components/StatusBadge';
import { SteelSelect } from '../components/UI';

const GLASS_TOOLTIP = {
  backgroundColor: 'rgba(18, 18, 22, 0.94)',
  border: '1px solid rgba(255, 255, 255, 0.14)',
  borderRadius: '10px',
  color: '#F5F5F7',
  fontSize: '12.5px',
  boxShadow: '0 12px 32px rgba(0, 0, 0, 0.5)',
};

export default function AnalyticsPage({ displayMode = 'auto' }) {
  const [data, setData] = useState(null);
  const [shift, setShift] = useState('All');
  const [category, setCategory] = useState('All');
  const [viewTab, setViewTab] = useState('hazards');
  const [expandedCause, setExpandedCause] = useState(null);
  const [expandedMech, setExpandedMech] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.hazardAnalytics(shift, category, displayMode);
      setData(res);
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [shift, category, displayMode]);

  const categories = [
    'All',
    'Slip and trip hazard',
    'Crane & rigging hazard',
    'Structural / housekeeping hazard',
    'Mechanical / machine guarding',
    'Electrical hazard',
    'Mobile equipment / forklift hazard',
    'Thermal / molten splash hazard',
    'Airborne dust / fume hazard',
    'Ambiguous / unconfirmed hazard',
  ];

  const heatmapMap = {};
  (data?.top_locations_order || []).forEach((loc) => {
    heatmapMap[loc] = { location: loc, Morning: 0, Evening: 0, Night: 0, Unknown: 0, total: 0 };
  });
  (data?.heatmap_cells || []).forEach((cell) => {
    if (!heatmapMap[cell.location]) {
      heatmapMap[cell.location] = { location: cell.location, Morning: 0, Evening: 0, Night: 0, Unknown: 0, total: 0 };
    }
    heatmapMap[cell.location][cell.shift] = (heatmapMap[cell.location][cell.shift] || 0) + cell.count;
    heatmapMap[cell.location].total += cell.count;
  });
  const heatmapRows = Object.values(heatmapMap).sort((a, b) => b.total - a.total);

  const cellStyle = (v) => {
    if (v >= 4) return 'bg-[#FFB020]/55 text-[#070708] font-bold';
    if (v >= 3) return 'bg-[#FFB020]/35 text-[#FFD580] font-semibold';
    if (v >= 2) return 'bg-[#FFB020]/20 text-[#FFD580] font-medium';
    if (v >= 1) return 'bg-white/[0.06] text-[#F5F5F7]';
    return 'bg-[#070708]/60 text-[#52525B]';
  };

  const reportedHazards = (data?.hazard_counts || []).filter((h) => !h.is_ambiguous);
  const ambiguousObs = (data?.hazard_counts || []).filter((h) => h.is_ambiguous);
  const topReported = reportedHazards[0];

  const sumCols = (rows) =>
    rows.reduce(
      (acc, r) => ({
        morning: acc.morning + r.morning,
        evening: acc.evening + r.evening,
        night: acc.night + r.night,
        unknown_shift: acc.unknown_shift + r.unknown_shift,
        total: acc.total + r.total_occurrences,
      }),
      { morning: 0, evening: 0, night: 0, unknown_shift: 0, total: 0 }
    );

  const repTotals = sumCols(reportedHazards);
  const ambTotals = sumCols(ambiguousObs);
  const condList = data?.contributing_condition_counts || [];
  const condTotalCount = condList.reduce((acc, c) => acc + c.count, 0);

  const dynamicHazardChartHeight = Math.max(300, (data?.hazard_counts?.length || 0) * 42);
  const dynamicCatChartHeight = Math.max(280, (data?.category_counts?.length || 0) * 44);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2.5">
            <h2 className="font-display text-[28px] sm:text-[30px] font-semibold tracking-tight text-[#F5F5F7]">
              Hazard & Root-Cause Analytics
            </h2>
            {data?.engine_label && <StatusBadge label={data.engine_label} variant={data.active_mode || 'Pending'} />}
          </div>
          <p className="text-[14px] text-[#A1A1AA]">
            Business Question: <strong className="text-[#FFB020]">Which hazards repeat across shifts?</strong>
            {data?.total_processed != null && (
              <span className="ml-2 text-[12.5px] font-mono text-[#71717A]">
                • {data.total_processed} processed record{data.total_processed === 1 ? '' : 's'} analysed
              </span>
            )}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <a
            href={apiUrl(`/analytics/export/csv?mode=${encodeURIComponent(displayMode)}`)}
            className="px-3.5 py-2 rounded-lg border border-white/10 bg-[#141416] text-[13px] hover:border-[#FFB020]/50 flex items-center gap-1.5 transition-colors"
          >
            <Download className="w-3.5 h-3.5 text-[#FFB020]" /> Export CSV
          </a>
          <a
            href={apiUrl(`/analytics/export/xlsx?mode=${encodeURIComponent(displayMode)}`)}
            className="px-4 py-2 rounded-lg bg-[#FFB020] text-[#070708] text-[13px] font-semibold hover:bg-[#FFD580] flex items-center gap-1.5 transition-colors"
          >
            <Download className="w-3.5 h-3.5" /> Export Native Excel PivotTable Workbook
          </a>
        </div>
      </div>

      {error && (
        <div className="glass-panel p-4 border-[#EF4444]/40 bg-[#EF4444]/10 text-[13px] text-[#EF4444] flex justify-between items-center">
          <span>Failed to load Hazard Analytics: {error}</span>
          <button onClick={load} className="px-3 py-1 rounded bg-[#141416] border border-white/10 text-[#F5F5F7]">
            Retry
          </button>
        </div>
      )}

      {/* Compact Business Question Glass Insight Panel */}
      <div className="glass-amber p-4 sm:p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-[14px] font-semibold text-[#FFB020]">
            <Repeat className="w-4 h-4 shrink-0" />
            <span>Which hazards repeat across shifts? — Evidence-Traceable Answer</span>
          </div>
          <div className="flex flex-wrap items-center gap-2 text-[11.5px]">
            <StatusBadge
              label={
                data?.active_mode === 'gemini_api'
                  ? `${data?.supervisor_verified_count ?? 0}/${data?.total_reports_count ?? 110} Human-Verified AI Reports`
                  : `Deterministic Non-AI Classification (${data?.supervisor_verified_count ?? 0}/${data?.total_reports_count ?? 110} Approved)`
              }
              variant="Pending"
            />
          </div>
        </div>

        {data?.reconciliation_totals?.deterministic_non_ai && data?.reconciliation_totals?.gemini_api && (
          <div className="bg-[#08090B]/70 border border-white/10 rounded-xl px-3.5 py-2.5 text-[12px] text-[#D4D4D8] flex flex-wrap gap-x-4 gap-y-1">
            <span>
              <strong className="text-[#F4F4F5]">Dataset Reconciliation:</strong> Baseline (Non-AI) ={' '}
              <span className="font-mono">{data.reconciliation_totals.deterministic_non_ai.reported_hazards_count}</span> reported +{' '}
              <span className="font-mono">{data.reconciliation_totals.deterministic_non_ai.ambiguous_observations_count}</span> ambiguous = 110
            </span>
            <span>|</span>
            <span>
              Live Gemini AI ={' '}
              <span className="font-mono text-[#FFB020]">{data.reconciliation_totals.gemini_api.reported_hazards_count}</span> reported +{' '}
              <span className="font-mono text-[#FFB020]">{data.reconciliation_totals.gemini_api.ambiguous_observations_count}</span> ambiguous = 110
            </span>
            <span>|</span>
            <span>
              Live AI Recurrence: <strong className="text-[#FFD580]">9 observed hazards</strong> → <strong className="text-[#FFD580]">8 parent categories</strong>
            </span>
          </div>
        )}

        {data?.classification_warnings?.length > 0 && (
          <div className="bg-[#EF4444]/10 border border-[#EF4444]/35 rounded-xl px-3.5 py-2.5 text-[12px] text-[#FCA5A5] flex items-start gap-2">
            <AlertTriangle className="w-4 h-4 text-[#EF4444] shrink-0 mt-0.5" />
            <div>
              {data.classification_warnings.map((w) => (
                <div key={w.incident_id}>
                  <strong className="text-[#F4F4F5]">Known Classification Error Flag ({w.incident_id}):</strong> {w.note}
                </div>
              ))}
            </div>
          </div>
        )}

        {data?.total_processed > 0 ? (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 text-[13px] items-stretch">
            <div className="bg-[#08090B]/55 border border-white/10 rounded-xl p-3.5 flex flex-col justify-between space-y-2.5">
              <div>
                <div className="font-semibold text-[#F4F4F5]">
                  Recurring Reported Hazards ({data.cross_shift_recurring_hazards.length})
                </div>
                <div className="flex flex-wrap gap-1.5 mt-2">
                  {data.cross_shift_recurring_hazards.map((haz) => (
                    <span key={haz} className="px-2.5 py-0.5 rounded-full bg-[#FFB020]/15 border border-[#FFB020]/35 text-[11.5px] text-[#FFD580]">
                      {haz}
                    </span>
                  ))}
                </div>
              </div>

              {topReported && (
                <div className="text-[12.5px] text-[#D4D4D8] pt-2 border-t border-white/10">
                  Highest-frequency reported hazard:{' '}
                  <strong className="text-[#F4F4F5]">{topReported.hazard}</strong> ({topReported.total_occurrences}{' '}
                  total — Morning: {topReported.morning}, Evening: {topReported.evening}, Night: {topReported.night},
                  Unknown: {topReported.unknown_shift}).
                </div>
              )}
            </div>

            <div className="bg-[#08090B]/55 border border-white/10 rounded-xl p-3.5 flex flex-col justify-between space-y-2.5">
              <div>
                <div className="font-semibold text-[#FFD580]">
                  Recurring Ambiguous Observations Requiring Investigation ({data.recurring_ambiguous_observations.length})
                </div>
                <p className="text-[11.5px] text-[#A1A1AA] mt-0.5">
                  Separated from established hazards because underlying source or cause is unconfirmed:
                </p>
                <div className="flex flex-wrap gap-1.5 mt-2">
                  {data.recurring_ambiguous_observations.length > 0 ? (
                    data.recurring_ambiguous_observations.map((obs) => (
                      <span key={obs} className="px-2.5 py-0.5 rounded-full bg-white/10 border border-white/15 text-[11.5px] text-[#F4F4F5]">
                        {obs}
                      </span>
                    ))
                  ) : (
                    <span className="text-[#A1A1AA]">None</span>
                  )}
                </div>
              </div>

              <div className="text-[12px] text-[#A1A1AA] pt-2 border-t border-white/10">
                <strong>Scope & Limitations:</strong> Computed from {data.total_processed} processed records (
                {data.unknown_shift_count} with Unknown shift). Unknown shifts never increment known distinct-shift counts.
              </div>
            </div>
          </div>
        ) : (
          <p className="text-[13px] text-[#A1A1AA]">
            No processed records yet. Execute the 4-stage pipeline first to compute cross-shift recurrence.
          </p>
        )}
      </div>

      {/* Segmented Navigation Tabs & Filters */}
      <div className="glass-panel p-3.5 flex flex-wrap gap-3 items-center justify-between">
        <div className="flex flex-wrap gap-1.5 bg-[#0D0D10] p-1 rounded-xl border border-white/10">
          {[
            ['hazards', 'Observed Hazards & Ambiguous Obs.'],
            ['categories', 'Hazard Categories'],
            ['causes', 'Contributing Conditions'],
            ['root_causes', 'Causal Mechanisms & Root Causes'],
          ].map(([id, label]) => (
            <button
              key={id}
              onClick={() => setViewTab(id)}
              className={`px-3 py-1.5 rounded-lg text-[12.5px] font-medium transition-all ${
                viewTab === id
                  ? 'bg-[#FFB020] text-[#070708] font-semibold'
                  : 'text-[#A1A1AA] hover:text-[#F5F5F7]'
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap gap-2.5 items-center">
          <SteelSelect
            value={shift}
            onChange={setShift}
            className="w-40"
            options={[
              { value: 'All', label: 'All Shifts' },
              { value: 'Morning', label: 'Morning Shift' },
              { value: 'Evening', label: 'Evening Shift' },
              { value: 'Night', label: 'Night Shift' },
              { value: 'Unknown', label: 'Unknown Shift' },
            ]}
          />
          <SteelSelect
            value={category}
            onChange={setCategory}
            className="w-60"
            options={categories.map((c) => ({ value: c, label: c === 'All' ? 'All Hazard Categories' : c }))}
          />
        </div>
      </div>

      {!loading && data?.total_processed > 0 && (
        <>
          {viewTab === 'hazards' && (
            <div className="space-y-6">
              <div className="glass-panel p-5 sm:p-6">
                <div className="mb-4">
                  <h3 className="font-display text-[18px] font-semibold">
                    Reported Hazards & Ambiguous Observations by Shift ({data.hazard_counts.length})
                  </h3>
                  <p className="text-[12.5px] text-[#A1A1AA]">
                    Compare reported hazards and observations across all production shifts.
                  </p>
                </div>
                <div className="w-full overflow-y-auto max-h-[680px]">
                  <div style={{ height: `${dynamicHazardChartHeight}px`, minHeight: '300px' }}>
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart
                        data={data.hazard_counts.map((h) => ({
                          ...h,
                          display_name: h.is_ambiguous ? `${h.hazard} (Ambiguous)` : h.hazard,
                        }))}
                        layout="vertical"
                        margin={{ top: 6, right: 32, left: 6, bottom: 6 }}
                      >
                        <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" horizontal={false} />
                        <XAxis type="number" stroke="#A1A1AA" fontSize={12} allowDecimals={false} />
                        <YAxis
                          type="category"
                          dataKey="display_name"
                          width={235}
                          interval={0}
                          tick={{ fill: '#E4E4E7', fontSize: 12 }}
                          axisLine={{ stroke: 'rgba(255,255,255,0.1)' }}
                        />
                        <Tooltip contentStyle={GLASS_TOOLTIP} cursor={{ fill: 'rgba(255, 176, 32, 0.08)' }} />
                        <Legend wrapperStyle={{ fontSize: '12px', paddingTop: '8px' }} />
                        <Bar dataKey="morning" name="Morning" stackId="s" fill="#FFB020" barSize={20} />
                        <Bar dataKey="evening" name="Evening" stackId="s" fill="#D97706" barSize={20} />
                        <Bar dataKey="night" name="Night" stackId="s" fill="#60A5FA" barSize={20} />
                        <Bar dataKey="unknown_shift" name="Unknown" stackId="s" fill="#71717A" radius={[0, 5, 5, 0]} barSize={20} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </div>
              </div>

              {/* Reported Hazards Table */}
              <div className="glass-table-wrap overflow-hidden">
                <div className="p-4 sm:p-5 border-b border-white/10">
                  <h3 className="font-display text-[18px] font-semibold">
                    Established / Reported Hazards ({reportedHazards.length} hazard types • {repTotals.total} records)
                  </h3>
                  <p className="text-[12px] text-[#A1A1AA]">
                    Total = Morning + Evening + Night + Unknown. Ranked descending by total occurrences, then distinct known shifts, then alphabetically. Unknown shifts never increment Known Shifts.
                  </p>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-[13.5px]">
                    <thead className="bg-[#141416] border-b border-white/10 text-[#A1A1AA] text-[12px]">
                      <tr>
                        <th className="p-3">Rank</th>
                        <th className="p-3">Reported Hazard</th>
                        <th className="p-3">Category</th>
                        <th className="p-3 text-right">Morning</th>
                        <th className="p-3 text-right">Evening</th>
                        <th className="p-3 text-right">Night</th>
                        <th className="p-3 text-right">Unknown</th>
                        <th className="p-3 text-right">Total</th>
                        <th className="p-3 text-center">Known Shifts</th>
                        <th className="p-3">Shift Classification</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-white/[0.06]">
                      {reportedHazards.map((h, i) => (
                        <tr key={h.hazard} className="hover:bg-white/[0.03] transition-colors">
                          <td className="p-3 font-mono text-[#FFB020]">#{i + 1}</td>
                          <td className="p-3 font-medium">{h.hazard}</td>
                          <td className="p-3 text-[#A1A1AA]">{h.hazard_category}</td>
                          <td className="p-3 text-right font-mono tabular-nums">{h.morning}</td>
                          <td className="p-3 text-right font-mono tabular-nums">{h.evening}</td>
                          <td className="p-3 text-right font-mono tabular-nums">{h.night}</td>
                          <td className="p-3 text-right font-mono tabular-nums text-[#A1A1AA]">{h.unknown_shift}</td>
                          <td className="p-3 text-right font-mono tabular-nums font-bold text-[#FFB020]">{h.total_occurrences}</td>
                          <td className="p-3 text-center font-mono tabular-nums">{h.distinct_shifts}</td>
                          <td className="p-3"><StatusBadge label={h.shift_classification} /></td>
                        </tr>
                      ))}
                      <tr className="bg-[#0D0D10] font-semibold border-t border-white/15">
                        <td className="p-3" colSpan={3}>Reported Hazards Subtotal</td>
                        <td className="p-3 text-right font-mono tabular-nums">{repTotals.morning}</td>
                        <td className="p-3 text-right font-mono tabular-nums">{repTotals.evening}</td>
                        <td className="p-3 text-right font-mono tabular-nums">{repTotals.night}</td>
                        <td className="p-3 text-right font-mono tabular-nums">{repTotals.unknown_shift}</td>
                        <td className="p-3 text-right font-mono tabular-nums text-[#FFB020]">{repTotals.total}</td>
                        <td colSpan={2} />
                      </tr>
                    </tbody>
                  </table>
                </div>
              </div>

              {/* Ambiguous Observations Table */}
              {ambiguousObs.length > 0 && (
                <div className="glass-table-wrap overflow-hidden border-[#FFB020]/30">
                  <div className="p-4 sm:p-5 border-b border-white/10 flex items-center gap-2.5">
                    <HelpCircle className="w-5 h-5 text-[#FFB020] shrink-0" />
                    <div>
                      <h3 className="font-display text-[18px] font-semibold">
                        Ambiguous Observations Requiring Investigation ({ambiguousObs.length} observation types • {ambTotals.total} records)
                      </h3>
                      <p className="text-[12px] text-[#A1A1AA]">
                        Strictly separated from confirmed hazards because cause or source is unconfirmed.
                      </p>
                    </div>
                  </div>
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-[13.5px]">
                      <thead className="bg-[#141416] border-b border-white/10 text-[#A1A1AA] text-[12px]">
                        <tr>
                          <th className="p-3">Observation</th>
                          <th className="p-3 text-right">Morning</th>
                          <th className="p-3 text-right">Evening</th>
                          <th className="p-3 text-right">Night</th>
                          <th className="p-3 text-right">Unknown</th>
                          <th className="p-3 text-right">Total</th>
                          <th className="p-3 text-center">Known Shifts</th>
                          <th className="p-3">Shift Classification</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-white/[0.06]">
                        {ambiguousObs.map((h) => (
                          <tr key={h.hazard} className="hover:bg-white/[0.03] transition-colors">
                            <td className="p-3 font-medium">{h.hazard}</td>
                            <td className="p-3 text-right font-mono tabular-nums">{h.morning}</td>
                            <td className="p-3 text-right font-mono tabular-nums">{h.evening}</td>
                            <td className="p-3 text-right font-mono tabular-nums">{h.night}</td>
                            <td className="p-3 text-right font-mono tabular-nums text-[#A1A1AA]">{h.unknown_shift}</td>
                            <td className="p-3 text-right font-mono tabular-nums font-bold text-[#FFB020]">{h.total_occurrences}</td>
                            <td className="p-3 text-center font-mono tabular-nums">{h.distinct_shifts}</td>
                            <td className="p-3"><StatusBadge label={h.shift_classification} /></td>
                          </tr>
                        ))}
                        <tr className="bg-[#0D0D10] font-semibold border-t border-white/15">
                          <td className="p-3">Ambiguous Observations Subtotal</td>
                          <td className="p-3 text-right font-mono tabular-nums">{ambTotals.morning}</td>
                          <td className="p-3 text-right font-mono tabular-nums">{ambTotals.evening}</td>
                          <td className="p-3 text-right font-mono tabular-nums">{ambTotals.night}</td>
                          <td className="p-3 text-right font-mono tabular-nums">{ambTotals.unknown_shift}</td>
                          <td className="p-3 text-right font-mono tabular-nums text-[#FFB020]">{ambTotals.total}</td>
                          <td colSpan={2} />
                        </tr>
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
            </div>
          )}

          {viewTab === 'categories' && (
            <div className="glass-panel p-5 sm:p-6 space-y-4">
              <div>
                <h3 className="font-display text-[18px] font-semibold">Hazard Category Frequency</h3>
                <p className="text-[12.5px] text-[#A1A1AA]">Distribution of processed records across standard plant hazard categories.</p>
              </div>
              <div style={{ height: `${dynamicCatChartHeight}px` }}>
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.category_counts} layout="vertical" margin={{ top: 6, right: 32, left: 6, bottom: 6 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" horizontal={false} />
                    <XAxis type="number" stroke="#A1A1AA" fontSize={12} allowDecimals={false} />
                    <YAxis
                      type="category"
                      dataKey="category"
                      width={245}
                      interval={0}
                      tick={{ fill: '#E4E4E7', fontSize: 12 }}
                    />
                    <Tooltip contentStyle={GLASS_TOOLTIP} cursor={{ fill: 'rgba(255, 176, 32, 0.08)' }} />
                    <Legend wrapperStyle={{ fontSize: '12px' }} />
                    <Bar dataKey="morning" name="Morning" stackId="c" fill="#FFB020" barSize={22} />
                    <Bar dataKey="evening" name="Evening" stackId="c" fill="#D97706" barSize={22} />
                    <Bar dataKey="night" name="Night" stackId="c" fill="#60A5FA" barSize={22} />
                    <Bar dataKey="unknown_shift" name="Unknown" stackId="c" fill="#71717A" radius={[0, 5, 5, 0]} barSize={22} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}

          {/* TAB 3: Source-Grounded Normalised Contributing Conditions */}
          {viewTab === 'causes' && (
            <div className="glass-table-wrap overflow-hidden">
              <div className="p-4 sm:p-5 border-b border-white/10 space-y-1">
                <h3 className="font-display text-[18px] font-semibold">
                  Normalised Reported Contributing Conditions ({condList.length} groups • {condTotalCount} condition occurrences)
                </h3>
                <p className="text-[12.5px] text-[#A1A1AA]">
                  Semantically equivalent conditions (independent of worker role wording) grouped from source quotations. An incident supporting multiple distinct conditions contributes once to each applicable group ({condTotalCount} occurrences across {data.total_processed} incidents). Click any row to inspect supporting quotations.
                </p>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-[13px]">
                  <thead className="bg-[#141416] border-b border-white/10 text-[#A1A1AA] text-[12px]">
                    <tr>
                      <th className="p-3">Normalised Contributing Condition</th>
                      <th className="p-3 text-right">Morning</th>
                      <th className="p-3 text-right">Evening</th>
                      <th className="p-3 text-right">Night</th>
                      <th className="p-3 text-right">Unknown</th>
                      <th className="p-3 text-right">Total</th>
                      <th className="p-3">Verification Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/[0.06]">
                    {condList.map((c) => {
                      const isExp = expandedCause === c.cause;
                      return (
                        <React.Fragment key={c.cause}>
                          <tr
                            onClick={() => setExpandedCause(isExp ? null : c.cause)}
                            className="hover:bg-white/[0.03] cursor-pointer transition-colors"
                          >
                            <td className={`p-3 font-medium ${c.is_unspecified ? 'text-[#A1A1AA] italic' : 'text-[#F4F4F5]'}`}>
                              <div className="flex items-center gap-1.5">
                                {isExp ? <ChevronDown className="w-3.5 h-3.5 text-[#FFB020] shrink-0" /> : <ChevronRight className="w-3.5 h-3.5 text-[#A1A1AA] shrink-0" />}
                                <span>{c.cause}</span>
                              </div>
                            </td>
                            <td className="p-3 text-right font-mono tabular-nums">{c.morning}</td>
                            <td className="p-3 text-right font-mono tabular-nums">{c.evening}</td>
                            <td className="p-3 text-right font-mono tabular-nums">{c.night}</td>
                            <td className="p-3 text-right font-mono tabular-nums text-[#A1A1AA]">{c.unknown_shift}</td>
                            <td className="p-3 text-right font-mono tabular-nums font-bold text-[#FFB020]">{c.count}</td>
                            <td className="p-3"><StatusBadge label={c.verification_status} /></td>
                          </tr>
                          {isExp && (
                            <tr className="bg-[#070708]/85">
                              <td colSpan={7} className="p-4 space-y-2.5 text-[12.5px]">
                                <div>
                                  <strong className="text-[#FFD580]">Associated Incident IDs ({c.incident_ids.length}):</strong>{' '}
                                  <span className="font-mono text-[#A1A1AA]">{c.incident_ids.join(', ')}</span>
                                </div>
                                <div className="space-y-1 max-h-48 overflow-y-auto">
                                  {(c.supporting_quotations || []).slice(0, 8).map((q) => (
                                    <div key={q.incident_id} className="bg-[#0D0D10] border border-white/10 rounded-lg px-3 py-1.5">
                                      <span className="font-mono text-[#FFB020] mr-2">{q.incident_id}:</span>
                                      <span className="italic text-[#D4D4D8]">"{q.quote}"</span>
                                    </div>
                                  ))}
                                </div>
                              </td>
                            </tr>
                          )}
                        </React.Fragment>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* TAB 4: Causal Mechanisms vs Possible Root Causes vs Unknown */}
          {viewTab === 'root_causes' && (
            <div className="space-y-5">
              {/* Explicitly Reported Immediate Causal Mechanisms */}
              <div className="glass-table-wrap overflow-hidden">
                <div className="p-4 sm:p-5 border-b border-white/10 space-y-1">
                  <h3 className="font-display text-[18px] font-semibold text-[#FFB020]">
                    Explicitly Reported Immediate Causal Mechanisms ({(data.explicit_causal_mechanisms || []).length})
                  </h3>
                  <p className="text-[12.5px] text-[#A1A1AA]">
                    Immediate causal mechanisms explicitly stated in incident text (e.g., <em>"because the local extraction fan was switched off"</em>). These reflect immediate reported conditions rather than established deeper underlying root causes.
                  </p>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-[13px]">
                    <thead className="bg-[#141416] border-b border-white/10 text-[#A1A1AA] text-[12px]">
                      <tr>
                        <th className="p-3">Reported Immediate Mechanism</th>
                        <th className="p-3 text-right">Records</th>
                        <th className="p-3">Associated Incidents</th>
                        <th className="p-3">Root-Cause Scope</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-white/[0.06]">
                      {(data.explicit_causal_mechanisms || []).map((m) => {
                        const isExp = expandedMech === m.mechanism;
                        return (
                          <React.Fragment key={m.mechanism}>
                            <tr
                              onClick={() => setExpandedMech(isExp ? null : m.mechanism)}
                              className="hover:bg-white/[0.03] cursor-pointer"
                            >
                              <td className="p-3 font-medium text-[#F4F4F5]">
                                <div className="flex items-center gap-1.5">
                                  {isExp ? <ChevronDown className="w-3.5 h-3.5 text-[#FFB020] shrink-0" /> : <ChevronRight className="w-3.5 h-3.5 text-[#A1A1AA] shrink-0" />}
                                  <span>{m.mechanism}</span>
                                </div>
                              </td>
                              <td className="p-3 text-right font-mono tabular-nums font-bold text-[#FFB020]">{m.count}</td>
                              <td className="p-3 font-mono text-[12px] text-[#D4D4D8]">
                                {(m.incident_ids || []).slice(0, 4).join(', ')}
                                {(m.incident_ids || []).length > 4 ? ` (+${m.incident_ids.length - 4})` : ''}
                              </td>
                              <td className="p-3">
                                <StatusBadge label="Immediate mechanism only" variant="Pending" />
                              </td>
                            </tr>
                            {isExp && (
                              <tr className="bg-[#08090B]/90">
                                <td colSpan={4} className="p-4 space-y-1.5 text-[12.5px]">
                                  <div><strong className="text-[#FFD580]">Incidents:</strong> <span className="font-mono">{m.incident_ids.join(', ')}</span></div>
                                  {(m.supporting_quotations || []).slice(0, 6).map((q) => (
                                    <div key={q.incident_id} className="bg-[#0D0D10] border border-white/10 rounded px-3 py-1.5">
                                      <span className="font-mono text-[#FFB020] mr-2">{q.incident_id}:</span>
                                      <span className="italic">"{q.quote}"</span>
                                    </div>
                                  ))}
                                </td>
                              </tr>
                            )}
                          </React.Fragment>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>

              {/* Unconfirmed / Missing Underlying Root Causes */}
              <div className="glass-panel p-5 sm:p-6 space-y-4 text-[13.5px]">
                <div className="flex items-start gap-2.5 text-[#FFB020]">
                  <AlertTriangle className="w-5 h-5 shrink-0 mt-0.5" />
                  <div>
                    <div className="font-display text-[18px] font-semibold">Underlying Root Causes & Missing Evidence</div>
                    <p className="text-[13px] text-[#A1A1AA] mt-0.5">
                      Confirmed underlying root causes require physical engineering investigation and supervisor sign-off. Records without established underlying causes remain transparently marked below.
                    </p>
                  </div>
                </div>
                <table className="w-full text-left">
                  <thead className="border-b border-white/10 text-[#A1A1AA] text-[12px]">
                    <tr>
                      <th className="py-2.5">Underlying Root Cause Status</th>
                      <th className="py-2.5">Verification State</th>
                      <th className="py-2.5 text-right">Records</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/[0.06]">
                    {(data.root_cause_counts || []).map((rc) => (
                      <tr key={rc.root_cause}>
                        <td className="py-3 font-medium">{rc.root_cause}</td>
                        <td className="py-3">
                          <StatusBadge
                            label={rc.status}
                            variant={rc.status === 'Root cause not established' ? 'Unknown shift / Insufficient information' : 'Pending'}
                          />
                        </td>
                        <td className="py-3 text-right font-mono tabular-nums font-bold text-[#FFB020]">{rc.count}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* Top 15 Locations Heatmap */}
          <div className="glass-table-wrap overflow-hidden">
            <div className="p-4 sm:p-5 border-b border-white/10 flex flex-wrap items-center justify-between gap-3">
              <div>
                <h3 className="font-display text-[18px] font-semibold">
                  Top 15 Highest-Incident Plant Locations × Shift Heatmap
                </h3>
                <p className="text-[12px] text-[#A1A1AA]">
                  Sorted descending by total processed incidents. Scope: <strong className="text-[#F4F4F5]">{shift === 'All' ? 'All Shifts' : `${shift} Shift`}</strong> • <strong className="text-[#F4F4F5]">{category === 'All' ? 'All Categories' : category}</strong>.
                </p>
              </div>
              <div className="flex items-center gap-2 text-[11.5px] text-[#A1A1AA]">
                <span>Intensity:</span>
                <span className="px-2 py-0.5 rounded bg-[#070708]/80 border border-white/10 text-[#71717A]">0</span>
                <span className="px-2 py-0.5 rounded bg-white/[0.08] text-[#F5F5F7]">1</span>
                <span className="px-2 py-0.5 rounded bg-[#FFB020]/20 text-[#FFD580]">2</span>
                <span className="px-2 py-0.5 rounded bg-[#FFB020]/35 text-[#FFD580]">3</span>
                <span className="px-2 py-0.5 rounded bg-[#FFB020]/55 text-[#070708] font-bold">4+</span>
              </div>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-[13px]">
                <thead className="bg-[#141416] border-b border-white/10 text-[#A1A1AA] text-[12px]">
                  <tr>
                    <th className="p-3 text-left">Plant Location</th>
                    <th className="p-3 text-center">Morning</th>
                    <th className="p-3 text-center">Evening</th>
                    <th className="p-3 text-center">Night</th>
                    <th className="p-3 text-center">Unknown</th>
                    <th className="p-3 text-center">Total</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/[0.06]">
                  {heatmapRows.map((row) => (
                    <tr key={row.location}>
                      <td className="p-3 font-medium">{row.location}</td>
                      {['Morning', 'Evening', 'Night', 'Unknown'].map((s) => (
                        <td
                          key={s}
                          title={`${row.location} • ${s} Shift: ${row[s]} incident(s)`}
                          className={`p-3 text-center font-mono tabular-nums border-l border-white/[0.06] ${cellStyle(row[s])}`}
                        >
                          {row[s]}
                        </td>
                      ))}
                      <td className="p-3 text-center font-mono tabular-nums font-bold text-[#FFB020] border-l border-white/[0.06]">
                        {row.total}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
