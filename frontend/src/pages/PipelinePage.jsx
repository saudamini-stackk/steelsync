import React, { useEffect, useState } from 'react';
import {
  AlertCircle,
  ArrowRight,
  Calculator,
  CheckCircle2,
  FileCheck2,
  Filter,
  Play,
  RotateCcw,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';
import { api } from '../api';
import StatusBadge from '../components/StatusBadge';
import { JsonViewer, SteelSelect } from '../components/UI';

export default function PipelinePage({ preselectedIds, apiConfig, displayMode = 'auto', onNavigate, onStateChange, publicDemoMode = false }) {
  const [prompts, setPrompts] = useState([]);
  const [promptId, setPromptId] = useState('extraction_v3');
  const [modelName, setModelName] = useState('gemini-3.5-flash-lite');
  const [mode, setMode] = useState('deterministic_non_ai');
  const [limit, setLimit] = useState(110);
  const [skipExisting, setSkipExisting] = useState(false);
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState(null);
  const [selectedRunDetail, setSelectedRunDetail] = useState(null);
  const [savedState, setSavedState] = useState(null);
  const [error, setError] = useState(null);
  const [expandedStage, setExpandedStage] = useState('stage2');

  const refreshState = async (modeOverride = displayMode) => {
    try {
      const st = await api.pipelineState(modeOverride);
      setSavedState(st);
      if (!result && !selectedRunDetail && st.recent_runs?.length > 0) {
        const latest = await api.pipelineRunDetail(st.recent_runs[0].run_id);
        setSelectedRunDetail(latest);
      }
    } catch {
      /* ignore */
    }
  };

  useEffect(() => {
    refreshState(displayMode);
  }, [displayMode]);

  useEffect(() => {
    setError(null);
    api
      .listPrompts()
      .then((res) => {
        const ext = (res.prompts || []).filter((p) => p.category === 'extraction');
        setPrompts(ext);
        if (ext.length > 0 && !ext.some((p) => p.prompt_id === promptId)) {
          setPromptId(ext[0].prompt_id);
        }
      })
      .catch((e) => setError(`Failed to load extraction prompts: ${e.message}`));
    refreshState();
  }, []);

  useEffect(() => {
    if (apiConfig) {
      setModelName(apiConfig.fast_model || 'gemini-3.5-flash-lite');
      setMode(apiConfig.configured ? 'gemini' : 'deterministic_non_ai');
    }
  }, [apiConfig]);

  const executePipeline = async (overrideSkip = skipExisting, customIds = null) => {
    setRunning(true);
    setError(null);
    try {
      const res = await api.runPipeline({
        incident_ids: customIds || (preselectedIds?.length ? preselectedIds : null),
        prompt_id: promptId,
        model_name: modelName,
        mode,
        limit: customIds || preselectedIds?.length ? null : Number(limit),
        skip_existing: overrideSkip,
      });
      setResult(res);
      setSelectedRunDetail(res);
      await refreshState();
      if (onStateChange) onStateChange();
    } catch (e) {
      setError(e.message);
    } finally {
      setRunning(false);
    }
  };

  const inspectHistoricalRun = async (runId) => {
    setError(null);
    try {
      const detail = await api.pipelineRunDetail(runId);
      setSelectedRunDetail(detail);
      setResult(null);
    } catch (e) {
      setError(e.message);
    }
  };

  const retryFailed = () => {
    const failedIds = (activeData?.stage2?.errors || []).map((e) => e.incident_id).filter(Boolean);
    if (failedIds.length > 0) executePipeline(false, failedIds);
  };

  const isBaseline = mode === 'deterministic_non_ai';
  const activeData = result || selectedRunDetail;
  const activeDataIsBaseline = activeData?.processing_mode === 'deterministic_non_ai';
  const latestRunId = savedState?.recent_runs?.[0]?.run_id;

  const stageStatus = (id) => {
    if (running) return 'Running';
    if (!activeData) return 'Ready';
    if (id === 'stage1') return activeData.stage1?.gate_passed ? 'Passed' : 'Failed';
    if (id === 'stage2') return activeData.stage2 ? (activeData.stage2.gate_passed ? 'Passed' : 'Failed') : 'Ready';
    if (id === 'stage3') {
      if (!activeData.stage3) return 'Ready';
      if (activeData.stage3.stage3_status) return activeData.stage3.stage3_status;
      if ((activeData.stage3.unresolved_failures_count || 0) > 0 || (activeData.stage3.schema_errors || []).length > 0) return 'Failed';
      return (activeData.stage3.discrepancies || []).length > 0 ? 'Corrected by Verification Gate' : 'Passed';
    }
    if (id === 'stage4') return activeData.stage4?.generated_count > 0 ? 'Pending Supervisor Review' : 'Ready';
    return 'Ready';
  };

  const stages = [
    {
      id: 'stage1',
      num: 'STAGE 01',
      title: 'Synthetic Complaint & Incident Notes',
      icon: Filter,
      gate: 'Schema & Duplicate Gate',
      detail: activeData?.stage1
        ? `${activeData.stage1.valid_count}/${activeData.stage1.total_received} valid • ${activeData.stage1.duplicate_ids.length} duplicates`
        : 'Validates INC### IDs, shift values, note length & duplicates.',
    },
    {
      id: 'stage2',
      num: 'STAGE 02',
      title: 'Extract Cause & Details',
      icon: Sparkles,
      gate: activeDataIsBaseline ? 'Deterministic Baseline Gate' : 'Extraction + Classification Gate',
      detail: activeData?.stage2
        ? `${activeData.stage2.processed_count} completed • ${activeData.stage2.error_count} failed`
        : isBaseline
        ? 'Offline keyword rule parser (Non-AI; does not run AI prompts).'
        : 'Runs extraction prompt + classification_v1 with schema validation.',
    },
    {
      id: 'stage3',
      num: 'STAGE 03',
      title: 'Count & Verify',
      icon: Calculator,
      gate: 'Deterministic Python Check',
      detail: activeData?.stage3
        ? `${activeData.stage3.cross_shift_recurring_hazards.length} recurring • ${activeData.stage3.discrepancies.length} raw AI discrepancies${activeData.stage3.discrepancies.length > 0 ? ' (corrected by Pandas)' : ''} across ${activeData.stage3.total_records_counted ?? '—'} stored records`
        : 'Independent Pandas shift counts + ungrounded claim detection.',
    },
    {
      id: 'stage4',
      num: 'STAGE 04',
      title: 'Ranked Cause Table & Report',
      icon: FileCheck2,
      gate: 'Supervisor Checkpoint',
      detail: activeData?.stage4
        ? `${activeData.stage4.generated_count} draft reports queued for review`
        : 'Generates JSON reports & atomic statements; blocks auto-approval.',
    },
  ];

  const getStagePayload = () => {
    if (!activeData) return 'Not Recorded';
    if (expandedStage === 'stage1') return activeData.stage1 || 'Not Recorded';
    if (expandedStage === 'stage2') {
      if (!activeData.stage2) return 'Not Recorded';
      return {
        processing_mode: activeData.stage2.processing_mode,
        processed_count: activeData.stage2.processed_count,
        skipped_existing_count: activeData.stage2.skipped_existing_count,
        error_count: activeData.stage2.error_count,
        errors: activeData.stage2.errors,
        classification_stage: activeData.stage2.classification_stage || 'Not Applicable (Non-AI Baseline)',
        sample_extracted_records: (activeData.stage2.extracted_records || []).slice(0, 3),
      };
    }
    if (expandedStage === 'stage3') return activeData.stage3 || 'Not Recorded';
    if (expandedStage === 'stage4') {
      if (!activeData.stage4) return 'Not Recorded';
      return {
        generated_count: activeData.stage4.generated_count,
        sample_reports: (activeData.stage4.reports || []).slice(0, 2),
      };
    }
    return 'Not Recorded';
  };

  return (
    <div className="space-y-6">
      <div className="space-y-1">
        <h2 className="font-display text-[28px] sm:text-[30px] font-semibold tracking-tight text-[#F5F5F7]">
          Four-Stage AI Prompt Pipeline
        </h2>
        <p className="text-[14px] text-[#A1A1AA]">
          JSON Schema gates enforce contracts between stages. Deterministic baseline execution is strictly separated from Live AI.
        </p>
      </div>

      {/* Execution Configuration Glass Panel */}
      <div className="glass-panel p-5 sm:p-6 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h3 className="font-display text-[17px] font-semibold text-[#F5F5F7]">Execution Configuration</h3>
          {preselectedIds?.length > 0 && (
            <span className="px-2.5 py-1 rounded-full bg-[#FFB020]/15 border border-[#FFB020]/35 text-[#FFD580] text-[12px] font-medium">
              Batch Target: {preselectedIds.length} selected incidents
            </span>
          )}
        </div>

        {!apiConfig?.configured && (
          <div className="p-3.5 rounded-xl border border-[#FFB020]/35 bg-[#FFB020]/10 text-[13px] text-[#F5F5F7] flex items-start gap-2.5">
            <AlertCircle className="w-4 h-4 text-[#FFB020] shrink-0 mt-0.5" />
            <div>
              <strong>GEMINI_API_KEY is intentionally not configured yet.</strong> Live Gemini AI mode returns an explicit configuration error and is never simulated. Use <strong>Deterministic Rule Baseline (Non-AI)</strong> for offline pipeline verification.
            </div>
          </div>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3.5 items-end">
          <SteelSelect
            label="Execution Engine"
            value={mode}
            onChange={setMode}
            options={[
              { value: 'gemini', shortLabel: 'Live Gemini AI', label: 'Live Google Gemini AI (4-Prompt Chain)' },
              { value: 'deterministic_non_ai', shortLabel: 'Non-AI Baseline', label: 'Deterministic Rule Baseline (Non-AI)' },
            ]}
          />

          <SteelSelect
            label="Extraction Prompt Version"
            disabled={isBaseline}
            value={isBaseline ? 'na' : promptId}
            onChange={setPromptId}
            options={
              isBaseline
                ? [{ value: 'na', shortLabel: 'Not applicable', label: 'Not applicable — Deterministic Non-AI Baseline does not execute AI prompts' }]
                : prompts.map((p) => ({
                    value: p.prompt_id,
                    shortLabel: p.prompt_id.replace('extraction_', 'Extraction ').toUpperCase(),
                    label: p.name,
                  }))
            }
          />

          <SteelSelect
            label="Processing Model"
            disabled={isBaseline}
            value={isBaseline ? 'na' : modelName}
            onChange={setModelName}
            options={
              isBaseline
                ? [{ value: 'na', shortLabel: 'Not applicable', label: 'Not applicable — Non-AI Baseline uses deterministic rules' }]
                : [
                    { value: apiConfig?.fast_model || 'gemini-3.5-flash-lite', shortLabel: apiConfig?.fast_model || 'gemini-3.5-flash-lite', label: `Fast (${apiConfig?.fast_model || 'gemini-3.5-flash-lite'})` },
                    { value: apiConfig?.reasoning_model || 'gemini-3.8-flash', shortLabel: apiConfig?.reasoning_model || 'gemini-3.8-flash', label: `Reasoning / Comparison (${apiConfig?.reasoning_model || 'gemini-3.8-flash'})` },
                  ]
            }
          />

          <div>
            <label className="block text-[12px] font-medium text-[#A1A1AA] mb-1.5">Batch Size Limit</label>
            <input
              type="number"
              min={1}
              max={200}
              disabled={preselectedIds?.length > 0}
              value={limit}
              onChange={(e) => setLimit(e.target.value)}
              className="w-full h-[38px] bg-[#101114]/95 border border-white/10 rounded-lg px-3 text-[13px] text-[#F4F4F5] disabled:opacity-45"
            />
          </div>

          <button
            type="button"
            disabled={running || publicDemoMode}
            title={publicDemoMode ? 'Pipeline execution disabled in read-only Public Demo mode; viewing previously generated historical outputs.' : undefined}
            onClick={() => executePipeline()}
            className="h-[38px] px-4 rounded-lg bg-[#FFB020] text-[#08090B] text-[13px] font-semibold hover:bg-[#FFD580] disabled:opacity-50 disabled:cursor-not-allowed flex items-center justify-center gap-2 transition-colors"
          >
            <Play className="w-4 h-4 shrink-0" />
            {publicDemoMode ? 'Read-Only Demo Mode' : running ? 'Executing...' : 'Execute 4-Stage Pipeline'}
          </button>
        </div>

        <label className="inline-flex items-center gap-2 text-[12.5px] text-[#A1A1AA] cursor-pointer">
          <input type="checkbox" checked={skipExisting} onChange={(e) => setSkipExisting(e.target.checked)} />
          <span>
            <strong>Safe Batch Resume:</strong> Skip incidents already processed under the exact active engine, model, and prompt version.
          </span>
        </label>
      </div>

      {error && (
        <div className="p-4 rounded-xl border border-[#EF4444]/40 bg-[#EF4444]/10 text-[13px] text-[#EF4444]">
          Pipeline Error: {error}
        </div>
      )}

      {/* Pixel-Aligned Connected Four-Stage Cards with Centered Gutter Connectors */}
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4 xl:gap-6 items-stretch">
        {stages.map((st, idx) => {
          const Icon = st.icon;
          const status = stageStatus(st.id);
          const isSelected = expandedStage === st.id;
          return (
            <button
              key={st.id}
              type="button"
              onClick={() => setExpandedStage(st.id)}
              className={`relative text-left p-5 rounded-xl transition-all duration-150 flex flex-col h-full min-h-[222px] ${
                isSelected ? 'glass-amber' : 'glass-card-interactive'
              } ${running ? 'animate-pulse' : ''}`}
            >
              {/* Row 1: Icon + Single-line Stage Number */}
              <div className="flex items-center gap-2.5 mb-2.5">
                <div className="p-1.5 rounded-lg bg-[#FFB020]/15 border border-[#FFB020]/30 text-[#FFB020] shrink-0">
                  <Icon className="w-4 h-4" />
                </div>
                <span className="font-mono text-[12px] font-semibold tracking-wide text-[#FFB020] whitespace-nowrap">
                  {st.num}
                </span>
              </div>

              {/* Row 2: Dedicated Consistent Status Badge Row */}
              <div className="mb-3 min-h-[24px] flex items-center">
                <StatusBadge label={status} />
              </div>

              {/* Row 3: Aligned Title Block & Description */}
              <h3 className="font-display text-[15.5px] font-semibold text-[#F4F4F5] leading-snug min-h-[42px] mb-1.5">
                {st.title}
              </h3>
              <p className="text-[12.5px] text-[#A1A1AA] leading-relaxed flex-1">{st.detail}</p>

              {/* Row 4: Aligned Gate Footer */}
              <div className="pt-3 mt-4 border-t border-white/10 text-[11.5px] text-[#FFD580] flex items-center justify-between gap-2 w-full">
                <span className="truncate">Gate: {st.gate}</span>
                <span className="text-[#A1A1AA] shrink-0">{isSelected ? 'Viewing' : 'Inspect'}</span>
              </div>

              {idx < 3 && (
                <span
                  aria-hidden="true"
                  className="hidden xl:flex items-center justify-center w-6 h-6 rounded-full bg-[#08090B] border border-[#FFB020]/40 text-[#FFB020] absolute -right-[24px] top-1/2 -translate-y-1/2 z-10 pointer-events-none"
                >
                  <ArrowRight className="w-3.5 h-3.5" />
                </span>
              )}
            </button>
          );
        })}
      </div>

      {/* Selected Run Inspector */}
      {activeData && (
        <div className="glass-panel p-5 sm:p-6 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/10 pb-3.5">
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2.5">
                <span className="font-display text-[17px] font-semibold text-[#F5F5F7]">
                  Run Details {activeData.run_id ? `(${activeData.run_id})` : ''}
                </span>
                <StatusBadge
                  label={activeDataIsBaseline ? 'Deterministic Non-AI Baseline' : 'Live Gemini AI'}
                  variant={activeData.processing_mode}
                />
                {activeData.run_id && (
                  <StatusBadge
                    label={activeData.run_id === latestRunId ? 'Latest Run' : 'Historical Run'}
                    variant={activeData.run_id === latestRunId ? 'Approved' : 'Pending'}
                  />
                )}
              </div>
              <div className="text-[12px] text-[#A1A1AA] flex flex-wrap gap-x-4 gap-y-0.5">
                <span>Batch Processed: <strong className="text-[#F5F5F7]">{activeData.stage2?.processed_count ?? activeData.completed_count ?? 0}</strong></span>
                <span>Failed: <strong className="text-[#F5F5F7]">{activeData.stage2?.error_count ?? activeData.failed_count ?? 0}</strong></span>
                <span>Stage 3 Aggregate Counted: <strong className="text-[#FFD580]">{activeData.stage3?.total_records_counted ?? '—'} total stored</strong></span>
                <span>Raw AI Count Discrepancies: <strong className="text-[#FFB020]">{activeData.stage3?.discrepancies?.length ?? 0} (Corrected by Pandas: {activeData.stage3?.unresolved_failures_count === 0 ? 'All resolved' : `${activeData.stage3?.unresolved_failures_count ?? 0} unresolved`})</strong></span>
                <span>Draft Reports: <strong className="text-[#F5F5F7]">{activeData.stage4?.generated_count ?? 'Not Recorded'}</strong></span>
                {activeData.created_at && (
                  <span>
                    Timestamp: <strong className="font-mono text-[#F4F4F5]">{activeData.created_at.replace('T', ' ').replace('Z', ' UTC')}</strong>
                  </span>
                )}
              </div>
              {activeData.stage3?.run_scope_note && (
                <div className="text-[11.5px] text-[#A1A1AA] mt-1">
                  <strong className="text-[#D4D4D8]">Run Scope &amp; Audit Note:</strong> {activeData.stage3.run_scope_note} (Historical ledger entry #4 preserves the 21 discrepancies from 108-record run RUN-1B586A90 separately from the 22 discrepancies in 110-record run RUN-BB8CD1D3.)
                </div>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {activeData.stage2?.errors?.length > 0 && (
                <button
                  onClick={retryFailed}
                  className="px-3 py-1.5 rounded-lg bg-[#EF4444]/15 text-[#EF4444] border border-[#EF4444]/40 text-[12.5px] flex items-center gap-1"
                >
                  <RotateCcw className="w-3.5 h-3.5" /> Retry Failed ({activeData.stage2.errors.length})
                </button>
              )}
              <button
                onClick={() => onNavigate('review')}
                className="px-3.5 py-1.5 rounded-lg bg-[#22C55E]/15 border border-[#22C55E]/35 text-[#22C55E] text-[12.5px] font-medium hover:bg-[#22C55E]/25 flex items-center gap-1.5"
              >
                <ShieldCheck className="w-4 h-4" /> Open Supervisor Review
              </button>
            </div>
          </div>

          <div className="flex flex-wrap gap-2">
            {[
              ['stage1', 'Stage 1: Input Validation'],
              ['stage2', 'Stage 2: Extraction & Classification'],
              ['stage3', 'Stage 3: Counting & Verification'],
              ['stage4', 'Stage 4: Report Generation'],
            ].map(([id, lbl]) => (
              <button
                key={id}
                onClick={() => setExpandedStage(id)}
                className={`px-3 py-1.5 rounded-lg text-[12.5px] font-medium transition-colors ${
                  expandedStage === id
                    ? 'bg-[#FFB020] text-[#070708]'
                    : 'bg-[#0D0D10] text-[#A1A1AA] border border-white/10 hover:text-white'
                }`}
              >
                {lbl}
              </button>
            ))}
          </div>

          <JsonViewer data={getStagePayload()} maxHeight="max-h-[420px]" title={`Run ${activeData.run_id || ''} — ${expandedStage.toUpperCase()}`} />
        </div>
      )}

      {/* Historical Pipeline Runs Table */}
      <div className="glass-table-wrap p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-[13px]">
            <CheckCircle2 className="w-4 h-4 text-[#22C55E]" />
            <span>
              Stored Pipeline Runs History ({savedState?.recent_runs?.length || 0} recorded) — Click any row to load its persisted stage outputs.
            </span>
          </div>
          <button onClick={() => onNavigate('analytics')} className="text-[12.5px] text-[#FFB020] hover:underline">
            View Hazard Analytics →
          </button>
        </div>

        {savedState?.recent_runs?.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-[13px]">
              <thead className="border-b border-white/10 text-[#A1A1AA] text-[12px]">
                <tr>
                  <th className="py-2 pr-4">Run ID</th>
                  <th className="py-2 pr-4">Engine</th>
                  <th className="py-2 pr-4">Model / Prompt</th>
                  <th className="py-2 pr-4">Completed / Failed</th>
                  <th className="py-2 pr-4">Status</th>
                  <th className="py-2">Timestamp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/[0.06]">
                {savedState.recent_runs.map((r) => (
                  <tr
                    key={r.run_id}
                    onClick={() => inspectHistoricalRun(r.run_id)}
                    className={`cursor-pointer hover:bg-white/[0.04] transition-colors ${
                      activeData?.run_id === r.run_id ? 'bg-[#FFB020]/10' : ''
                    }`}
                  >
                    <td className="py-2.5 pr-4 font-mono text-[#FFB020]">
                      {r.run_id} {r.run_id === latestRunId && <span className="text-[10.5px] text-[#22C55E]">(Latest)</span>}
                    </td>
                    <td className="py-2.5 pr-4">
                      <StatusBadge
                        label={r.processing_mode === 'gemini_api' ? 'Live Gemini AI' : 'Deterministic Non-AI Baseline'}
                        variant={r.processing_mode}
                      />
                    </td>
                    <td className="py-2.5 pr-4 font-mono text-[12px] text-[#D4D4D8]">
                      {r.model_name} • {r.processing_mode === 'deterministic_non_ai' ? 'Not applicable' : r.prompt_id}
                    </td>
                    <td className="py-2.5 pr-4 tabular-nums">{r.completed_count} / {r.failed_count}</td>
                    <td className="py-2.5 pr-4">{r.status}</td>
                    <td className="py-2.5 text-[#A1A1AA] font-mono text-[11.5px] whitespace-nowrap">
                      {(r.created_at || '').replace('T', ' ').replace('Z', ' UTC')}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="text-[13px] text-[#A1A1AA]">No historical pipeline runs recorded yet.</p>
        )}
      </div>
    </div>
  );
}
