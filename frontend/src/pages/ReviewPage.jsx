import React, { useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  Check,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Edit3,
  History,
  Lock,
  RotateCcw,
  Search,
  ShieldCheck,
  X,
} from 'lucide-react';
import { api } from '../api';
import StatusBadge from '../components/StatusBadge';
import { EmptyState, NoticeBanner, PageHeader, SkeletonGrid } from '../components/UI';

function HighlightedNote({ note, spans }) {
  if (!note) return null;
  const cleanSpans = Array.from(new Set((spans || []).filter(Boolean)));
  if (cleanSpans.length === 0) return <span>{note}</span>;

  // Find earliest matching span occurrence in the note so highlighting stays accurate
  let bestIdx = -1;
  let bestLen = 0;
  const lowerNote = note.toLowerCase();
  for (const sp of cleanSpans) {
    const idx = lowerNote.indexOf(sp.toLowerCase());
    if (idx !== -1 && (bestIdx === -1 || idx < bestIdx)) {
      bestIdx = idx;
      bestLen = sp.length;
    }
  }
  if (bestIdx === -1) return <span>{note}</span>;

  return (
    <span>
      {note.slice(0, bestIdx)}
      <mark className="bg-[#FFB020]/30 text-[#FFD580] px-1 py-0.5 rounded border border-[#FFB020]/30">
        {note.slice(bestIdx, bestIdx + bestLen)}
      </mark>
      {note.slice(bestIdx + bestLen)}
    </span>
  );
}

