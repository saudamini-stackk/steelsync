import React, { useEffect, useRef, useState } from 'react';
import { ChevronDown, ChevronLeft, ChevronRight, Download, FileText, Printer, Search } from 'lucide-react';
import { api, apiUrl } from '../api';
import StatusBadge from '../components/StatusBadge';
import { SteelSelect } from '../components/UI';

function ReportSection({ title, defaultOpen = true, children }) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <div className="bg-[#0D0D10]/75 border border-white/10 rounded-xl overflow-hidden">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className="no-print w-full px-4 py-2.5 flex items-center justify-between text-left text-[12.5px] font-semibold text-[#FFD580] bg-white/[0.03] hover:bg-white/[0.05]"
      >
        <span>{title}</span>
        <ChevronDown className={`w-4 h-4 text-[#A1A1AA] transition-transform ${open ? 'rotate-180' : ''}`} />
      </button>
      <div className={`${open ? 'block' : 'hidden print:block'} p-4 text-[13.5px]`}>{children}</div>
    </div>
  );
}

export default function ReportsPage({ onNavigate, displayMode = 'auto' }) {
  const [reports, setReports] = useState([]);
  const [activeMode, setActiveMode] = useState(null);
  const [statusFilter, setStatusFilter] = useState('All');
  const [shiftFilter, setShiftFilter] = useState('All');
  const [search, setSearch] = useState('');
  const [listPage, setListPage] = useState(1);
  const [selectedId, setSelectedId] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const itemRefs = useRef({});

  useEffect(() => {
    if (selectedId && itemRefs.current[selectedId]) {
      itemRefs.current[selectedId].scrollIntoView({ block: 'nearest' });
    }
  }, [selectedId]);

  const LIST_PAGE_SIZE = 20;

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.listReports(statusFilter, shiftFilter, displayMode);
      const list = res.reports || [];
      setReports(list);
      setActiveMode(res.active_mode);
      setListPage(1);
      if (list.length > 0 && (!selectedId || !list.some((r) => r.incident_id === selectedId))) {
        setSelectedId(list[0].incident_id);
      } else if (list.length === 0) {
        setSelectedId(null);
      }
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [statusFilter, shiftFilter, displayMode]);

  const filtered = reports.filter((r) => {
    if (!search.trim()) return true;
    const q = search.toLowerCase();
    return (
      r.incident_id.toLowerCase().includes(q) ||
      (r.observed_hazard || '').toLowerCase().includes(q) ||
      (r.location || '').toLowerCase().includes(q)
    );
  });

  const totalPages = Math.max(1, Math.ceil(filtered.length / LIST_PAGE_SIZE));
  const safePage = Math.min(listPage, totalPages);
  const pagedList = filtered.slice((safePage - 1) * LIST_PAGE_SIZE, safePage * LIST_PAGE_SIZE);
  const selected = filtered.find((r) => r.incident_id === selectedId) || pagedList[0] || null;

  const formatInjury = (val) => {
    if (val === false) return 'No injury reported';
    if (val === true) return 'Injury reported';
    return 'Not provided';
  };

  return (
    <div className="space-y-5">
      <div className="no-print flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-1">
          <h2 className="font-display text-[28px] sm:text-[30px] font-semibold tracking-tight text-[#F5F5F7]">
            Structured Incident Reports <span className="text-[#FFB020] font-mono text-xl">({filtered.length})</span>
          </h2>
          <p className="text-[14px] text-[#A1A1AA]">
            Engine: {activeMode === 'gemini_api' ? 'Live Gemini AI' : activeMode === 'deterministic_non_ai' ? 'Deterministic Non-AI Baseline' : 'Not Processed'}. Draft reports stay separate from supervisor-approved reports.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={() => window.print()}
            className="px-3.5 py-2 rounded-lg border border-white/10 bg-[#141416] text-[13px] hover:border-[#FFB020]/50 flex items-center gap-1.5"
          >
            <Printer className="w-3.5 h-3.5 text-[#FFB020]" /> Print Report
          </button>
          <a
            href={apiUrl(`/reports/export/csv?mode=${encodeURIComponent(displayMode)}`)}
            className="px-3.5 py-2 rounded-lg border border-white/10 bg-[#141416] text-[13px] hover:border-[#FFB020]/50 flex items-center gap-1.5"
          >
            <Download className="w-3.5 h-3.5 text-[#FFB020]" /> CSV
          </a>
          <a
            href={apiUrl(`/reports/export/json?mode=${encodeURIComponent(displayMode)}`)}
            className="px-3.5 py-2 rounded-lg border border-white/10 bg-[#141416] text-[13px] hover:border-[#FFB020]/50 flex items-center gap-1.5"
          >
            <Download className="w-3.5 h-3.5 text-[#FFB020]" /> JSON
          </a>
          <button
            onClick={() => onNavigate('review')}
            className="px-4 py-2 rounded-lg bg-[#FFB020] text-[#070708] text-[13px] font-semibold hover:bg-[#FFD580]"
          >
            Supervisor Review Queue
          </button>
        </div>
      </div>

      {/* Filters */}
      <div className="no-print glass-panel p-3.5 flex flex-wrap gap-3 items-center">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="w-4 h-4 text-[#A1A1AA] absolute left-3 top-2.5" />
          <input
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setListPage(1);
            }}
            placeholder="Search reports by ID, hazard, or location..."
            className="w-full bg-[#0D0D10]/90 border border-white/10 rounded-lg pl-9 pr-3 py-2 text-[13px] focus:outline-none focus:border-[#FFB020]"
          />
        </div>
        <SteelSelect
          value={statusFilter}
          onChange={setStatusFilter}
          className="w-64"
          options={[
            { value: 'All', label: 'All Report Statuses' },
            { value: 'Draft - Pending Supervisor Review', shortLabel: 'Draft - Pending Review', label: 'Draft - Pending Supervisor Review' },
            { value: 'Supervisor Approved', label: 'Supervisor Approved' },
            { value: 'Supervisor Rejected / Needs Correction', shortLabel: 'Rejected / Correction', label: 'Supervisor Rejected / Needs Correction' },
          ]}
        />
        <SteelSelect
          value={shiftFilter}
          onChange={setShiftFilter}
          className="w-44"
          options={[
            { value: 'All', label: 'All Shifts' },
            { value: 'Morning', label: 'Morning Shift' },
            { value: 'Evening', label: 'Evening Shift' },
            { value: 'Night', label: 'Night Shift' },
            { value: 'Unknown', label: 'Unknown Shift' },
          ]}
        />
      </div>

      {error && (
        <div className="glass-panel p-4 border-[#EF4444]/40 bg-[#EF4444]/10 text-[13px] text-[#EF4444] flex justify-between items-center">
          <span>Failed to load Incident Reports: {error}</span>
          <button onClick={load} className="px-3 py-1 rounded bg-[#141416] border border-white/10 text-[#F5F5F7]">
            Retry
          </button>
        </div>
      )}

      {loading ? (
        <div className="text-[13px] text-[#A1A1AA]">Loading reports...</div>
      ) : filtered.length === 0 ? (
        <div className="glass-panel p-8 text-center text-[13px] text-[#A1A1AA]">
          No structured reports match your search or filter.
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 lg:h-[calc(100vh-14.5rem)] lg:min-h-[540px] lg:max-h-[860px] items-stretch print:block print:h-auto">
          {/* Left Report Navigation — aligned outer height with right detail panel */}
          <div className="no-print lg:col-span-4 glass-panel overflow-hidden flex flex-col min-h-0 lg:h-full">
            <div className="px-3.5 py-2.5 border-b border-white/10 bg-[#101114]/90 flex items-center justify-between text-[12px] text-[#A1A1AA] shrink-0">
              <span className="font-medium text-[#F4F4F5]">Reports Queue</span>
              <span className="font-mono tabular-nums">{filtered.length} report(s)</span>
            </div>
            <div className="divide-y divide-white/[0.06] flex-1 min-h-0 overflow-y-auto max-h-[420px] lg:max-h-none">
              {pagedList.map((rep) => {
                const isSel = selected?.incident_id === rep.incident_id;
                return (
                  <button
                    key={rep.incident_id}
                    ref={(el) => {
                      if (el) itemRefs.current[rep.incident_id] = el;
                    }}
                    type="button"
                    onClick={() => setSelectedId(rep.incident_id)}
                    className={`w-full text-left p-3.5 transition-colors ${
                      isSel
                        ? 'bg-[#FFB020]/12 border-l-[3px] border-[#FFB020]'
                        : 'hover:bg-white/[0.03] border-l-[3px] border-transparent'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2 mb-1">
                      <span className="font-mono text-[13px] font-semibold text-[#FFB020]">
                        {rep.incident_id} <span className="text-[11px] font-normal text-[#A1A1AA]">v{rep.report_version || 1}</span>
                      </span>
                      <StatusBadge
                        label={rep.report_status === 'Draft - Pending Supervisor Review' ? 'Pending Review' : rep.report_status}
                        variant={rep.report_status}
                      />
                    </div>
                    <div className="text-[13px] font-medium text-[#F4F4F5] truncate">
                      {rep.observed_hazard || 'Unconfirmed observation'} — {rep.location || 'Not provided'}
                    </div>
                    <div className="text-[11.5px] text-[#A1A1AA] mt-0.5">
                      Shift: {rep.shift || 'Not provided'} • {rep.safety_statements?.length || 0} safety lines
                    </div>
                  </button>
                );
              })}
            </div>
            <div className="px-3.5 py-2.5 border-t border-white/10 bg-[#101114]/95 flex items-center justify-between text-[12px] text-[#A1A1AA] shrink-0">
              <span className="tabular-nums">Page <strong className="text-[#F4F4F5]">{safePage}</strong>/{totalPages} ({filtered.length})</span>
              <div className="flex gap-1.5">
                <button
                  type="button"
                  aria-label="Previous reports page"
                  disabled={safePage <= 1}
                  onClick={() => setListPage((p) => p - 1)}
                  className="p-1.5 rounded-lg border border-white/10 bg-[#08090B] hover:border-[#FFB020]/40 disabled:opacity-40"
                >
                  <ChevronLeft className="w-3.5 h-3.5" />
                </button>
                <button
                  type="button"
                  aria-label="Next reports page"
                  disabled={safePage >= totalPages}
                  onClick={() => setListPage((p) => p + 1)}
                  className="p-1.5 rounded-lg border border-white/10 bg-[#08090B] hover:border-[#FFB020]/40 disabled:opacity-40"
                >
                  <ChevronRight className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          </div>

          {/* Right Detailed Report Panel */}
          {selected && (
            <div className="lg:col-span-8 glass-panel flex flex-col min-h-0 lg:h-full overflow-hidden print-only-full print:overflow-visible print:h-auto">
              <div className="shrink-0 flex flex-wrap items-center justify-between gap-3 border-b border-white/10 bg-[#101114]/95 p-4 sm:p-5">
                <div className="flex items-center gap-2.5 min-w-0">
                  <FileText className="w-5 h-5 text-[#FFB020] shrink-0" />
                  <div className="min-w-0">
                    <h3 className="font-display text-[19px] sm:text-[20px] font-semibold text-[#F4F4F5]">
                      {selected.incident_id} — Report v{selected.report_version || 1}
                    </h3>
                    <div className="text-[12px] text-[#A1A1AA] font-mono">
                      Engine: {selected.model_used || 'N/A'} • Generated: {(selected.generated_at || '').replace('T', ' ').replace('Z', ' UTC')}
                    </div>
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-2 shrink-0">
                  <StatusBadge
                    label={selected.processing_mode === 'gemini_api' ? 'Live Gemini AI' : 'Deterministic Non-AI Baseline'}
                    variant={selected.processing_mode}
                  />
                  <StatusBadge label={selected.report_status} />
                </div>
              </div>

              <div className="flex-1 min-h-0 overflow-y-auto p-4 sm:p-5 space-y-3.5 print:overflow-visible print:h-auto">
                <ReportSection title="1. Incident Information">
                  <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 text-[13px]">
                    <div><span className="text-[#A1A1AA] text-[11px] block">Date</span><strong>{selected.date || 'Not provided'}</strong></div>
                    <div><span className="text-[#A1A1AA] text-[11px] block">Exact Time</span><strong>{selected.time || 'Not provided'}</strong></div>
                    <div><span className="text-[#A1A1AA] text-[11px] block">Shift</span><strong>{selected.shift || 'Not provided'}</strong></div>
                    <div><span className="text-[#A1A1AA] text-[11px] block">Location</span><strong>{selected.location || 'Not provided'}</strong></div>
                    <div>
                      <span className="text-[#A1A1AA] text-[11px] block">Worker Role</span>
                      <strong>{selected.who || 'Not provided'}</strong>
                      {selected.supervisor_corrections?.who && (
                        <span className="block text-[10.5px] text-[#A1A1AA]">
                          Original AI: {selected.original_ai_output?.who || 'Not provided'}
                        </span>
                      )}
                    </div>
                    <div>
                      <span className="text-[#A1A1AA] text-[11px] block">Injury Status</span>
                      <strong>{formatInjury(selected.injury_reported)}</strong>
                      {selected.supervisor_corrections?.injury_reported && (
                        <span className="block text-[10.5px] text-[#A1A1AA]">
                          Original AI: {formatInjury(selected.original_ai_output?.injury_reported)}
                        </span>
                      )}
                    </div>
                  </div>
                </ReportSection>

                {Object.keys(selected.supervisor_corrections || {}).length > 0 && (
                  <ReportSection title={`Supervisor Field Corrections Applied (${Object.keys(selected.supervisor_corrections).length}) — Original AI Output Preserved`}>
                    <div className="space-y-2 text-[12.5px]">
                      {Object.values(selected.supervisor_corrections).map((corr) => (
                        <div key={corr.field_key} className="p-3 rounded-lg bg-[#08090B]/90 border border-[#22C55E]/30 space-y-1">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="font-mono text-[#FFB020] font-semibold">{corr.field_key}</span>
                            <span className="text-[11px] text-[#A1A1AA]">
                              Reviewed by {corr.reviewer_name} • {(corr.reviewed_at || '').replace('T', ' ').replace('Z', ' UTC')}
                            </span>
                          </div>
                          <div>
                            <span className="text-[#EF4444]">Original AI:</span>{' '}
                            <span className="line-through text-[#A1A1AA]">{String(corr.original_value ?? 'Not provided')}</span>
                            <span className="mx-2 text-[#A1A1AA]">→</span>
                            <span className="text-[#22C55E] font-semibold">Supervisor Corrected: {String(corr.corrected_value ?? 'Not provided')}</span>
                          </div>
                          {corr.reviewer_comment && (
                            <div className="text-[11.5px] text-[#A1A1AA]">Comment: "{corr.reviewer_comment}"</div>
                          )}
                        </div>
                      ))}
                    </div>
                  </ReportSection>
                )}

                <ReportSection title="2. Original Source Note">
                  <p className="leading-relaxed text-[#F4F4F5]">{selected.raw_note}</p>
                </ReportSection>

                <ReportSection title="3. Extracted Incident Description">
                  <p className="text-[#F4F4F5]">{selected.incident_description}</p>
                </ReportSection>

                <ReportSection title="4. Observed Hazard &amp; Classification">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <strong className="text-[#FFB020]">{selected.observed_hazard || 'Not provided'}</strong>
                      {selected.supervisor_corrections?.observed_hazard && (
                        <span className="ml-2 text-[11px] text-[#A1A1AA]">
                          (Original AI: {selected.original_ai_output?.observed_hazard || 'Not provided'})
                        </span>
                      )}
                    </div>
                    <div className="text-right">
                      <span className={selected.supervisor_corrections?.hazard_category ? 'text-[#22C55E] font-semibold text-[12.5px]' : 'text-[#A1A1AA] text-[12.5px]'}>
                        {selected.hazard_category}
                      </span>
                      {selected.supervisor_corrections?.hazard_category && (
                        <span className="block text-[11px] text-[#A1A1AA]">
                          Original AI: {selected.original_ai_output?.hazard_category}
                        </span>
                      )}
                    </div>
                  </div>
                </ReportSection>

                <ReportSection title="5. Contributing Conditions & Possible Causes">
                  <div className="space-y-2">
                    <div><strong>Explicitly Reported Contributing Condition:</strong> {selected.explicitly_stated_cause || 'Not explicitly stated'}</div>
                    <div>
                      <strong>Possible Underlying Root Cause:</strong>{' '}
                      <span className={selected.possible_root_cause ? 'text-[#FFD580]' : 'text-[#A1A1AA]'}>
                        {selected.possible_root_cause || 'Root cause not established'}
                      </span>
                    </div>
                  </div>
                </ReportSection>

                <ReportSection title="6. Source Evidence & Automated Verification">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="italic text-zinc-300">"{selected.source_evidence || 'Not provided'}"</span>
                    {selected.factual_status && <StatusBadge label={selected.factual_status} />}
                  </div>
                </ReportSection>

                <ReportSection title="7. Missing Information">
                  <div className="flex flex-wrap gap-1.5">
                    {(selected.missing_information || []).length > 0 ? (
                      selected.missing_information.map((m) => (
                        <span key={m} className="px-2.5 py-0.5 rounded bg-white/10 border border-white/10 text-[12px]">
                          {m}
                        </span>
                      ))
                    ) : (
                      <span className="text-[#22C55E]">All core fields present</span>
                    )}
                  </div>
                </ReportSection>

                <ReportSection title={`8. Safety-Related Claims (${selected.safety_statements?.length || 0})`}>
                  <div className="space-y-2">
                    {(selected.safety_statements || []).map((st, idx) => (
                      <div
                        key={st.statement_id}
                        className="p-3 rounded-lg bg-[#08090B]/90 border border-white/10 grid grid-cols-1 sm:grid-cols-[1fr_auto] items-center gap-3"
                      >
                        <div className="min-w-0">
                          <span className="font-mono text-[11.5px] text-[#FFB020] mr-2">
                            {st.display_label || `Statement ${String(idx + 1).padStart(2, '0')}`} ({st.claim_category})
                          </span>
                          <span className="text-[#F4F4F5]">{st.corrected_text || st.statement_text}</span>
                        </div>
                        <div className="justify-self-start sm:justify-self-end shrink-0">
                          <StatusBadge label={st.review_status} />
                        </div>
                      </div>
                    ))}
                  </div>
                </ReportSection>

                <ReportSection title="9. Supervisor Review History">
                  {selected.review_history?.length > 0 ? (
                    <div className="space-y-1.5 text-[12px]">
                      {selected.review_history.map((h) => {
                        const prior = Number(h.report_version || 1) !== Number(selected.report_version || 1);
                        return (
                          <div key={h.id} className="flex flex-wrap justify-between gap-2 py-1.5 border-b border-white/[0.06]">
                            <span>
                              <strong className="font-mono text-[#FFB020]">{h.incident_id}</strong> • Report v{h.report_version || 1}
                              {prior && (
                                <span className="ml-1.5 px-1.5 py-0.5 rounded bg-white/5 border border-white/10 text-[10px] text-[#A1A1AA]">
                                  Prior Version
                                </span>
                              )}{' '}
                              • <strong>{h.statement_label || 'Action'}</strong> ({h.action_label || h.action}) • {h.previous_status} →{' '}
                              <strong>{h.new_status}</strong> • Reviewer: {h.reviewer_name}
                            </span>
                            <span className="font-mono text-[11px] text-[#A1A1AA]">
                              {(h.created_at || '').replace('T', ' ').replace('Z', ' UTC')}
                            </span>
                          </div>
                        );
                      })}
                    </div>
                  ) : (
                    <p className="text-[#A1A1AA] text-[12.5px]">No supervisor review actions recorded yet for this incident.</p>
                  )}
                </ReportSection>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