export default function ReviewPage({ onStateChange, displayMode = 'auto', publicDemoMode = false }) {
  const [reports, setReports] = useState([]);
  const [allowedCategories, setAllowedCategories] = useState([
    'Slip and trip hazard',
    'Mechanical / machine guarding',
    'Crane & rigging hazard',
    'Electrical hazard',
    'Thermal / molten splash hazard',
    'Airborne dust / fume hazard',
    'Mobile equipment / forklift hazard',
    'Structural / housekeeping hazard',
    'Ambiguous / unconfirmed hazard',
  ]);
  const [selectedId, setSelectedId] = useState(null);
  const [search, setSearch] = useState('');
  const [queuePage, setQueuePage] = useState(1);
  const [history, setHistory] = useState([]);
  const [historyScope, setHistoryScope] = useState('selected');
  const [reviewerName, setReviewerName] = useState('A. Sharma (Shift Supervisor Simulation)');
  const [comments, setComments] = useState({});
  const [corrections, setCorrections] = useState({});
  const [editingStmt, setEditingStmt] = useState(null);
  const [revisingStmtId, setRevisingStmtId] = useState(null);
  const [showReviewed, setShowReviewed] = useState(false);
  const [focusedStmtId, setFocusedStmtId] = useState(null);
  const stmtRefs = useRef({});
  const [hoverSpans, setHoverSpans] = useState([]);
  const [pinnedStmtId, setPinnedStmtId] = useState(null);
  const [pinnedSpans, setPinnedSpans] = useState([]);
  const [submittingId, setSubmittingId] = useState(null);
  const [loading, setLoading] = useState(true);
  const [message, setMessage] = useState(null);

  const QUEUE_PAGE_SIZE = 15;

  const load = async (preferredFocusId = undefined) => {
    setLoading(true);
    try {
      const [repRes, histRes] = await Promise.all([api.listReports('All', 'All', displayMode), api.reviewHistory()]);
      const list = repRes.reports || [];
      setReports(list);
      if (repRes.allowed_categories?.length) setAllowedCategories(repRes.allowed_categories);
      setHistory(histRes.history || []);
      let nextSelected = selectedId;
      if (list.length > 0 && (!selectedId || !list.some((r) => r.incident_id === selectedId))) {
        nextSelected = list[0].incident_id;
        setSelectedId(nextSelected);
      } else if (list.length === 0) {
        nextSelected = null;
        setSelectedId(null);
      }
      if (preferredFocusId !== undefined) {
        setFocusedStmtId(preferredFocusId);
      } else if (nextSelected) {
        const rep = list.find((r) => r.incident_id === nextSelected);
        const firstPending = (rep?.safety_statements || []).find((s) => s.review_status === 'Pending');
        setFocusedStmtId(firstPending ? firstPending.statement_id : null);
      }
    } catch (e) {
      setMessage({ type: 'error', text: e.message });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [displayMode]);

  const filtered = reports.filter((r) => {
    if (!search.trim()) return true;
    const q = search.toLowerCase();
    return r.incident_id.toLowerCase().includes(q) || (r.observed_hazard || '').toLowerCase().includes(q);
  });

  const totalPages = Math.max(1, Math.ceil(filtered.length / QUEUE_PAGE_SIZE));
  const safePage = Math.min(queuePage, totalPages);
  const pagedQueue = filtered.slice((safePage - 1) * QUEUE_PAGE_SIZE, safePage * QUEUE_PAGE_SIZE);
  const current = reports.find((r) => r.incident_id === selectedId) || pagedQueue[0] || null;

  const stmts = (current?.safety_statements || []).map((s, idx) => ({ ...s, _seq: idx + 1 }));
  const pendingStmts = stmts.filter((s) => s.review_status === 'Pending');
  const reviewedStmts = stmts.filter((s) => s.review_status !== 'Pending');
  const totalStmts = stmts.length;
  const approvedCount = stmts.filter((s) => s.review_status === 'Approved').length;
  const correctedCount = stmts.filter((s) => s.review_status === 'Corrected').length;
  const rejectedCount = stmts.filter((s) => s.review_status === 'Rejected').length;
  const remainingCount = pendingStmts.length;
  const verifiedDone = approvedCount + correctedCount;
  const progressPct = totalStmts > 0 ? Math.round((verifiedDone / totalStmts) * 100) : 0;

  const isReportApproved = current?.report_status === 'Supervisor Approved';
  const allStatementsVerified = totalStmts > 0 && remainingCount === 0 && rejectedCount === 0;
  const effectiveSpans = hoverSpans.length > 0 ? hoverSpans : pinnedSpans;

  useEffect(() => {
    if (!focusedStmtId || loading) return;
    const target = stmts.find((s) => s.statement_id === focusedStmtId && s.review_status === 'Pending');
    if (!target) return;
    const spans = target.evidence_spans || (target.source_evidence ? [target.source_evidence] : []);
    setHoverSpans(spans);
    const frame = requestAnimationFrame(() => {
      const el = stmtRefs.current[focusedStmtId];
      const activeTag = document.activeElement?.tagName;
      if (el && activeTag !== 'INPUT' && activeTag !== 'TEXTAREA') {
        el.focus({ preventScroll: true });
        el.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
      }
    });
    return () => cancelAnimationFrame(frame);
  }, [focusedStmtId, selectedId, loading]);

  const selectIncident = (incidentId) => {
    setSelectedId(incidentId);
    setMessage(null);
    setHoverSpans([]);
    setPinnedStmtId(null);
    setPinnedSpans([]);
    setEditingStmt(null);
    setRevisingStmtId(null);
    setShowReviewed(false);
    const rep = reports.find((r) => r.incident_id === incidentId);
    const firstPending = (rep?.safety_statements || []).find((s) => s.review_status === 'Pending');
    setFocusedStmtId(firstPending ? firstPending.statement_id : null);
  };

  const handleStatementAction = async (stmt, status) => {
    if (submittingId) return;
    const remainingAfter = pendingStmts.filter((s) => s.statement_id !== stmt.statement_id);
    const nextPending =
      remainingAfter.find((s) => s._seq > (stmt._seq || 0)) || remainingAfter[0] || null;
    setSubmittingId(stmt.statement_id);
    setMessage(null);
    try {
      await api.reviewStatement(stmt.statement_id, {
        review_status: status,
        corrected_text: status === 'Corrected' ? corrections[stmt.statement_id] || stmt.statement_text : null,
        reviewer_comment: comments[stmt.statement_id] || null,
        reviewer_name: reviewerName,
      });
      setEditingStmt(null);
      setRevisingStmtId(null);
      setPinnedStmtId(null);
      setPinnedSpans([]);
      setMessage({
        type: 'success',
        text: `${stmt.display_label || stmt.statement_id} marked ${status}${nextPending ? ` — focused on ${nextPending.display_label || nextPending.statement_id}.` : '.'}`,
      });
      await load(nextPending ? nextPending.statement_id : null);
      if (onStateChange) onStateChange();
    } catch (e) {
      setMessage({ type: 'error', text: e.message });
    } finally {
      setSubmittingId(null);
    }
  };

  const handleFinalApprove = async () => {
    if (!current || submittingId || isReportApproved) return;
    setSubmittingId('FINAL_APPROVE');
    setMessage(null);
    try {
      await api.approveReport(
        current.incident_id,
        {
          reviewer_name: reviewerName,
          comment: `All ${totalStmts} safety statements for report v${current.report_version || 1} verified against source note.`,
        },
        displayMode
      );
      setMessage({
        type: 'success',
        text: `Report ${current.incident_id} (v${current.report_version || 1}) approved by supervisor.`,
      });
      await load(null);
      if (onStateChange) onStateChange();
    } catch (e) {
      setMessage({ type: 'error', text: e.message });
    } finally {
      setSubmittingId(null);
    }
  };

  const lockReason =
    rejectedCount > 0
      ? `Locked: ${rejectedCount} statement(s) rejected inside Reviewed Statements — revise or correct before approval.`
      : remainingCount > 0
      ? `Locked: ${remainingCount} of ${totalStmts} pending statement(s) still awaiting individual review.`
      : isReportApproved
      ? `Report v${current.report_version || 1} verified and supervisor-approved${current.approved_by ? ` by ${current.approved_by}` : ''}${current.approved_at ? ` at ${current.approved_at.replace('T', ' ').replace('Z', ' UTC')}` : ''}.`
      : 'All safety statements verified. Ready for final supervisor sign-off.';

  return (
    <div className="space-y-4">
      <PageHeader
        title="Supervisor Verification Workspace"
        subtitle="Mandatory human-in-the-loop gate: every safety-related factual claim must be verified individually before final sign-off."
      />

      {/* Compact Educational Simulation Notice + Quick Demo Jump Bar */}
      <div className="glass-amber px-4 py-3 space-y-2.5">
        <div className="flex items-start gap-3">
          <AlertTriangle className="w-4 h-4 text-[#FFB020] shrink-0 mt-0.5" />
          <p className="text-[12.5px] text-[#F4F4F5]/90 leading-relaxed">
            <strong className="text-[#FFD580]">Educational Simulation of Mandatory Supervisor Review:</strong> Final approval is enforced in FastAPI & SQLite until every statement for the active{' '}
            <code className="text-[#FFD580]">report_version</code> is verified. Statement reviews and final report sign-off are logged separately;{' '}
            <strong>AI never approves its own reports.</strong>
          </p>
        </div>
        {reports.length > 0 && (
          <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-[#FFB020]/20 text-[11.5px]">
            <span className="text-[#FFD580] font-semibold mr-1">Demo Sequence:</span>
            {[
              ['INC001', '1. Oil Leak (Clear)'],
              ['INC046', '2. Clicking (AI Category Error)'],
              ['INC048', '3. Burning Odour (Missing Info)'],
              ['INC011', '4. Tag Line (Cause / No Root)'],
              ['INC035', '5. Forklift (AI Role Inference)'],
            ]
              .filter(([id]) => reports.some((r) => r.incident_id === id))
              .map(([id, lbl]) => (
                <button
                  key={id}
                  type="button"
                  onClick={() => {
                    setSearch('');
                    selectIncident(id);
                  }}
                  className={`px-2.5 py-1 rounded-lg border font-mono transition-colors ${
                    selectedId === id
                      ? 'bg-[#FFB020] text-[#09090B] border-[#FFB020] font-semibold'
                      : 'bg-[#09090B]/75 text-[#F4F4F5] border-white/15 hover:border-[#FFB020]/60'
                  }`}
                >
                  {lbl}
                </button>
              ))}
          </div>
        )}
      </div>

      {message && (
        <NoticeBanner type={message.type} message={message.text} onDismiss={() => setMessage(null)} />
      )}

      {loading ? (
        <SkeletonGrid count={3} />
      ) : reports.length === 0 ? (
        <EmptyState
          icon={ShieldCheck}
          title="No draft reports in the review queue"
          description="Execute the 4-stage pipeline first to generate draft incident reports and atomic safety claims for supervisor inspection."
        />
      ) : (
        /* Balanced two-column desktop layout sharing exact top and bottom alignment without sticky overlap */
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 lg:h-[calc(100vh-14.5rem)] lg:min-h-[540px] lg:max-h-[860px] items-stretch">
          {/* LEFT COLUMN: Reviewer Identity, Search & Scrollable Queue + Pinned Pagination */}
          <div className="lg:col-span-4 flex flex-col gap-3 min-h-0 lg:h-full">
            <div className="glass-panel p-3.5 space-y-2.5 shrink-0">
              <div>
                <label htmlFor="reviewer-identity" className="block text-[11.5px] font-medium text-[#A1A1AA] mb-1">
                  Reviewer Identity (Simulation)
                </label>
                <input
                  id="reviewer-identity"
                  value={reviewerName}
                  onChange={(e) => setReviewerName(e.target.value)}
                  className="w-full h-[36px] bg-[#101114] border border-white/10 rounded-lg px-3 text-[13px] text-[#F4F4F5] focus:border-[#FFB020]"
                />
              </div>
              <div className="relative">
                <Search className="w-3.5 h-3.5 text-[#A1A1AA] absolute left-3 top-2.5" />
                <input
                  aria-label="Filter incident queue by ID or hazard"
                  value={search}
                  onChange={(e) => {
                    setSearch(e.target.value);
                    setQueuePage(1);
                  }}
                  placeholder="Filter queue by ID or hazard..."
                  className="w-full h-[34px] bg-[#101114] border border-white/10 rounded-lg pl-8 pr-3 text-[12.5px] text-[#F4F4F5] focus:border-[#FFB020]"
                />
              </div>
            </div>

            <div className="glass-panel flex-1 min-h-0 flex flex-col overflow-hidden">
              <div className="px-3.5 py-2.5 border-b border-white/10 bg-[#101114]/90 flex items-center justify-between text-[12px] text-[#A1A1AA] shrink-0">
                <span className="font-medium text-[#F4F4F5]">Incident Queue</span>
                <span className="font-mono tabular-nums">{filtered.length} report(s)</span>
              </div>
              <div className="flex-1 min-h-0 overflow-y-auto divide-y divide-white/[0.06] max-h-[380px] lg:max-h-none">
                {pagedQueue.length === 0 ? (
                  <div className="p-6 text-center text-[12.5px] text-[#A1A1AA]">
                    No reports match "{search}".
                  </div>
                ) : (
                  pagedQueue.map((r) => (
                    <button
                      key={r.incident_id}
                      type="button"
                      onClick={() => selectIncident(r.incident_id)}
                      className={`w-full text-left p-3.5 transition-colors ${
                        current?.incident_id === r.incident_id
                          ? 'bg-[#FFB020]/12 border-l-[3px] border-[#FFB020]'
                          : 'hover:bg-white/[0.03] border-l-[3px] border-transparent'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono text-[13px] font-semibold text-[#FFB020]">
                          {r.incident_id} <span className="text-[11px] font-normal text-[#A1A1AA]">v{r.report_version || 1}</span>
                        </span>
                        <StatusBadge
                          label={r.report_status === 'Draft - Pending Supervisor Review' ? 'Pending Review' : r.report_status}
                          variant={r.report_status}
                        />
                      </div>
                      <div className="text-[12px] text-[#A1A1AA] mt-1 truncate">
                        {r.observed_hazard || 'Unconfirmed observation'} • {r.safety_statements?.length || 0} statements
                      </div>
                    </button>
                  ))
                )}
              </div>
              <div className="px-3.5 py-2.5 border-t border-white/10 bg-[#101114]/95 flex items-center justify-between text-[12px] text-[#A1A1AA] shrink-0">
                <span className="tabular-nums">
                  Page <strong className="text-[#F4F4F5]">{safePage}</strong>/{totalPages} ({filtered.length})
                </span>
                <div className="flex gap-1.5">
                  <button
                    type="button"
                    aria-label="Previous queue page"
                    disabled={safePage <= 1}
                    onClick={() => setQueuePage((p) => Math.max(1, p - 1))}
                    className="p-1.5 rounded-lg border border-white/10 bg-[#08090B] hover:border-[#FFB020]/40 disabled:opacity-40"
                  >
                    <ChevronLeft className="w-3.5 h-3.5" />
                  </button>
                  <button
                    type="button"
                    aria-label="Next queue page"
                    disabled={safePage >= totalPages}
                    onClick={() => setQueuePage((p) => Math.min(totalPages, p + 1))}
                    className="p-1.5 rounded-lg border border-white/10 bg-[#08090B] hover:border-[#FFB020]/40 disabled:opacity-40"
                  >
                    <ChevronRight className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>
            </div>
          </div>

          {/* RIGHT COLUMN: Non-Overlapping Upper Context + Scrollable Statements + Persistent Approval Footer */}
          {current && (
            <div className="lg:col-span-8 flex flex-col min-h-0 lg:h-full glass-panel overflow-hidden">
              {/* UPPER DEDICATED CONTEXT SECTION (Always visible; never overlaps scrolling statements beneath) */}
              <div className="shrink-0 p-4 sm:p-5 border-b border-white/10 bg-[#101114]/95 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2 text-[13px]">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-display font-semibold text-[#F4F4F5]">
                      {current.incident_id} <span className="font-mono text-[#A1A1AA] text-[12px]">(Report v{current.report_version || 1})</span>
                    </span>
                    <StatusBadge label={current.report_status} />
                  </div>
                  <div className="flex flex-wrap items-center gap-3 text-[12px] text-[#A1A1AA] tabular-nums">
                    <span>
                      Verified: <strong className={verifiedDone > 0 ? 'text-[#22C55E]' : 'text-[#F4F4F5]'}>{verifiedDone}/{totalStmts} ({progressPct}%)</strong>
                    </span>
                    <span>
                      Approved: <strong className={approvedCount > 0 ? 'text-[#22C55E]' : 'text-[#F4F4F5]'}>{approvedCount}</strong>
                    </span>
                    <span>
                      Corrected: <strong className={correctedCount > 0 ? 'text-[#FFD580]' : 'text-[#F4F4F5]'}>{correctedCount}</strong>
                    </span>
                    <span>
                      Rejected: <strong className={rejectedCount > 0 ? 'text-[#EF4444]' : 'text-[#F4F4F5]'}>{rejectedCount}</strong>
                    </span>
                    <span>
                      Remaining: <strong className={remainingCount > 0 ? 'text-[#FFB020]' : 'text-[#22C55E]'}>{remainingCount} of {totalStmts}</strong>
                    </span>
                  </div>
                </div>

                <div className="w-full h-1.5 rounded-full bg-white/10 overflow-hidden">
                  <div
                    className={`h-full transition-all duration-300 ${
                      progressPct === 100
                        ? 'bg-[#22C55E]'
                        : progressPct > 0
                        ? 'bg-gradient-to-r from-[#D97706] to-[#FFB020]'
                        : 'bg-white/20'
                    }`}
                    style={{ width: `${progressPct}%` }}
                  />
                </div>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-3 items-stretch">
                  <div className="bg-[#08090B]/90 p-3 rounded-xl border border-white/10 flex flex-col justify-between space-y-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[11px] font-semibold uppercase tracking-wider text-[#FFB020]">
                        Original Source Note
                      </span>
                      {pinnedStmtId ? (
                        <button
                          type="button"
                          onClick={() => {
                            setPinnedStmtId(null);
                            setPinnedSpans([]);
                          }}
                          className="text-[10.5px] text-[#FFD580] hover:underline"
                        >
                          Pinned • Reset highlight
                        </button>
                      ) : (
                        <span className="text-[10.5px] text-[#71717A]">Hover, focus, or click claim</span>
                      )}
                    </div>
                    <p className="text-[12.5px] leading-relaxed text-[#F4F4F5]">
                      <HighlightedNote note={current.raw_note} spans={effectiveSpans} />
                    </p>
                  </div>

                  <div className="bg-[#08090B]/90 p-3 rounded-xl border border-white/10 text-[12px] space-y-1">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[11px] font-semibold uppercase tracking-wider text-[#A1A1AA]">
                        Extracted Report Summary
                      </span>
                      {Object.keys(current.supervisor_corrections || {}).length > 0 && (
                        <span className="px-1.5 py-0.5 rounded bg-[#22C55E]/15 border border-[#22C55E]/35 text-[10px] text-[#22C55E] font-medium">
                          {Object.keys(current.supervisor_corrections).length} Supervisor Correction(s)
                        </span>
                      )}
                    </div>
                    <div className="text-[#D4D4D8]">
                      <span className="text-[#A1A1AA]">Hazard / Category:</span>{' '}
                      <strong className="text-[#F4F4F5]">{current.observed_hazard || 'Not provided'}</strong>{' '}
                      (<span className={current.supervisor_corrections?.hazard_category ? 'text-[#22C55E] font-semibold' : ''}>{current.hazard_category}</span>)
                      {current.supervisor_corrections?.hazard_category && (
                        <span className="ml-1.5 text-[11px] text-[#A1A1AA] line-through">
                          AI: {current.original_ai_output?.hazard_category}
                        </span>
                      )}
                    </div>
                    <div className="text-[#D4D4D8]">
                      <span className="text-[#A1A1AA]">Contributing Condition:</span>{' '}
                      {current.explicitly_stated_cause || 'Not explicitly stated'}
                    </div>
                    <div className="text-[#D4D4D8]">
                      <span className="text-[#A1A1AA]">Possible Root Cause:</span>{' '}
                      {current.possible_root_cause || 'Root cause not established'}
                    </div>
                    <div className="text-[#D4D4D8]">
                      <span className="text-[#A1A1AA]">Role / Injury / Shift / Loc:</span>{' '}
                      {current.who || 'Not provided'} • {current.injury_reported === false ? 'No injury' : current.injury_reported === true ? 'Injury reported' : 'Injury unknown'} • {current.shift || 'Not provided'} • {current.location || 'Not provided'}
                    </div>
                  </div>
                </div>
              </div>

              {/* MIDDLE SCROLLABLE REGION: Pending Statements First + Collapsible Reviewed Statements + Audit History */}
              <div className="flex-1 min-h-0 overflow-y-auto p-4 sm:p-5 space-y-5 max-h-[600px] lg:max-h-none">
                {(() => {
                  const renderStatementCard = (stmt, isReviewedCard) => {
                    const readableLabel = stmt.display_label || `Statement ${String(stmt._seq).padStart(2, '0')}`;
                    const spans = stmt.evidence_spans || (stmt.source_evidence ? [stmt.source_evidence] : []);
                    const isPinned = pinnedStmtId === stmt.statement_id;
                    const isFocused = focusedStmtId === stmt.statement_id && !isReviewedCard;
                    const isBusy = submittingId === stmt.statement_id;
                    const anyBusy = Boolean(submittingId);
                    const isRevising = revisingStmtId === stmt.statement_id;
                    const showControls = !isReviewedCard || isRevising;
                    const sameApproved = stmt.review_status === 'Approved';
                    const sameRejected = stmt.review_status === 'Rejected';

                    return (
                      <div
                        key={stmt.statement_id}
                        ref={(el) => {
                          if (el) stmtRefs.current[stmt.statement_id] = el;
                        }}
                        tabIndex={0}
                        onMouseEnter={() => setHoverSpans(spans)}
                        onMouseLeave={() => setHoverSpans([])}
                        onFocus={() => setHoverSpans(spans)}
                        onBlur={() => setHoverSpans([])}
                        onClick={() => {
                          if (!isReviewedCard) setFocusedStmtId(stmt.statement_id);
                          if (isPinned) {
                            setPinnedStmtId(null);
                            setPinnedSpans([]);
                          } else {
                            setPinnedStmtId(stmt.statement_id);
                            setPinnedSpans(spans);
                          }
                        }}
                        className={`bg-[#08090B]/90 border rounded-xl p-4 space-y-2.5 transition-colors cursor-pointer outline-none ${
                          isPinned || isFocused
                            ? 'border-[#FFB020]/70 bg-[#FFB020]/[0.05] shadow-[0_0_0_1px_rgba(255,176,32,0.2)]'
                            : 'border-white/10 hover:border-[#FFB020]/35'
                        }`}
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex flex-wrap items-center gap-2 min-w-0">
                            <span title={`Internal ID: ${stmt.statement_id}`} className="font-mono text-[12px] font-semibold text-[#FFB020]">
                              {readableLabel}
                            </span>
                            <span className="px-2 py-0.5 rounded bg-white/5 border border-white/10 text-[11px] text-[#A1A1AA]">
                              {stmt.claim_category || 'Safety Fact'}
                            </span>
                            {isFocused && (
                              <span className="px-2 py-0.5 rounded bg-[#FFB020]/15 border border-[#FFB020]/40 text-[10.5px] font-semibold text-[#FFD580]">
                                Next Pending Focus
                              </span>
                            )}
                          </div>
                          <div className="flex flex-wrap items-center gap-1.5 shrink-0">
                            <StatusBadge label={stmt.evidence_status || 'Factual support requiring review'} />
                            <StatusBadge label={stmt.review_status} />
                          </div>
                        </div>

                        <div className="text-[13.5px] text-[#F4F4F5] leading-relaxed">
                          {stmt.corrected_text || stmt.statement_text}
                        </div>
                        {stmt.corrected_text && stmt.corrected_text !== stmt.statement_text && (
                          <div className="text-[11.5px] text-[#A1A1AA] italic">
                            Original generated wording: "{stmt.statement_text}"
                          </div>
                        )}

                        <div className="text-[12px] text-[#A1A1AA] flex flex-wrap items-center gap-1.5">
                          <span>Matched Evidence Span(s):</span>
                          {spans.length > 0 ? (
                            spans.map((sp, i) => (
                              <span key={i} className="px-2 py-0.5 rounded bg-[#FFB020]/10 border border-[#FFB020]/25 text-[#FFD580] italic">
                                "{sp}"
                              </span>
                            ))
                          ) : (
                            <span className="text-[#EF4444]">No verbatim span matched — human check required</span>
                          )}
                        </div>

                        {showControls ? (
                          <>
                            {editingStmt === stmt.statement_id && (
                              <div className="space-y-2" onClick={(e) => e.stopPropagation()}>
                                {stmt.field_key === 'hazard_category' && (
                                  <div className="flex flex-wrap items-center gap-1.5">
                                    <span className="text-[11px] text-[#A1A1AA] mr-1">Canonical Category:</span>
                                    {allowedCategories.map((catOpt) => {
                                      const formatted = `Assigned hazard classification: ${catOpt}.`;
                                      const isSelectedOpt =
                                        (corrections[stmt.statement_id] || '').toLowerCase().includes(catOpt.toLowerCase());
                                      const isUnc = catOpt === 'Ambiguous / unconfirmed hazard';
                                      return (
                                        <button
                                          key={catOpt}
                                          type="button"
                                          onClick={() =>
                                            setCorrections({ ...corrections, [stmt.statement_id]: formatted })
                                          }
                                          className={`px-2 py-1 rounded text-[11px] border transition-colors ${
                                            isSelectedOpt
                                              ? 'bg-[#FFB020] text-[#09090B] border-[#FFB020] font-semibold'
                                              : isUnc
                                              ? 'bg-[#FFB020]/10 text-[#FFD580] border-[#FFB020]/40 hover:bg-[#FFB020]/20'
                                              : 'bg-[#101114] text-[#D4D4D8] border-white/10 hover:border-[#FFB020]/40'
                                          }`}
                                        >
                                          {catOpt}
                                        </button>
                                      );
                                    })}
                                  </div>
                                )}
                                <textarea
                                  rows={2}
                                  value={corrections[stmt.statement_id] ?? (stmt.corrected_text || stmt.statement_text)}
                                  onChange={(e) => setCorrections({ ...corrections, [stmt.statement_id]: e.target.value })}
                                  placeholder="Enter meaningful supervisor correction..."
                                  className="w-full bg-[#101114] border border-[#FFB020]/50 rounded-lg p-2.5 text-[13px] text-[#F4F4F5]"
                                />
                              </div>
                            )}

                            <div className="flex flex-wrap items-center gap-2 pt-1" onClick={(e) => e.stopPropagation()}>
                              <input
                                aria-label={`Supervisor comment for ${readableLabel}`}
                                value={comments[stmt.statement_id] || ''}
                                onChange={(e) => setComments({ ...comments, [stmt.statement_id]: e.target.value })}
                                placeholder="Supervisor comment (optional)..."
                                className="flex-1 min-w-[180px] h-[34px] bg-[#101114] border border-white/10 rounded-lg px-3 text-[12px] text-[#F4F4F5]"
                              />
                              <div className="flex flex-wrap items-center gap-2 shrink-0">
                                <button
                                  type="button"
                                  disabled={publicDemoMode || anyBusy || sameApproved}
                                  title={publicDemoMode ? 'Disabled in read-only Public Demo mode' : sameApproved ? 'Already Approved — choose Correct or Reject to revise' : undefined}
                                  onClick={() => handleStatementAction(stmt, 'Approved')}
                                  className="h-[34px] min-w-[92px] px-3 rounded-lg bg-[#22C55E]/15 text-[#22C55E] border border-[#22C55E]/35 text-[12px] font-medium hover:bg-[#22C55E]/25 disabled:opacity-40 flex items-center justify-center gap-1"
                                >
                                  <Check className="w-3.5 h-3.5" /> {isBusy ? 'Saving...' : 'Approve'}
                                </button>
                                <button
                                  type="button"
                                  disabled={publicDemoMode || anyBusy}
                                  title={publicDemoMode ? 'Disabled in read-only Public Demo mode' : undefined}
                                  onClick={() => {
                                    if (editingStmt === stmt.statement_id) {
                                      handleStatementAction(stmt, 'Corrected');
                                    } else {
                                      setEditingStmt(stmt.statement_id);
                                    }
                                  }}
                                  className="h-[34px] min-w-[92px] px-3 rounded-lg bg-[#FFB020]/15 text-[#FFD580] border border-[#FFB020]/35 text-[12px] font-medium hover:bg-[#FFB020]/25 disabled:opacity-40 flex items-center justify-center gap-1"
                                >
                                  <Edit3 className="w-3.5 h-3.5" />
                                  {isBusy ? 'Saving...' : editingStmt === stmt.statement_id ? 'Save Edit' : 'Correct'}
                                </button>
                                <button
                                  type="button"
                                  disabled={publicDemoMode || anyBusy || sameRejected}
                                  title={publicDemoMode ? 'Disabled in read-only Public Demo mode' : sameRejected ? 'Already Rejected — choose Approve or Correct to revise' : undefined}
                                  onClick={() => handleStatementAction(stmt, 'Rejected')}
                                  className="h-[34px] min-w-[92px] px-3 rounded-lg bg-[#EF4444]/15 text-[#EF4444] border border-[#EF4444]/35 text-[12px] font-medium hover:bg-[#EF4444]/25 disabled:opacity-40 flex items-center justify-center gap-1"
                                >
                                  <X className="w-3.5 h-3.5" /> {isBusy ? 'Saving...' : 'Reject'}
                                </button>
                                {isReviewedCard && (
                                  <button
                                    type="button"
                                    disabled={publicDemoMode || anyBusy}
                                    onClick={() => {
                                      setRevisingStmtId(null);
                                      setEditingStmt(null);
                                    }}
                                    className="h-[34px] px-3 rounded-lg border border-white/15 bg-[#101114] text-[12px] text-[#A1A1AA] hover:text-[#F4F4F5] disabled:opacity-40"
                                  >
                                    Cancel
                                  </button>
                                )}
                              </div>
                            </div>
                          </>
                        ) : (
                          <div className="flex flex-wrap items-center justify-between gap-2 pt-1" onClick={(e) => e.stopPropagation()}>
                            <div className="text-[11px] text-[#A1A1AA]">
                              {stmt.reviewed_at && (
                                <>
                                  Reviewed by {stmt.reviewer_name} at {stmt.reviewed_at.replace('T', ' ').replace('Z', ' UTC')}
                                  {stmt.reviewer_comment ? ` — "${stmt.reviewer_comment}"` : ''}
                                </>
                              )}
                            </div>
                            <button
                              type="button"
                              disabled={publicDemoMode || anyBusy}
                              title={publicDemoMode ? 'Disabled in read-only Public Demo mode' : undefined}
                              onClick={() => {
                                setRevisingStmtId(stmt.statement_id);
                                setEditingStmt(null);
                              }}
                              className="h-[30px] px-3 rounded-lg border border-white/15 bg-[#101114] text-[11.5px] font-medium text-[#FFD580] hover:border-[#FFB020]/50 disabled:opacity-40 flex items-center gap-1.5"
                            >
                              <RotateCcw className="w-3 h-3" /> Revise Decision
                            </button>
                          </div>
                        )}

                        {showControls && stmt.reviewed_at && (
                          <div className="text-[11px] text-[#A1A1AA]">
                            Last reviewed by {stmt.reviewer_name} at {stmt.reviewed_at.replace('T', ' ').replace('Z', ' UTC')}
                            {stmt.reviewer_comment ? ` — "${stmt.reviewer_comment}"` : ''}
                          </div>
                        )}
                      </div>
                    );
                  };

                  return (
                    <>
                      {/* SECTION 1: Pending Safety Statements First */}
                      <div className="space-y-3">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex items-center gap-2">
                            <h3 className="font-display text-[16px] font-semibold text-[#F4F4F5]">
                              Pending Safety Statements ({pendingStmts.length} remaining)
                            </h3>
                            <span className="px-2 py-0.5 rounded-full text-[11px] font-mono bg-[#FFB020]/15 text-[#FFD580] border border-[#FFB020]/30">
                              {remainingCount} / {totalStmts} left
                            </span>
                          </div>
                          <span className="text-[11.5px] text-[#A1A1AA]">
                            Reviewed claims move to Reviewed Statements below for v{current.report_version || 1}
                          </span>
                        </div>

                        {pendingStmts.length === 0 ? (
                          <div
                            className={`rounded-xl border p-4 text-[13px] ${
                              rejectedCount > 0
                                ? 'bg-[#EF4444]/10 border-[#EF4444]/35 text-[#FCA5A5]'
                                : 'bg-[#22C55E]/10 border-[#22C55E]/35 text-[#86EFAC]'
                            }`}
                          >
                            {rejectedCount > 0
                              ? `All pending statements processed, but ${rejectedCount} statement(s) are Rejected in Reviewed Statements. Expand Reviewed Statements below and use Revise Decision to correct or re-verify before final approval.`
                              : `All ${totalStmts} safety statements have been reviewed. ${isReportApproved ? 'This report version is Supervisor Approved.' : 'Ready for Finalise Supervisor Approval below.'}`}
                          </div>
                        ) : (
                          pendingStmts.map((stmt) => renderStatementCard(stmt, false))
                        )}
                      </div>

                      {/* SECTION 2: Collapsible Reviewed Statements */}
                      {reviewedStmts.length > 0 && (
                        <div className="border border-white/10 rounded-xl bg-[#08090B]/60 overflow-hidden">
                          <button
                            type="button"
                            onClick={() => setShowReviewed((prev) => !prev)}
                            className="w-full px-4 py-3 flex flex-wrap items-center justify-between gap-2 bg-[#101114]/90 hover:bg-white/[0.03] transition-colors text-left"
                          >
                            <div className="flex items-center gap-2">
                              {showReviewed ? (
                                <ChevronDown className="w-4 h-4 text-[#FFB020]" />
                              ) : (
                                <ChevronRight className="w-4 h-4 text-[#FFB020]" />
                              )}
                              <span className="font-display text-[15px] font-semibold text-[#F4F4F5]">
                                Reviewed Statements ({reviewedStmts.length})
                              </span>
                            </div>
                            <div className="flex flex-wrap items-center gap-2 text-[11.5px] font-mono text-[#A1A1AA]">
                              <span className="text-[#22C55E]">Approved: {approvedCount}</span>
                              <span>•</span>
                              <span className="text-[#FFD580]">Corrected: {correctedCount}</span>
                              <span>•</span>
                              <span className={rejectedCount > 0 ? 'text-[#EF4444]' : 'text-[#A1A1AA]'}>
                                Rejected: {rejectedCount}
                              </span>
                            </div>
                          </button>
                          {showReviewed && (
                            <div className="p-3.5 space-y-3 border-t border-white/10">
                              {reviewedStmts.map((stmt) => renderStatementCard(stmt, true))}
                            </div>
                          )}
                        </div>
                      )}
                    </>
                  );
                })()}

                {/* Audit History cleanly placed inside scrolling body beneath claims */}
                {(() => {
                  const displayedHistory =
                    historyScope === 'selected'
                      ? current.review_history || history.filter((h) => h.incident_id === current.incident_id)
                      : history;
                  return (
                    <div className="bg-[#08090B]/85 border border-white/10 rounded-xl p-4 space-y-2.5">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2 text-[14px] font-display font-semibold text-[#FFB020]">
                          <History className="w-4 h-4" />
                          <span>
                            Supervisor Audit History ({historyScope === 'selected' ? current.incident_id : 'Global'} • {displayedHistory.length})
                          </span>
                        </div>
                        <div className="flex items-center gap-1.5 text-[11.5px]">
                          <button
                            type="button"
                            onClick={() => setHistoryScope('selected')}
                            className={`px-2.5 py-1 rounded-lg border transition-colors ${
                              historyScope === 'selected'
                                ? 'bg-[#FFB020] text-[#09090B] border-[#FFB020] font-semibold'
                                : 'bg-[#101114] text-[#A1A1AA] border-white/10 hover:text-[#F4F4F5]'
                            }`}
                          >
                            Selected Incident ({current.incident_id})
                          </button>
                          <button
                            type="button"
                            onClick={() => setHistoryScope('global')}
                            className={`px-2.5 py-1 rounded-lg border transition-colors ${
                              historyScope === 'global'
                                ? 'bg-[#FFB020] text-[#09090B] border-[#FFB020] font-semibold'
                                : 'bg-[#101114] text-[#A1A1AA] border-white/10 hover:text-[#F4F4F5]'
                            }`}
                          >
                            Global Audit Log
                          </button>
                        </div>
                      </div>
                      {displayedHistory.length === 0 ? (
                        <p className="text-[12.5px] text-[#A1A1AA]">
                          {historyScope === 'selected'
                            ? `No human review actions recorded yet for ${current.incident_id}.`
                            : 'No human review actions recorded yet.'}
                        </p>
                      ) : (
                        <div className="divide-y divide-white/[0.06] text-[12px]">
                          {displayedHistory.slice(0, 20).map((h) => {
                            const isHistoricalVersion =
                              h.incident_id === current.incident_id && Number(h.report_version || 1) !== Number(current.report_version || 1);
                            return (
                              <div key={h.id} className="flex flex-wrap justify-between py-2 gap-2">
                                <span className="text-[#D4D4D8]">
                                  <strong className="font-mono text-[#FFB020]">{h.incident_id}</strong> • Report v{h.report_version || 1}
                                  {isHistoricalVersion && (
                                    <span className="ml-1.5 px-1.5 py-0.5 rounded bg-white/5 border border-white/10 text-[10px] text-[#A1A1AA]">
                                      Prior Version
                                    </span>
                                  )}{' '}
                                  • <strong className="text-[#FFD580]">{h.statement_label || 'Action'}</strong> ({h.action_label || h.action}) •{' '}
                                  {h.previous_status} → <strong className="text-[#F4F4F5]">{h.new_status}</strong> • Reviewer: {h.reviewer_name}{' '}
                                  <span className="text-[#A1A1AA]">({h.is_automated_test ? 'Automated Test' : 'Human Review'})</span>
                                </span>
                                <span className="font-mono text-[11px] text-[#A1A1AA]">
                                  {(h.created_at || '').replace('T', ' ').replace('Z', ' UTC')}
                                </span>
                              </div>
                            );
                          })}
                        </div>
                      )}
                    </div>
                  );
                })()}
              </div>

              {/* PERSISTENT FOOTER: Mandatory Final Approval Gate (always accessible, never covers claims) */}
              <div className="shrink-0 px-4 sm:px-5 py-3.5 border-t border-white/10 bg-[#101114]/95 flex flex-wrap items-center justify-between gap-3">
                <div className="text-[12.5px] text-[#A1A1AA] leading-snug">{lockReason}</div>
                <button
                  type="button"
                  disabled={publicDemoMode || isReportApproved || submittingId === 'FINAL_APPROVE'}
                  title={publicDemoMode ? 'Final supervisor sign-off disabled in read-only Public Demo mode' : undefined}
                  onClick={handleFinalApprove}
                  className={`h-[38px] px-4 rounded-lg text-[13px] font-semibold flex items-center gap-1.5 transition-colors shrink-0 ${
                    isReportApproved
                      ? 'bg-[#22C55E]/20 text-[#22C55E] border border-[#22C55E]/40 cursor-not-allowed'
                      : allStatementsVerified
                      ? 'bg-[#22C55E] text-[#08090B] hover:bg-[#16A34A]'
                      : 'bg-[#08090B] text-[#A1A1AA] border border-white/15 hover:border-[#EF4444]/50'
                  }`}
                >
                  {isReportApproved || allStatementsVerified ? (
                    <ShieldCheck className="w-4 h-4" />
                  ) : (
                    <Lock className="w-4 h-4" />
                  )}
                  {isReportApproved
                    ? 'Supervisor Approved'
                    : submittingId === 'FINAL_APPROVE'
                    ? 'Approving...'
                    : 'Finalise Supervisor Approval'}
                </button>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
