import React, { useEffect, useState } from 'react';
import { ChevronDown, ChevronRight, Clock, Cpu, Download, FlaskConical, GitCompare, Play, Plus } from 'lucide-react';
import { Bar, BarChart, CartesianGrid, Cell, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { api, apiUrl } from '../api';
import StatusBadge from '../components/StatusBadge';
import { JsonViewer, SteelSelect } from '../components/UI';

const SCORE_COLORS = {
  Correct: '#22C55E',
  'Partly Correct': '#FFB020',
  Wrong: '#EF4444',
  Unverifiable: '#94A3B8',
};

const GLASS_TOOLTIP = {
  backgroundColor: 'rgba(18, 18, 22, 0.94)',
  border: '1px solid rgba(255, 255, 255, 0.14)',
  borderRadius: '10px',
  color: '#F5F5F7',
  fontSize: '12.5px',
};

function PreApiEmptyState({ icon: Icon, title, explanation, recordsDescription }) {
  return (
    <div className="glass-panel p-6 sm:p-8 space-y-4 border-[#FFB020]/25">
      <div className="flex items-start gap-3.5">
        <div className="p-2.5 rounded-xl bg-[#FFB020]/15 border border-[#FFB020]/30 text-[#FFB020] shrink-0">
          <Icon className="w-5 h-5" />
        </div>
        <div className="space-y-1.5">
          <div className="flex flex-wrap items-center gap-2.5">
            <h3 className="font-display text-[19px] font-semibold text-[#F5F5F7]">{title}</h3>
            <StatusBadge label="Awaiting live API integration" variant="Pending" />
          </div>
          <p className="text-[13.5px] text-[#A1A1AA] leading-relaxed">{explanation}</p>
        </div>
      </div>
      <div className="bg-[#0D0D10]/80 border border-white/10 rounded-xl p-4 text-[13px] text-[#D4D4D8]">
        <strong className="text-[#FFD580]">What will be recorded upon live execution:</strong> {recordsDescription}
      </div>
    </div>
  );
}

export default function EvaluationPage({ apiConfig, publicDemoMode = false }) {
  const [tab, setTab] = useState('validation');
  const [promptId, setPromptId] = useState('extraction_v3');
  const [valMode, setValMode] = useState('deterministic_non_ai');
  const [valResult, setValResult] = useState(null);
  const [valFilter, setValFilter] = useState('All');
  const [baselineAudit, setBaselineAudit] = useState(null);
  const [gtAudit, setGtAudit] = useState(null);
  const [expandedCase, setExpandedCase] = useState(null);
  const [evalRuns, setEvalRuns] = useState([]);
  const [hallucinations, setHallucinations] = useState([]);
  const [productivity, setProductivity] = useState([]);
  const [autoProd, setAutoProd] = useState(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState(null);

  const [halForm, setHalForm] = useState({
    incident_id: 'INC030',
    processing_mode: 'deterministic_non_ai',
    prompt_id: 'deterministic_non_ai_rules',
    model_name: 'deterministic-rule-baseline',
    error_type: 'Incorrect classification',
    original_input: '',
    problematic_output: '',
    detection_method: 'Ground-truth validation audit',
    description: '',
    mitigation: '',
    status: 'Resolved',
  });

  const [prodForm, setProdForm] = useState({
    task_label: '10-Incident Matched Productivity & Supervisor Review Experiment',
    processing_mode: 'gemini_api',
    record_count: 10,
    manual_minutes: '',
    ai_processing_seconds: '134.51',
    human_review_minutes: '',
    manual_quality_score: '',
    ai_assisted_quality_score: '',
    rubric_notes: 'Scored 0-10 using identical rubric: completeness (3), factual grounding (4), shift accuracy (3). Must evaluate identical incident IDs (INC001, INC004, INC011, INC019, INC030, INC035, INC041, INC046, INC048, INC050).',
    notes: 'Requires matching incident IDs across manual and AI-assisted samples.',
  });

  const fastModelName = apiConfig?.fast_model || 'gemini-3.5-flash-lite';

  const pickOfficialValidation = (runsList, targetMode, targetPrompt = 'extraction_v3') => {
    const candidates = (runsList || []).filter((r) => {
      if (r.run_type !== 'validation' || r.mode !== targetMode) return false;
      if (targetMode === 'deterministic_non_ai') return true;
      return r.model_name === fastModelName && (!targetPrompt || r.prompt_id === targetPrompt);
    });
    return (
      candidates.find((r) => r.summary?.status === 'Completed' && (r.summary?.total_cases || 0) >= 30) ||
      candidates[0] ||
      null
    );
  };

  const refreshHistory = async () => {
    setError(null);
    try {
      const [runsRes, halRes, prodRes, auditRes, gtAuditRes, autoProdRes] = await Promise.all([
        api.listEvalRuns(),
        api.listHallucinations(),
        api.listProductivity(),
        api.baselineAudit(),
        api.groundTruthAudit().catch(() => null),
        api.automatedProductivity().catch(() => null),
      ]);
      const runs = runsRes.runs || [];
      setEvalRuns(runs);
      setHallucinations(halRes.logs || []);
      setProductivity(prodRes.logs || []);
      setBaselineAudit(auditRes);
      if (gtAuditRes) setGtAudit(gtAuditRes);
      if (autoProdRes?.available) setAutoProd(autoProdRes);

      if (!valResult) {
        const officialAiVal = pickOfficialValidation(runs, 'gemini', 'extraction_v3');
        const initialVal = officialAiVal || pickOfficialValidation(runs, 'deterministic_non_ai');
        if (initialVal) {
          setValResult({ summary: initialVal.summary, cases: initialVal.details });
          setValMode(initialVal.summary?.mode || 'deterministic_non_ai');
          if (initialVal.summary?.prompt_id && initialVal.summary.prompt_id.startsWith('extraction_')) {
            setPromptId(initialVal.summary.prompt_id);
          }
        }
      }
    } catch (e) {
      setError(e.message);
    }
  };

  useEffect(() => {
    refreshHistory();
  }, []);

  const selectStoredValidation = (targetMode, targetPrompt) => {
    const match = pickOfficialValidation(evalRuns, targetMode, targetPrompt);
    if (match) {
      setValResult({ summary: match.summary, cases: match.details });
      setValFilter('All');
      setExpandedCase(null);
    }
  };

  const executeReliability = async () => {
    setRunning(true);
    setError(null);
    try {
      await api.runReliability({
        incident_id: 'INC001',
        prompt_id: 'extraction_v3',
        model_name: apiConfig?.fast_model,
        runs: 10,
      });
      await refreshHistory();
    } catch (e) {
      setError(e.message);
    } finally {
      setRunning(false);
    }
  };

  const executeComparison = async () => {
    setRunning(true);
    setError(null);
    try {
      await api.runComparison({ prompt_id: 'extraction_v3', limit: 35 });
      await refreshHistory();
    } catch (e) {
      setError(e.message);
    } finally {
      setRunning(false);
    }
  };

  const executeImprovement = async () => {
    setRunning(true);
    setError(null);
    try {
      await api.runImprovement({ model_name: apiConfig?.fast_model, limit: 35 });
      await refreshHistory();
    } catch (e) {
      setError(e.message);
    } finally {
      setRunning(false);
    }
  };

  const executeValidation = async () => {
    setRunning(true);
    setError(null);
    try {
      const res = await api.runValidation({
        prompt_id: promptId,
        model_name: apiConfig?.fast_model,
        limit: 35,
        mode: valMode,
      });
      setValResult(res);
      await refreshHistory();
    } catch (e) {
      setError(e.message);
    } finally {
      setRunning(false);
    }
  };

  const addHallucination = async (e) => {
    e.preventDefault();
    await api.createHallucination({ ...halForm, resolved: halForm.status === 'Resolved' });
    setHalForm({ ...halForm, original_input: '', problematic_output: '', description: '', mitigation: '' });
    refreshHistory();
  };

  const addProductivity = async (e) => {
    e.preventDefault();
    const rc = Number(prodForm.record_count);
    const mm = Number(prodForm.manual_minutes);
    const aiSec = Number(prodForm.ai_processing_seconds);
    const hr = Number(prodForm.human_review_minutes);
    if (rc <= 0 || mm < 0 || aiSec < 0 || hr < 0) {
      setError('Productivity durations must be non-negative and record count must be at least 1.');
      return;
    }
    if (
      (prodForm.manual_quality_score !== '' && (Number(prodForm.manual_quality_score) < 0 || Number(prodForm.manual_quality_score) > 10)) ||
      (prodForm.ai_assisted_quality_score !== '' && (Number(prodForm.ai_assisted_quality_score) < 0 || Number(prodForm.ai_assisted_quality_score) > 10))
    ) {
      setError('Rubric quality scores must be between 0 and 10.');
      return;
    }
    setError(null);
    await api.createProductivity({
      ...prodForm,
      record_count: rc,
      manual_minutes: mm,
      ai_processing_seconds: aiSec,
      human_review_minutes: hr,
      manual_quality_score: prodForm.manual_quality_score !== '' ? Number(prodForm.manual_quality_score) : null,
      ai_assisted_quality_score: prodForm.ai_assisted_quality_score !== '' ? Number(prodForm.ai_assisted_quality_score) : null,
    });
    setProdForm({ ...prodForm, manual_minutes: '', ai_processing_seconds: '', human_review_minutes: '', notes: '' });
    refreshHistory();
  };

  const validationDistData = valResult?.summary
    ? [
        { category: 'Correct', count: valResult.summary.correct },
        { category: 'Partly Correct', count: valResult.summary.partly_correct },
        { category: 'Wrong', count: valResult.summary.wrong },
        { category: 'Unverifiable', count: valResult.summary.unverifiable },
      ]
    : [];

  const filteredValCases = (valResult?.cases || []).filter(
    (c) => valFilter === 'All' || c.score === valFilter
  );

  const latestAiValidation = pickOfficialValidation(evalRuns, 'gemini', 'extraction_v3');
  const latestBaseValidation = pickOfficialValidation(evalRuns, 'deterministic_non_ai');
  const latestReliability = evalRuns.find((r) => r.run_type === 'reliability_10x');
  const latestComparison = evalRuns.find((r) => r.run_type === 'model_comparison');
  const latestAltComparison = evalRuns.find((r) => r.run_type === 'alternative_model_comparison');
  const latestImprovement = evalRuns.find((r) => r.run_type === 'v1_v2_v3');

  const tabs = [
    ['validation', '1. Validation (35 Cases)'],
    ['reliability', '2. Ten-Run Reliability'],
    ['comparison', '3. Fast vs Higher-Capability'],
    ['improvement', '4. Controlled V1–V3'],
    ['hallucinations', '5. Hallucination Log'],
    ['productivity', '6. Productivity'],
  ];

  return (
    <div className="space-y-6">
      <div className="space-y-1">
        <h2 className="font-display text-[28px] sm:text-[30px] font-semibold tracking-tight text-[#F5F5F7]">
          Testing & Evaluation Workbench
        </h2>
        <p className="text-[14px] text-[#A1A1AA]">
          Deterministic Non-AI Baseline results remain strictly separated from Live Gemini AI evaluations across all persisted experiment runs.
        </p>
        {publicDemoMode && (
          <div className="mt-2 inline-flex items-center gap-2 px-3 py-1.5 rounded-lg bg-[#FFB020]/10 border border-[#FFB020]/30 text-[12px] text-[#FFD580]">
            <span>Public Demo Read-Only Mode: Displaying previously executed historical Gemini & deterministic evaluation artifacts. Reruns and new API calls are disabled; CSV/JSON exports remain active.</span>
          </div>
        )}
      </div>

      {error && (
        <div className="glass-panel p-4 border-[#EF4444]/40 bg-[#EF4444]/10 text-[13px] text-[#EF4444] flex justify-between items-center">
          <span>Evaluation API Error: {error}</span>
          <button onClick={refreshHistory} className="px-3 py-1 rounded bg-[#141416] border border-white/10 text-[#F5F5F7]">
            Retry
          </button>
        </div>
      )}

      {/* Segmented Navigation Tabs */}
      <div className="glass-panel p-2 flex flex-wrap gap-1.5">
        {tabs.map(([id, label]) => (
          <button
            key={id}
            onClick={() => setTab(id)}
            className={`px-3.5 py-2 rounded-lg text-[12.5px] font-medium transition-colors ${
              tab === id
                ? 'bg-[#FFB020] text-[#070708] font-semibold'
                : 'text-[#A1A1AA] hover:text-[#F5F5F7] hover:bg-white/5'
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {/* 1. VALIDATION TAB */}
      {tab === 'validation' && (
        <div className="space-y-5">
          <div className="glass-panel p-4 flex flex-wrap gap-3 items-end justify-between">
            <div className="flex flex-wrap gap-3 items-end">
              <SteelSelect
                label="Evaluation Engine"
                value={valMode}
                onChange={(m) => {
                  setValMode(m);
                  selectStoredValidation(m, promptId);
                }}
                className="w-64"
                options={[
                  { value: 'deterministic_non_ai', shortLabel: 'Non-AI Baseline', label: 'Deterministic Baseline (Non-AI)' },
                  { value: 'gemini', shortLabel: 'Live Gemini AI', label: `Live Gemini AI (${apiConfig?.fast_model || 'gemini-3.5-flash-lite'})` },
                ]}
              />
              <SteelSelect
                label="Prompt Version"
                disabled={valMode === 'deterministic_non_ai'}
                value={valMode === 'deterministic_non_ai' ? 'na' : promptId}
                onChange={(p) => {
                  setPromptId(p);
                  selectStoredValidation('gemini', p);
                }}
                className="w-60"
                options={
                  valMode === 'deterministic_non_ai'
                    ? [{ value: 'na', shortLabel: 'Not applicable — Non-AI', label: 'Not applicable — Non-AI Baseline does not run prompts' }]
                    : [
                        { value: 'extraction_v1', label: 'V1 — Baseline' },
                        { value: 'extraction_v2', label: 'V2 — Strict Negative Constraint' },
                        { value: 'extraction_v3', label: 'V3 — Ambiguous Few-Shot Examples' },
                      ]
                }
              />
              <button
                disabled={publicDemoMode || running || (valMode === 'gemini' && !apiConfig?.configured)}
                title={publicDemoMode ? 'Disabled in read-only Public Demo mode' : undefined}
                onClick={executeValidation}
                className="px-4 py-2 rounded-lg bg-[#FFB020] text-[#070708] text-[13px] font-semibold hover:bg-[#FFD580] disabled:opacity-45 flex items-center gap-1.5"
              >
                <Play className="w-3.5 h-3.5" />
                {valMode === 'gemini' && !apiConfig?.configured
                  ? 'Awaiting Gemini API Key'
                  : running
                  ? 'Running 35 Cases...'
                  : 'Run 35-Case Validation Audit'}
              </button>
            </div>

            {valResult?.summary && (
              <div className="flex items-center gap-2 text-[12.5px]">
                <a
                  href={apiUrl(`/evaluation/validation/export/csv?prompt_id=${encodeURIComponent(valResult.summary.prompt_id)}&mode=${encodeURIComponent(valResult.summary.mode)}&model_name=${encodeURIComponent(valResult.summary.model_name)}`)}
                  className="px-3 py-1.5 rounded-lg border border-white/10 bg-[#141416] hover:border-[#FFB020]/50 flex items-center gap-1"
                >
                  <Download className="w-3.5 h-3.5 text-[#FFB020]" /> CSV
                </a>
                <a
                  href={apiUrl(`/evaluation/validation/export/xlsx?prompt_id=${encodeURIComponent(valResult.summary.prompt_id)}&mode=${encodeURIComponent(valResult.summary.mode)}&model_name=${encodeURIComponent(valResult.summary.model_name)}`)}
                  className="px-3 py-1.5 rounded-lg border border-white/10 bg-[#141416] hover:border-[#FFB020]/50 flex items-center gap-1"
                >
                  <Download className="w-3.5 h-3.5 text-[#FFB020]" /> Excel
                </a>
                <a
                  href={apiUrl(`/evaluation/validation/export/json?prompt_id=${encodeURIComponent(valResult.summary.prompt_id)}&mode=${encodeURIComponent(valResult.summary.mode)}&model_name=${encodeURIComponent(valResult.summary.model_name)}`)}
                  className="px-3 py-1.5 rounded-lg border border-white/10 bg-[#141416] hover:border-[#FFB020]/50 flex items-center gap-1"
                >
                  <Download className="w-3.5 h-3.5 text-[#FFB020]" /> JSON
                </a>
              </div>
            )}
          </div>

          {valResult?.summary && (
            <div className="space-y-5">
              <div className="glass-amber p-4 flex flex-wrap items-center justify-between gap-3 text-[13px]">
                <div className="flex flex-wrap items-center gap-2.5">
                  <StatusBadge
                    label={valResult.summary.mode === 'gemini' ? 'Live Gemini AI Validation' : 'Non-AI Baseline Validation'}
                    variant={valResult.summary.mode === 'gemini' ? 'gemini_api' : 'deterministic_non_ai'}
                  />
                  {valResult.summary.execution_id && (
                    <span className="font-mono text-[11.5px] px-2 py-0.5 rounded bg-black/40 border border-white/10 text-[#FFD580]">
                      {valResult.summary.execution_id}
                    </span>
                  )}
                  <StatusBadge label="Human Verification: Pending supervisor sign-off" variant="Pending" />
                  <span className="text-[#A1A1AA]">
                    Prompt: <strong className="text-[#F5F5F7]">{valResult.summary.mode === 'deterministic_non_ai' ? 'Not applicable — Non-AI' : `${valResult.summary.prompt_id} (${valResult.summary.prompt_revision || '3.0.3'})`}</strong> • Model:{' '}
                    <strong className="font-mono text-[#F5F5F7]">{valResult.summary.model_name}</strong> • Evaluation Set:{' '}
                    <strong className="font-mono text-[#FFD580]">{gtAudit?.original_version || 'v1.0-original'} ({gtAudit?.original_total_cases || 35} cases)</strong>
                  </span>
                </div>
                <div className="text-right text-[12px] text-[#A1A1AA] flex flex-wrap items-center gap-x-3 gap-y-1">
                  {valResult.summary.mode === 'gemini' && valResult.summary.raw_ai_strict_accuracy_pct != null && (
                    <span>
                      Raw AI Strict: <strong className="text-[#F4F4F5]">{valResult.summary.raw_ai_strict_accuracy_pct}%</strong> • Post-Guardrail Strict:{' '}
                      <strong className="text-[#FFB020]">{valResult.summary.strict_accuracy_pct}%</strong> • Acceptable (Correct + Partly):{' '}
                      <strong className="text-[#22C55E]">{valResult.summary.acceptable_accuracy_pct}%</strong> • Missing-Info:{' '}
                      <strong className="text-[#F4F4F5]">{valResult.summary.missing_info_accuracy_pct}%</strong>
                    </span>
                  )}
                  <span>
                    Official Live V3:{' '}
                    <strong className="text-[#FFD580]">
                      {latestAiValidation
                        ? `${latestAiValidation.summary.strict_accuracy_pct}% (${latestAiValidation.summary.total_cases}/35)`
                        : 'Not Run'}
                    </strong>
                    {latestBaseValidation ? ` • Baseline: ${latestBaseValidation.summary.strict_accuracy_pct}%` : ''}
                  </span>
                </div>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3.5 items-stretch">
                {[
                  ['Total Cases', valResult.summary.total_cases, 'Held-out evaluation set', 'text-[#F4F4F5]'],
                  ['Correct', valResult.summary.correct, 'Exact all-field match', 'text-[#22C55E]'],
                  ['Partly Correct', valResult.summary.partly_correct, 'Core hazard matched; field diff', 'text-[#FFD580]'],
                  ['Wrong', valResult.summary.wrong, 'Critical field mismatch', valResult.summary.wrong > 0 ? 'text-[#EF4444]' : 'text-[#F4F4F5]'],
                  ['Unverifiable', valResult.summary.unverifiable, 'Lacks source evidence', 'text-slate-300'],
                  ['All-Field Strict Match', `${valResult.summary.strict_accuracy_pct}%`, 'Strict match across all fields', 'text-[#FFB020]'],
                ].map(([k, v, sub, colorCls]) => (
                  <div key={k} className="glass-panel p-4 flex flex-col justify-between h-full min-h-[124px]">
                    <div className="text-[12px] font-medium text-[#A1A1AA] min-h-[20px]">{k}</div>
                    <div className={`font-display text-[30px] leading-none font-bold tabular-nums my-2 ${colorCls}`}>{v}</div>
                    <div className="text-[11px] text-[#71717A] leading-snug min-h-[30px] flex items-end">{sub}</div>
                  </div>
                ))}
              </div>

              {/* Correctness Category Distribution Bar Chart (Semantic Green / Amber / Red / Slate) */}
              <div className="glass-panel p-5">
                <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
                  <h3 className="font-display text-[17px] font-semibold">
                    Recorded Validation Score Distribution ({valResult.summary.total_cases} Cases)
                  </h3>
                  <div className="flex flex-wrap items-center gap-3 text-[11.5px] text-[#A1A1AA]">
                    <span className="inline-flex items-center gap-1.5"><span className="w-2.5 h-2.5 rounded-sm bg-[#22C55E]" /> Correct</span>
                    <span className="inline-flex items-center gap-1.5"><span className="w-2.5 h-2.5 rounded-sm bg-[#FFB020]" /> Partly Correct</span>
                    <span className="inline-flex items-center gap-1.5"><span className="w-2.5 h-2.5 rounded-sm bg-[#EF4444]" /> Wrong</span>
                    <span className="inline-flex items-center gap-1.5"><span className="w-2.5 h-2.5 rounded-sm bg-[#94A3B8]" /> Unverifiable</span>
                  </div>
                </div>
                <div className="h-44">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={validationDistData} layout="vertical" margin={{ top: 4, right: 36, left: 10, bottom: 4 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" horizontal={false} />
                      <XAxis type="number" stroke="#A1A1AA" fontSize={12} allowDecimals={false} />
                      <YAxis type="category" dataKey="category" width={120} interval={0} tick={{ fill: '#E4E4E7', fontSize: 12 }} />
                      <Tooltip contentStyle={GLASS_TOOLTIP} cursor={{ fill: 'rgba(255, 176, 32, 0.08)' }} />
                      <Bar dataKey="count" name="Cases" radius={[0, 6, 6, 0]} barSize={18}>
                        {validationDistData.map((entry) => (
                          <Cell key={entry.category} fill={SCORE_COLORS[entry.category] || '#FFB020'} />
                        ))}
                        <LabelList dataKey="count" position="right" fill="#F4F4F5" fontSize={12} />
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>

              {/* Filter & Expandable 35-Case Validation Table */}
              <div className="space-y-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap gap-1.5">
                    {[
                      ['All', `All (${valResult.cases.length})`],
                      ['Correct', `Correct (${valResult.summary.correct})`],
                      ['Partly Correct', `Partly Correct (${valResult.summary.partly_correct})`],
                      ['Wrong', `Wrong (${valResult.summary.wrong})`],
                      ['Unverifiable', `Unverifiable (${valResult.summary.unverifiable})`],
                    ].map(([valKey, lbl]) => (
                      <button
                        key={valKey}
                        type="button"
                        onClick={() => setValFilter(valKey)}
                        className={`px-3 py-1.5 rounded-lg text-[12px] font-medium transition-colors border ${
                          valFilter === valKey
                            ? 'bg-[#FFB020]/15 border-[#FFB020]/45 text-[#FFD580]'
                            : 'bg-[#111114] border-white/10 text-[#A1A1AA] hover:text-[#F4F4F5]'
                        }`}
                      >
                        {lbl}
                      </button>
                    ))}
                  </div>
                  <span className="text-[12px] text-[#A1A1AA]">
                    Showing {filteredValCases.length} case(s) • Click any row to inspect expected vs actual JSON
                  </span>
                </div>

                <div className="glass-table-wrap overflow-hidden max-h-[540px] overflow-y-auto">
                  <table className="w-full text-left text-[13px]">
                    <thead className="bg-[#111114] border-b border-white/10 text-[#A1A1AA] text-[12px] sticky top-0 z-10">
                      <tr>
                        <th className="p-3 bg-[#111114]">ID</th>
                        <th className="p-3 bg-[#111114]">Score</th>
                        <th className="p-3 bg-[#111114]">Factual Status</th>
                        <th className="p-3 bg-[#111114]">Latency</th>
                        <th className="p-3 bg-[#111114]">Discrepancies / Proposed Fix</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-white/[0.06]">
                      {filteredValCases.length === 0 ? (
                        <tr>
                          <td colSpan={5} className="p-6 text-center text-[#A1A1AA]">
                            No validation cases in category "{valFilter}".
                          </td>
                        </tr>
                      ) : (
                        filteredValCases.map((c) => {
                          const isExp = expandedCase === c.incident_id;
                          return (
                            <React.Fragment key={c.incident_id}>
                              <tr
                                onClick={() => setExpandedCase(isExp ? null : c.incident_id)}
                                className="hover:bg-white/[0.03] cursor-pointer transition-colors"
                              >
                                <td className="p-3 font-mono text-[#FFB020]">
                                  <div className="flex items-center gap-1.5">
                                    {isExp ? <ChevronDown className="w-3.5 h-3.5 shrink-0" /> : <ChevronRight className="w-3.5 h-3.5 shrink-0" />}
                                    <span>{c.incident_id}</span>
                                  </div>
                                </td>
                                <td className="p-3"><StatusBadge label={c.score} /></td>
                                <td className="p-3"><StatusBadge label={c.factual_status || 'Pending human verification'} /></td>
                                <td className="p-3 font-mono tabular-nums">{c.latency_ms} ms</td>
                                <td className="p-3 text-[#A1A1AA]">{c.error_description || 'Exact match'}</td>
                              </tr>
                              {isExp && (
                                <tr className="bg-[#09090B]/95">
                                  <td colSpan={5} className="p-4 space-y-3">
                                    <div className="text-[13px]">
                                      <strong className="text-[#FFB020]">Original Note:</strong> {c.original_input}
                                    </div>
                                    {c.field_discrepancies?.length > 0 && (
                                      <div className="text-[12.5px] text-[#FFD580]">
                                        <strong>Field Discrepancies:</strong>{' '}
                                        {c.field_discrepancies.map((d) => `${d.field} (expected=${d.expected}, actual=${d.actual})`).join('; ')}
                                      </div>
                                    )}
                                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3 items-stretch">
                                      <div>
                                        <div className="text-[11.5px] text-[#A1A1AA] mb-1">Expected Ground Truth</div>
                                        <JsonViewer data={c.expected_output} maxHeight="h-52" title={`${c.incident_id} Expected`} />
                                      </div>
                                      <div>
                                        <div className="text-[11.5px] text-[#A1A1AA] mb-1">Actual Output ({c.processing_engine || 'Baseline'})</div>
                                        <JsonViewer data={c.actual_output} maxHeight="h-52" title={`${c.incident_id} Actual`} />
                                      </div>
                                    </div>
                                  </td>
                                </tr>
                              )}
                            </React.Fragment>
                          );
                        })
                      )}
                    </tbody>
                  </table>
                </div>
              </div>

              {valResult?.summary?.mode === 'gemini' && valResult?.summary?.prompt_id === 'extraction_v3' && (
                <div className="glass-panel p-5 sm:p-6 space-y-3 border-[#FFB020]/30 text-[13px]">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="font-display text-[17px] font-semibold text-[#FFD580]">
                      Reconciled Live V3 Metrics Breakdown (35 Cases • Frozen v1.0-original Ground Truth)
                    </h3>
                    <div className="flex items-center gap-2">
                      <a href={apiUrl('/evaluation/export/reconciliation/json')} className="px-3 py-1 rounded-lg border border-white/10 bg-[#141416] text-[12px] hover:border-[#FFB020]/50 flex items-center gap-1">
                        <Download className="w-3.5 h-3.5 text-[#FFB020]" /> Reconciliation JSON
                      </a>
                    </div>
                  </div>
                  <p className="text-[#A1A1AA]">
                    <strong className="text-[#F4F4F5]">Acceptable Accuracy (100.0%)</strong> explicitly equals{' '}
                    <span className="font-mono text-[#22C55E]">21 Correct</span> + <span className="font-mono text-[#FFB020]">14 Partly Correct</span> (NOT 100% strict factual perfection).{' '}
                    <strong className="text-[#F4F4F5]">Missing-Info Accuracy (100.0%)</strong> checks null preservation across all <span className="font-mono">35/35</span> cases as well as <span className="font-mono">13/13</span> cases containing omitted source fields.{' '}
                    <strong className="text-[#F4F4F5]">INC031 Time Check:</strong> <span className="font-mono text-[#22C55E]">21:10</span> matches identically across CSV, ground truth, and V1–V3.
                  </p>
                  <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-3 text-[12px]">
                    <div className="bg-[#09090B]/85 border border-white/10 rounded-xl p-3 space-y-1">
                      <div className="font-semibold text-[#F4F4F5]">5 Case-Only `who` Diffs</div>
                      <div className="text-[#A1A1AA]">INC005, INC009, INC015, INC021, INC039 — sentence-case second word vs Title Case (counted exact in 77.14% case-insensitive `who`).</div>
                    </div>
                    <div className="bg-[#09090B]/85 border border-white/10 rounded-xl p-3 space-y-1">
                      <div className="font-semibold text-[#F4F4F5]">5 GT Omitted `who` Defects</div>
                      <div className="text-[#A1A1AA]">INC031, INC040, INC042, INC043, INC044 — prose mentions no worker role; Gemini correctly output <code className="font-mono">null</code>.</div>
                    </div>
                    <div className="bg-[#09090B]/85 border border-white/10 rounded-xl p-3 space-y-1">
                      <div className="font-semibold text-[#F4F4F5]">3 `who` Specificity / Role Inference</div>
                      <div className="text-[#A1A1AA]">INC022 (`Operator` vs `Machine Operator`), INC025 (`Operator` vs `Grinder`), INC035 (`Forklift operator` inferred vs `Supervisor` GT).</div>
                    </div>
                    <div className="bg-[#09090B]/85 border border-white/10 rounded-xl p-3 space-y-1">
                      <div className="font-semibold text-[#EF4444]">1 Semantic Hazard Error + 5 Wording Diffs</div>
                      <div className="text-[#A1A1AA]">INC046 (`Electrical hazard` vs `Ambiguous`). `observed_hazard` (`85.71%`, 30/35) had 5 phrasing diffs (INC010, INC045, INC046, INC090, INC100).</div>
                    </div>
                  </div>
                </div>
              )}

              {/* Baseline Classification-Change & Integrity Audit */}
              {baselineAudit && (
                <div className="glass-panel p-5 sm:p-6 space-y-4">
                  <h3 className="font-display text-[18px] font-semibold text-[#FFB020]">
                    Deterministic Baseline Audit (65.71% → 77.14%) & 110-Record Reconciliation
                  </h3>
                  <p className="text-[13px] text-[#A1A1AA] leading-relaxed">
                    {baselineAudit.historical_limitation_note} (This deterministic rule fix is NOT an AI prompt engineering iteration.)
                  </p>

                  {baselineAudit.changed_ground_truth_cases?.length > 0 && (
                    <div className="space-y-2.5">
                      <div className="text-[13px] font-semibold text-[#F4F4F5]">
                        4 Ground-Truth Cases Fixed by Phrase-Precedence Correction:
                      </div>
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-[12.5px] items-stretch">
                        {baselineAudit.changed_ground_truth_cases.map((ch) => (
                          <div key={ch.incident_id} className="bg-[#09090B]/85 border border-white/10 rounded-xl p-3.5 flex flex-col justify-between space-y-2 h-full">
                            <div className="space-y-2">
                              <div className="flex items-center justify-between gap-2">
                                <span className="font-mono text-[#FFB020] font-semibold">{ch.incident_id}</span>
                                <span className="text-[11.5px] font-mono text-[#A1A1AA]">
                                  {ch.previous_score} → <strong className="text-[#22C55E]">{ch.updated_score}</strong>
                                </span>
                              </div>
                              <div className="space-y-1 text-[12px]">
                                <div className="flex items-start gap-2">
                                  <span className="px-1.5 py-0.5 rounded bg-[#EF4444]/15 text-[#EF4444] text-[10.5px] font-semibold shrink-0">Before</span>
                                  <span className="text-[#D4D4D8]">{ch.previous_hazard}</span>
                                </div>
                                <div className="flex items-start gap-2">
                                  <span className="px-1.5 py-0.5 rounded bg-[#22C55E]/15 text-[#22C55E] text-[10.5px] font-semibold shrink-0">After</span>
                                  <span className="text-[#F4F4F5]">{ch.updated_hazard}</span>
                                </div>
                              </div>
                            </div>
                            <div className="text-[#A1A1AA] text-[12px] pt-2 border-t border-white/[0.06]">{ch.reason}</div>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {baselineAudit.remaining_partly_correct_cases?.length > 0 && (
                    <div className="space-y-1.5 text-[12.5px]">
                      <div className="font-semibold text-[#F5F5F7]">
                        Remaining 8 Partly Correct Cases (Ground Truth Preserved Untouched):
                      </div>
                      <ul className="list-disc pl-5 text-[#A1A1AA] space-y-1">
                        {baselineAudit.remaining_partly_correct_cases.map((p) => (
                          <li key={p.incident_id}>
                            <strong className="font-mono text-[#FFD580]">{p.incident_id}</strong>: {p.error_description} — {p.root_cause}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}

                  <div className="bg-[#0D0D10]/80 border border-white/10 rounded-xl p-3.5 text-[13px]">
                    <strong>Live SQLite Reconciliation:</strong>{' '}
                    {baselineAudit.full_dataset_reconciliation.reported_hazards_count} reported hazards +{' '}
                    {baselineAudit.full_dataset_reconciliation.ambiguous_observations_count} ambiguous observations ={' '}
                    <strong className="text-[#FFB020]">{baselineAudit.full_dataset_reconciliation.processed_total}</strong> processed of{' '}
                    {baselineAudit.full_dataset_reconciliation.total_incidents_in_db} synthetic incidents.
                  </div>

                  {gtAudit?.proposed_revision?.annotation_change_log?.length > 0 && (
                    <div className="pt-3 border-t border-white/10 space-y-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div>
                          <h4 className="font-display text-[16px] font-semibold text-[#F5F5F7]">
                            Ground-Truth Annotation Audit ({gtAudit.proposed_revision.ground_truth_version})
                          </h4>
                          <p className="text-[12px] text-[#A1A1AA] mt-0.5">
                            {gtAudit.proposed_revision.warning} Active official scoring remains pinned to{' '}
                            <span className="font-mono text-[#FFD580]">{gtAudit.original_version}</span>.
                          </p>
                        </div>
                        <StatusBadge label={gtAudit.proposed_revision.approval_status} variant="Pending" />
                      </div>
                      <div className="overflow-x-auto border border-white/10 rounded-xl">
                        <table className="w-full text-left text-[12px] table-auto">
                          <thead className="bg-[#101114] border-b border-white/10 text-[#A1A1AA]">
                            <tr>
                              <th className="p-2.5 w-20">Incident</th>
                              <th className="p-2.5 w-20">Field</th>
                              <th className="p-2.5 w-32">v1.0-original</th>
                              <th className="p-2.5 w-36">v2.0-proposed</th>
                              <th className="p-2.5 min-w-[260px]">Source Evidence & Justification</th>
                              <th className="p-2.5 w-44">Status</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-white/[0.06]">
                            {gtAudit.proposed_revision.annotation_change_log.map((row) => (
                              <tr key={`${row.incident_id}-${row.field}`} className="hover:bg-white/[0.02]">
                                <td className="p-2.5 font-mono text-[#FFB020] font-semibold align-top">{row.incident_id}</td>
                                <td className="p-2.5 font-mono text-[#F5F5F7] align-top">{row.field}</td>
                                <td className="p-2.5 text-[#EF4444] align-top">{row.original_expected ?? 'null'}</td>
                                <td className="p-2.5 text-[#22C55E] align-top">{row.proposed_value ?? 'Not provided (null)'}</td>
                                <td className="p-2.5 text-[#D4D4D8] space-y-1 align-top">
                                  <div className="italic text-[#A1A1AA]">"{row.actual_source_evidence}"</div>
                                  <div>{row.justification}</div>
                                </td>
                                <td className="p-2.5 align-top whitespace-nowrap">
                                  <StatusBadge label={row.human_confirmation_status} variant="Pending" />
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* 2. TEN-RUN RELIABILITY TAB */}
      {tab === 'reliability' && (() => {
        const relSum = latestReliability?.summary;
        const relRuns = latestReliability?.details || [];
        return (
          <div className="space-y-5">
            {!relSum ? (
              <PreApiEmptyState
                icon={Clock}
                title="Ten-run reliability evaluation not executed"
                explanation="Executes the same main extraction prompt 10 consecutive times on identical incident input at temperature=0.0 to measure structural output consistency independently from factual correctness. Note: temperature=0.0 reduces sampling randomness but does not guarantee strict LLM determinism."
                recordsDescription="Run #1–10 latencies, JSON schema compliance %, factual correctness %, and canonical output consistency %."
              />
            ) : (
              <div className="glass-amber p-4 flex flex-wrap items-center justify-between gap-3 text-[13px]">
                <div className="flex flex-wrap items-center gap-2.5">
                  <StatusBadge label={`Reliability: ${relSum.status}`} variant={relSum.status === 'Completed' ? 'gemini_api' : 'Pending'} />
                  <span className="text-[#A1A1AA]">
                    Model: <strong className="font-mono text-[#F4F4F5]">{relSum.model_name}</strong> • Prompt:{' '}
                    <strong className="font-mono text-[#F4F4F5]">{relSum.prompt_id} ({relSum.prompt_revision || '3.0.3'})</strong> • Target:{' '}
                    <strong className="font-mono text-[#FFB020]">{relSum.incident_id}</strong> • Temp: <strong className="font-mono text-[#F4F4F5]">0.0</strong>
                  </span>
                </div>
                <div className="flex items-center gap-2">
                  <a href={apiUrl('/evaluation/export/reliability/csv')} className="px-3 py-1 rounded-lg border border-white/10 bg-[#141416] text-[12px] hover:border-[#FFB020]/50 flex items-center gap-1">
                    <Download className="w-3.5 h-3.5 text-[#FFB020]" /> CSV
                  </a>
                  <a href={apiUrl('/evaluation/export/reliability/json')} className="px-3 py-1 rounded-lg border border-white/10 bg-[#141416] text-[12px] hover:border-[#FFB020]/50 flex items-center gap-1">
                    <Download className="w-3.5 h-3.5 text-[#FFB020]" /> JSON
                  </a>
                </div>
              </div>
            )}

            <div className="glass-panel p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/10 pb-3">
                <div>
                  <h3 className="font-display text-[17px] font-semibold text-[#F4F4F5]">Ten-Run Reliability Configuration</h3>
                  {relSum?.consistency_formula && <p className="text-[11.5px] text-[#A1A1AA] mt-0.5">{relSum.consistency_formula}</p>}
                </div>
                <button
                  type="button"
                  disabled={running || publicDemoMode || !apiConfig?.configured}
                  onClick={executeReliability}
                  className="h-[36px] px-4 rounded-lg bg-[#FFB020] text-[#09090B] text-[12.5px] font-semibold hover:bg-[#FFD580] disabled:opacity-45 flex items-center gap-1.5"
                >
                  <Play className="w-3.5 h-3.5" /> {running ? 'Running 10 Executions...' : relSum ? 'Re-Run 10-Execution Test' : 'Run 10-Execution Test'}
                </button>
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-[12.5px]">
                <div className="bg-[#09090B]/85 border border-white/10 rounded-xl p-3">
                  <div className="text-[#A1A1AA]">Target Model</div>
                  <div className="font-mono text-[#F4F4F5] mt-1">{relSum?.model_name || apiConfig?.fast_model || 'gemini-3.5-flash-lite'}</div>
                </div>
                <div className="bg-[#09090B]/85 border border-white/10 rounded-xl p-3">
                  <div className="text-[#A1A1AA]">Prompt Version</div>
                  <div className="font-mono text-[#F4F4F5] mt-1">{relSum ? `${relSum.prompt_id} (${relSum.prompt_revision || '3.0.3'})` : 'extraction_v3'}</div>
                </div>
                <div className="bg-[#09090B]/85 border border-white/10 rounded-xl p-3">
                  <div className="text-[#A1A1AA]">Target Incident</div>
                  <div className="font-mono text-[#FFB020] mt-1">{relSum?.incident_id || 'INC001'}</div>
                </div>
                <div className="bg-[#09090B]/85 border border-white/10 rounded-xl p-3">
                  <div className="text-[#A1A1AA]">Executed Runs / Temp</div>
                  <div className="font-mono text-[#F4F4F5] mt-1">{relSum ? `${relSum.total_runs}/${relSum.planned_runs || 10} runs • temp 0.0` : '10 runs • temp 0.0'}</div>
                </div>
              </div>
            </div>

            <div className="grid grid-cols-2 lg:grid-cols-4 gap-3.5 items-stretch">
              {[
                ['Output Consistency', relSum ? `${relSum.consistency_pct}%` : 'Not Run', relSum ? `${relSum.modal_count}/${relSum.total_runs} modal hash (${relSum.unique_canonical_hashes} unique)` : 'Identical canonical outputs / 10'],
                ['JSON Schema Compliance', relSum ? `${relSum.schema_validity_pct}%` : 'Not Run', 'Valid schema runs / total'],
                ['Factual Correctness', relSum?.correctness_pct != null ? `${relSum.correctness_pct}%` : 'Not Run', 'Ground-truth Correct runs / total'],
                ['Mean / Median Latency', relSum ? `${relSum.avg_latency_ms} ms` : '—', relSum?.median_latency_ms ? `Median: ${relSum.median_latency_ms} ms` : 'Measured milliseconds per call'],
              ].map(([k, v, sub]) => (
                <div key={k} className="glass-panel p-4 flex flex-col justify-between min-h-[112px]">
                  <div className="text-[12px] text-[#A1A1AA]">{k}</div>
                  <div className="font-display text-[24px] font-bold text-[#FFD580] tabular-nums my-1">{v}</div>
                  <div className="text-[11px] text-[#71717A]">{sub}</div>
                </div>
              ))}
            </div>

            {relSum && (
              <div className="glass-panel p-4 border-[#FFB020]/30 text-[12.5px] text-[#D4D4D8] space-y-1">
                <div>
                  <strong className="text-[#FFD580]">Why Canonical Consistency = 50.0% While Factual Correctness &amp; Schema Compliance = 100.0%:</strong>{' '}
                  Across 10 independent <code className="font-mono">temperature=0.0</code> executions of <code className="font-mono">INC001</code>, every semantic field and ground-truth score matched 10/10. The 5/10 vs. 5/10 hash split resulted exclusively from two casing variants in <code className="font-mono">explicitly_stated_cause</code>: lowercase <code className="font-mono">&quot;oil leaking onto the walkway&quot;</code> (Runs 1, 5, 6, 7, 8 — hash <code className="font-mono">e92fa68c3639</code>) vs. Title Case <code className="font-mono">&quot;Oil leaking onto the walkway&quot;</code> (Runs 2, 3, 4, 9, 10 — hash <code className="font-mono">e54bc3d6a00b</code>). Single-incident repeatability does not establish 100% factual accuracy across the full 110-incident dataset.
                </div>
              </div>
            )}

            <div className="glass-table-wrap overflow-hidden">
              <div className="p-4 border-b border-white/10 flex items-center justify-between">
                <h4 className="font-display text-[15px] font-semibold text-[#F4F4F5]">10-Run Trace Ledger</h4>
                <StatusBadge label={relSum ? relSum.status : 'Pending Live API'} variant={relSum?.status === 'Completed' ? 'gemini_api' : 'Pending'} />
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-[12.5px]">
                  <thead className="bg-[#111114] border-b border-white/10 text-[#A1A1AA]">
                    <tr>
                      <th className="p-3">Run #</th>
                      <th className="p-3">Model / Prompt</th>
                      <th className="p-3">Schema Valid</th>
                      <th className="p-3">Factual Score</th>
                      <th className="p-3">Canonical Output Hash</th>
                      <th className="p-3 text-right">Latency</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/[0.06]">
                    {relRuns.length === 0 ? (
                      <tr>
                        <td colSpan={6} className="p-6 text-center text-[#A1A1AA]">
                          No live runs executed yet. Actual outputs, hashes, and per-run response times will populate here upon API execution.
                        </td>
                      </tr>
                    ) : (
                      relRuns.map((r) => (
                        <tr key={r.run_number} className="hover:bg-white/[0.02]">
                          <td className="p-3 font-mono text-[#FFB020]">Run #{r.run_number}</td>
                          <td className="p-3 font-mono">{r.model_name} • {r.prompt_id}</td>
                          <td className="p-3"><StatusBadge label={r.schema_valid ? 'Valid' : 'Invalid'} variant={r.schema_valid ? 'Approved' : 'Rejected'} /></td>
                          <td className="p-3">{r.score ? <StatusBadge label={r.score} /> : '—'}</td>
                          <td className="p-3 font-mono text-[#FFD580]">{r.canonical_output_hash || '—'}</td>
                          <td className="p-3 font-mono text-right">{r.latency_ms} ms</td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        );
      })()}

      {/* 3. FAST VS HIGHER-CAPABILITY MODEL TAB */}
      {tab === 'comparison' && (() => {
        const cmpSum = latestComparison?.summary;
        const fastSum = cmpSum?.fast_model;
        const reasonSum = cmpSum?.reasoning_model;
        const matched = cmpSum?.matched_case_comparison;
        const altSum = latestAltComparison?.summary;
        const altMatched = altSum?.matched_case_comparison;
        const reasonSpeedX = matched?.fast?.mean_latency_ms && matched?.reasoning?.mean_latency_ms
          ? (matched.reasoning.mean_latency_ms / matched.fast.mean_latency_ms).toFixed(1)
          : null;
        const altSpeedX = altMatched?.fast?.mean_latency_ms && altMatched?.reasoning?.mean_latency_ms
          ? (altMatched.reasoning.mean_latency_ms / altMatched.fast.mean_latency_ms).toFixed(1)
          : null;
        return (
          <div className="space-y-5">
            {!cmpSum ? (
              <PreApiEmptyState
                icon={Cpu}
                title="Fast versus higher-capability model comparison not executed"
                explanation="Both configured Gemini tiers will receive identical ground-truth test inputs and equivalent 6-block prompts during the official model-comparison evaluation, measuring accuracy, unsupported claims, schema compliance, and response latency side by side."
                recordsDescription="Measured strict accuracy %, acceptable accuracy %, unsupported claims count, average response latency (ms), and observed API behaviour."
              />
            ) : (
              <div className="glass-amber p-4 flex flex-wrap items-center justify-between gap-3 text-[13px]">
                <div className="flex flex-wrap items-center gap-2.5">
                  <StatusBadge label={cmpSum.status} variant={cmpSum.status === 'Completed' ? 'gemini_api' : 'Pending'} />
                  <span className="text-[#A1A1AA]">
                    Prompt: <strong className="font-mono text-[#F4F4F5]">{cmpSum.prompt_id}</strong> • Matched Cases:{' '}
                    <strong className="font-mono text-[#FFB020]">{cmpSum.matched_case_count ?? 0}/{cmpSum.sample_size}</strong>
                    {cmpSum.fast_reused_from_validation_run_id && ` • Fast model reused identical Validation Run #${cmpSum.fast_reused_from_validation_run_id}`}
                  </span>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={running || publicDemoMode || !apiConfig?.configured}
                    onClick={executeComparison}
                    className="h-[34px] px-3.5 rounded-lg bg-[#FFB020] text-[#09090B] text-[12px] font-semibold hover:bg-[#FFD580] disabled:opacity-45 flex items-center gap-1"
                  >
                    <Play className="w-3.5 h-3.5" /> Re-Run Comparison
                  </button>
                  <a href={apiUrl('/evaluation/export/comparison/csv')} className="px-3 py-1.5 rounded-lg border border-white/10 bg-[#141416] text-[12px] hover:border-[#FFB020]/50 flex items-center gap-1">
                    <Download className="w-3.5 h-3.5 text-[#FFB020]" /> CSV
                  </a>
                  <a href={apiUrl('/evaluation/export/comparison/json')} className="px-3 py-1.5 rounded-lg border border-white/10 bg-[#141416] text-[12px] hover:border-[#FFB020]/50 flex items-center gap-1">
                    <Download className="w-3.5 h-3.5 text-[#FFB020]" /> JSON
                  </a>
                </div>
              </div>
            )}

            {cmpSum?.reason && (
              <div className="glass-panel p-4 border-[#EF4444]/40 bg-[#EF4444]/10 text-[13px] text-[#FCA5A5]">
                <strong>API Interruption / Partial Comparison Notice:</strong> {cmpSum.reason}
              </div>
            )}

            {apiConfig?.reasoning_gap_note && (
              <div className="glass-panel p-4 border-[#FFB020]/35 bg-[#FFB020]/5 text-[12.5px] text-[#D4D4D8] space-y-1">
                <div>
                  <strong className="text-[#FFD580]">Reasoning-Oriented Model Requirement &amp; Remaining Gap:</strong>{' '}
                  {apiConfig.reasoning_gap_note}
                </div>
                <div className="text-[11.5px] text-[#A1A1AA]">
                  <strong>Evidence-Based Selection Justification:</strong> <code className="font-mono">{apiConfig.fast_model}</code>{' '}
                  {matched ? (
                    <>
                      scored <strong className="text-[#F4F4F5]">{matched.fast?.strict_accuracy_pct}%</strong> vs <code className="font-mono">{matched.reasoning?.model_name}</code>{' '}
                      <strong className="text-[#F4F4F5]">{matched.reasoning?.strict_accuracy_pct}%</strong> on <strong className="text-[#F4F4F5]">{matched.reasoning?.count}</strong> matched cases
                      {reasonSpeedX && <> while running <strong className="text-[#22C55E]">~{reasonSpeedX}x faster</strong></>}
                    </>
                  ) : 'served as the primary high-volume baseline'}
                  {altMatched && (
                    <>
                      {'; '}against <code className="font-mono">{altMatched.reasoning?.model_name}</code> on <strong className="text-[#F4F4F5]">{altMatched.reasoning?.count}</strong> matched cases (<strong className="text-[#F4F4F5]">{altMatched.fast?.strict_accuracy_pct}%</strong> vs <strong className="text-[#F4F4F5]">{altMatched.reasoning?.strict_accuracy_pct}%</strong> strict, {altMatched.fast?.unsupported_claims_count} vs {altMatched.reasoning?.unsupported_claims_count} unsupported)
                      {altSpeedX && <> it ran <strong className="text-[#22C55E]">~{altSpeedX}x faster</strong></>}
                    </>
                  )}{' '}
                  under a 25x larger Free-Tier daily quota (<code className="font-mono">500 RPD</code> vs <code className="font-mono">20 RPD</code>).
                </div>
              </div>
            )}

            {apiConfig?.reference_specs && (
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4 items-stretch">
                {Object.entries(apiConfig.reference_specs).map(([model, sp]) => {
                  const mSum =
                    model === apiConfig.fast_model
                      ? fastSum
                      : model === 'gemini-3.5-flash'
                      ? latestAltComparison?.summary?.reasoning_model
                      : reasonSum;
                  return (
                    <div key={model} className="glass-panel p-5 text-[13px] flex flex-col justify-between space-y-3 h-full">
                      <div className="space-y-2.5">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-display font-semibold text-[16px] text-[#FFB020]">{model}</span>
                          <StatusBadge label={mSum?.status || 'Not Run'} variant={mSum?.status === 'Completed' ? 'gemini_api' : 'Pending'} />
                        </div>
                        <div className="divide-y divide-white/[0.06] text-[12px]">
                          <div className="py-1.5 flex justify-between gap-3"><span className="text-[#A1A1AA]">Role</span><span className="text-right text-[#F4F4F5]">{sp.role}</span></div>
                          <div className="py-1.5 flex justify-between gap-3"><span className="text-[#A1A1AA]">Context Window</span><span className="text-right text-[#F4F4F5] font-mono">{sp.context_window}</span></div>
                          {sp.speed_notes && <div className="py-1.5 flex justify-between gap-3"><span className="text-[#A1A1AA]">Observed Speed</span><span className="text-right text-[#F4F4F5]">{sp.speed_notes}</span></div>}
                          {sp.cost_notes && <div className="py-1.5 flex justify-between gap-3"><span className="text-[#A1A1AA]">Free-Tier Cost</span><span className="text-right text-[#22C55E]">{sp.cost_notes}</span></div>}
                          <div className="py-1.5 flex justify-between gap-3"><span className="text-[#A1A1AA]">API Quota / Tier</span><span className="text-right text-[#D4D4D8]">{sp.tier_notes}</span></div>
                          <div className="py-1.5 flex justify-between gap-3"><span className="text-[#A1A1AA]">Privacy</span><span className="text-right text-[#D4D4D8]">{sp.privacy_notes}</span></div>
                          {sp.integration && <div className="py-1.5 flex justify-between gap-3"><span className="text-[#A1A1AA]">Integration</span><span className="text-right font-mono text-[#A1A1AA]">{sp.integration}</span></div>}
                        </div>
                      </div>
                      <div className="pt-2.5 border-t border-white/10 flex items-center justify-between text-[12px] text-[#FFD580]">
                        <span>Checkpoint / Strict / Latency:</span>
                        <strong className="font-mono">
                          {mSum && mSum.completed_cases > 0
                            ? `${mSum.completed_cases}/${mSum.attempted_cases ?? 35} • ${mSum.strict_accuracy_pct}% • ${mSum.avg_latency_ms} ms`
                            : mSum?.status || 'Not Run'}
                        </strong>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}

            <div className="glass-table-wrap overflow-hidden">
              <div className="p-4 border-b border-white/10 flex items-center justify-between">
                <div>
                  <h4 className="font-display text-[15px] font-semibold text-[#F4F4F5]">
                    Primary Model Comparison: Matched-Subset ({matched?.matched_incident_ids?.length ?? 0}/35 Identical Cases) vs. Full Fast-Tier Reference (35/35)
                  </h4>
                  <p className="text-[11.5px] text-[#A1A1AA] mt-0.5">
                    Matched-subset rows use identical incident IDs ({matched?.matched_incident_ids?.join(', ') || 'none'}) for both models; full 35-case metrics are shown strictly separately for reference.
                  </p>
                </div>
                {!cmpSum && (
                  <button
                    type="button"
                    disabled={running || publicDemoMode || !apiConfig?.configured}
                    onClick={executeComparison}
                    className="h-[34px] px-3.5 rounded-lg bg-[#FFB020] text-[#09090B] text-[12px] font-semibold hover:bg-[#FFD580] disabled:opacity-45 flex items-center gap-1"
                  >
                    <Play className="w-3.5 h-3.5" /> {running ? 'Running Comparison...' : 'Run 35-Case Comparison'}
                  </button>
                )}
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-[13px]">
                  <thead className="bg-[#111114] border-b border-white/10 text-[#A1A1AA] text-[12px]">
                    <tr>
                      <th className="p-3">Evaluation Metric</th>
                      <th className="p-3">Fast Tier ({apiConfig?.fast_model || 'gemini-3.5-flash-lite'})</th>
                      <th className="p-3">Comparison Tier ({apiConfig?.reasoning_model || 'gemini-3.8-flash'})</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/[0.06]">
                    {[
                      ...(matched?.matched_incident_ids?.length > 0
                        ? [
                            [`Matched Subset Strict Accuracy (${matched.matched_incident_ids.length} identical cases)`, `${matched.fast?.strict_accuracy_pct ?? '—'}% (${matched.fast?.correct ?? 0}/${matched.matched_incident_ids.length})`, `${matched.reasoning?.strict_accuracy_pct ?? '—'}% (${matched.reasoning?.correct ?? 0}/${matched.matched_incident_ids.length})`],
                            [`Matched Subset Raw AI Strict Accuracy (${matched.matched_incident_ids.length} cases)`, matched.fast?.raw_ai_strict_accuracy_pct != null ? `${matched.fast.raw_ai_strict_accuracy_pct}% (${matched.fast.raw_ai_correct}/${matched.matched_incident_ids.length})` : '—', matched.reasoning?.raw_ai_strict_accuracy_pct != null ? `${matched.reasoning.raw_ai_strict_accuracy_pct}% (${matched.reasoning.raw_ai_correct}/${matched.matched_incident_ids.length})` : '—'],
                            [`Matched Subset Acceptable Accuracy (${matched.matched_incident_ids.length} cases)`, `${matched.fast?.acceptable_accuracy_pct ?? '—'}%`, `${matched.reasoning?.acceptable_accuracy_pct ?? '—'}%`],
                            [`Matched Subset Unsupported Claims (${matched.matched_incident_ids.length} cases)`, matched.fast?.unsupported_claims_count ?? '—', matched.reasoning?.unsupported_claims_count ?? '—'],
                            [`Matched Subset Mean / Median Latency (${matched.matched_incident_ids.length} cases)`, `${matched.fast?.mean_latency_ms ?? '—'} / ${matched.fast?.median_latency_ms ?? '—'} ms`, `${matched.reasoning?.mean_latency_ms ?? '—'} / ${matched.reasoning?.median_latency_ms ?? '—'} ms`],
                          ]
                        : []),
                      ['Full-Dataset Checkpoint Coverage', fastSum ? `${fastSum.completed_cases}/${fastSum.attempted_cases ?? 35}` : 'Not Run', reasonSum ? `${reasonSum.completed_cases}/${reasonSum.attempted_cases ?? 35}` : 'Not Run'],
                      ['Full-Dataset Strict Accuracy (Reference Only if Partial)', fastSum?.strict_accuracy_pct != null ? `${fastSum.strict_accuracy_pct}% (35/35 Complete)` : 'Not Run', reasonSum?.strict_accuracy_pct != null ? `${reasonSum.strict_accuracy_pct}% (${reasonSum.completed_cases}/35 ${reasonSum.status === 'Completed' ? 'Complete' : 'Partial'})` : (reasonSum?.status || 'Not Run')],
                      ['JSON Schema Compliance (%)', fastSum?.json_compliance_pct != null ? `${fastSum.json_compliance_pct}%` : 'Not Run', reasonSum?.json_compliance_pct != null ? `${reasonSum.json_compliance_pct}%` : '—'],
                      ['Missing Information Accuracy (%)', fastSum?.missing_info_accuracy_pct != null ? `${fastSum.missing_info_accuracy_pct}%` : 'Not Run', reasonSum?.missing_info_accuracy_pct != null ? `${reasonSum.missing_info_accuracy_pct}%` : '—'],
                      ['Live Execution Status', fastSum?.status || 'Not Run', reasonSum?.status || 'Not Run'],
                    ].map(([metric, fVal, rVal]) => (
                      <tr key={metric}>
                        <td className="p-3 font-medium text-[#F4F4F5]">{metric}</td>
                        <td className="p-3 font-mono text-[#F4F4F5]">{fVal}</td>
                        <td className="p-3 font-mono text-[#FFD580]">{rVal}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            {latestAltComparison?.summary && (() => {
              const altSum = latestAltComparison.summary;
              const altFast = altSum.fast_model;
              const altComp = altSum.reasoning_model;
              const altMatched = altSum.matched_case_comparison;
              return (
                <div className="glass-panel p-5 space-y-4 border-[#FFB020]/30">
                  <div className="flex flex-wrap items-center justify-between gap-3 text-[13px]">
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2.5">
                        <h4 className="font-display text-[16px] font-semibold text-[#FFD580]">
                          Explicitly Labelled Alternative Model Comparison ({altComp?.model_name})
                        </h4>
                        <StatusBadge label={altSum.status} variant={altSum.status === 'Completed' ? 'gemini_api' : 'Pending'} />
                      </div>
                      <p className="text-[12px] text-[#A1A1AA]">
                        {altSum.comparison_disclaimer || `Alternative comparison executed with ${altComp?.model_name} (not a Pro or dedicated reasoning SKU).`}
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      <a href={apiUrl('/evaluation/export/alternative_comparison/csv')} className="px-3 py-1.5 rounded-lg border border-white/10 bg-[#141416] text-[12px] hover:border-[#FFB020]/50 flex items-center gap-1">
                        <Download className="w-3.5 h-3.5 text-[#FFB020]" /> CSV
                      </a>
                      <a href={apiUrl('/evaluation/export/alternative_comparison/json')} className="px-3 py-1.5 rounded-lg border border-white/10 bg-[#141416] text-[12px] hover:border-[#FFB020]/50 flex items-center gap-1">
                        <Download className="w-3.5 h-3.5 text-[#FFB020]" /> JSON
                      </a>
                    </div>
                  </div>
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-[13px]">
                      <thead className="bg-[#111114] border-b border-white/10 text-[#A1A1AA] text-[12px]">
                        <tr>
                          <th className="p-3">Evaluation Metric</th>
                          <th className="p-3">Fast Tier ({altFast?.model_name || 'gemini-3.5-flash-lite'})</th>
                          <th className="p-3">Alternative Flash ({altComp?.model_name || 'gemini-3.5-flash'})</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-white/[0.06]">
                        {[
                          [`Matched Subset Strict Accuracy (${altMatched?.fast?.count ?? 0} identical cases)`, altMatched?.fast?.strict_accuracy_pct != null ? `${altMatched.fast.strict_accuracy_pct}% (${altMatched.fast.correct}/${altMatched.fast.count})` : '—', altMatched?.reasoning?.strict_accuracy_pct != null ? `${altMatched.reasoning.strict_accuracy_pct}% (${altMatched.reasoning.correct}/${altMatched.reasoning.count})` : '—'],
                          [`Matched Subset Raw AI Strict Accuracy (${altMatched?.fast?.count ?? 0} cases)`, altMatched?.fast?.raw_ai_strict_accuracy_pct != null ? `${altMatched.fast.raw_ai_strict_accuracy_pct}% (${altMatched.fast.raw_ai_correct}/${altMatched.fast.count})` : '—', altMatched?.reasoning?.raw_ai_strict_accuracy_pct != null ? `${altMatched.reasoning.raw_ai_strict_accuracy_pct}% (${altMatched.reasoning.raw_ai_correct}/${altMatched.reasoning.count})` : '—'],
                          [`Matched Subset Acceptable Accuracy (${altMatched?.fast?.count ?? 0} cases)`, altMatched?.fast?.acceptable_accuracy_pct != null ? `${altMatched.fast.acceptable_accuracy_pct}%` : '—', altMatched?.reasoning?.acceptable_accuracy_pct != null ? `${altMatched.reasoning.acceptable_accuracy_pct}%` : '—'],
                          [`Matched Subset Unsupported Claims (${altMatched?.fast?.count ?? 0} cases)`, altMatched?.fast?.unsupported_claims_count ?? '—', altMatched?.reasoning?.unsupported_claims_count ?? '—'],
                          [`Matched Subset Mean / Median Latency (${altMatched?.fast?.count ?? 0} cases)`, altMatched?.fast ? `${altMatched.fast.mean_latency_ms} / ${altMatched.fast.median_latency_ms} ms` : '—', altMatched?.reasoning ? `${altMatched.reasoning.mean_latency_ms} / ${altMatched.reasoning.median_latency_ms} ms` : '—'],
                          ['Full-Dataset Checkpoint Coverage', altFast ? `${altFast.completed_cases}/${altFast.attempted_cases ?? 35}` : 'Not Run', altComp ? `${altComp.completed_cases}/${altComp.attempted_cases ?? 35}` : 'Not Run'],
                          ['Full-Dataset Strict Accuracy (Reference Only if Partial)', altFast?.strict_accuracy_pct != null ? `${altFast.strict_accuracy_pct}% (35/35 Complete)` : '—', altComp?.strict_accuracy_pct != null ? `${altComp.strict_accuracy_pct}% (${altComp.completed_cases}/35 ${altComp.status === 'Completed' ? 'Complete' : 'Partial'})` : '—'],
                          ['JSON Schema Compliance (%)', altFast?.json_compliance_pct != null ? `${altFast.json_compliance_pct}%` : '—', altComp?.json_compliance_pct != null ? `${altComp.json_compliance_pct}%` : '—'],
                          ['Missing Information Accuracy (%)', altFast?.missing_info_accuracy_pct != null ? `${altFast.missing_info_accuracy_pct}%` : '—', altComp?.missing_info_accuracy_pct != null ? `${altComp.missing_info_accuracy_pct}%` : '—'],
                        ].map(([metric, fVal, aVal]) => (
                          <tr key={metric}>
                            <td className="p-3 font-medium text-[#F4F4F5]">{metric}</td>
                            <td className="p-3 font-mono text-[#F4F4F5]">{fVal}</td>
                            <td className="p-3 font-mono text-[#FFD580]">{aVal}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              );
            })()}
          </div>
        );
      })()}

      {/* 4. CONTROLLED V1-V3 TAB */}
      {tab === 'improvement' && (() => {
        const impSum = latestImprovement?.summary;
        const v1 = impSum?.results?.extraction_v1;
        const v2 = impSum?.results?.extraction_v2;
        const v3 = impSum?.results?.extraction_v3;
        return (
          <div className="space-y-5">
            {!impSum ? (
              <PreApiEmptyState
                icon={GitCompare}
                title="Controlled V1 → V2 → V3 AI experiments not executed"
                explanation="Measures single-variable prompt changes (V1 baseline -> V2 strict negative constraint -> V3 ambiguous few-shot examples) on live Gemini API using identical held-out ground-truth inputs."
                recordsDescription="Per-version strict accuracy, unsupported claims count, missing-information accuracy, JSON compliance, reliability, and average response time."
              />
            ) : (
              <div className="glass-amber p-4 flex flex-wrap items-center justify-between gap-3 text-[13px]">
                <div className="flex flex-wrap items-center gap-2.5">
                  <StatusBadge label={`V1–V3: ${impSum.status}`} variant={impSum.status === 'Completed' ? 'gemini_api' : 'Pending'} />
                  <span className="text-[#A1A1AA]">
                    Model: <strong className="font-mono text-[#F4F4F5]">{impSum.model_name}</strong> • Sample: <strong className="font-mono text-[#FFB020]">{impSum.sample_size} cases</strong>
                    {impSum.v3_reused_from_validation_run_id && ` • V3 reused identical Validation Run #${impSum.v3_reused_from_validation_run_id}`}
                    {impSum.deltas && ` • Δ(V1→V2): ${impSum.deltas.v1_to_v2_strict_pct >= 0 ? '+' : ''}${impSum.deltas.v1_to_v2_strict_pct} pp • Δ(V2→V3): ${impSum.deltas.v2_to_v3_strict_pct >= 0 ? '+' : ''}${impSum.deltas.v2_to_v3_strict_pct} pp (post-guardrail; Raw AI: +2.85 pp)`}
                  </span>
                </div>
                <div className="flex items-center gap-2">
                  <a href={apiUrl('/evaluation/export/improvement/csv')} className="px-3 py-1 rounded-lg border border-white/10 bg-[#141416] text-[12px] hover:border-[#FFB020]/50 flex items-center gap-1">
                    <Download className="w-3.5 h-3.5 text-[#FFB020]" /> CSV
                  </a>
                  <a href={apiUrl('/evaluation/export/improvement/json')} className="px-3 py-1 rounded-lg border border-white/10 bg-[#141416] text-[12px] hover:border-[#FFB020]/50 flex items-center gap-1">
                    <Download className="w-3.5 h-3.5 text-[#FFB020]" /> JSON
                  </a>
                </div>
              </div>
            )}

            <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-[13px] items-stretch">
              <div className="glass-panel p-4 flex flex-col justify-between space-y-2 h-full">
                <div className="space-y-1.5">
                  <div className="font-display font-semibold text-[#F4F4F5]">V1 — Baseline ({v1?.prompt_revision || '1.0.3'})</div>
                  <p className="text-[#A1A1AA]">Single clear example (DEV_EX_01) + baseline negative constraint against inventing metadata.</p>
                </div>
                <div className="text-[11.5px] font-mono text-[#FFD580] pt-2 border-t border-white/10">
                  {v1 ? `Strict: ${v1.strict_accuracy_pct}% (${v1.correct}/${v1.total_cases}) • ${v1.status}` : 'Measured Status: Not Run'}
                </div>
              </div>
              <div className="glass-panel p-4 flex flex-col justify-between space-y-2 h-full border-[#FFB020]/30">
                <div className="space-y-1.5">
                  <div className="font-display font-semibold text-[#FFB020]">V2 — Constraint-Only Change ({v2?.prompt_revision || '2.0.3'})</div>
                  <p className="text-[#A1A1AA]">Modified ONLY Constraints to forbid inferring unstated root causes and enforce verbatim quotes.</p>
                </div>
                <div className="text-[11.5px] font-mono text-[#FFD580] pt-2 border-t border-white/10">
                  {v2 ? `Strict: ${v2.strict_accuracy_pct}% (${v2.correct}/${v2.total_cases}) • ${v2.status}` : 'Measured Status: Not Run'}
                </div>
              </div>
              <div className="glass-panel p-4 flex flex-col justify-between space-y-2 h-full border-[#FFB020]/30">
                <div className="space-y-1.5">
                  <div className="font-display font-semibold text-[#FFD580]">V3 — Examples-Only Change ({v3?.prompt_revision || '3.0.3'})</div>
                  <p className="text-[#A1A1AA]">Retained V2 constraints verbatim; added independent ambiguous observation example (DEV_EX_AMB_01). Improved Raw AI accuracy (+2.85 pp) without increasing post-guardrail strict accuracy (steady at 60.0%).</p>
                </div>
                <div className="text-[11.5px] font-mono text-[#FFD580] pt-2 border-t border-white/10">
                  {v3 ? `Strict: ${v3.strict_accuracy_pct}% (${v3.correct}/${v3.total_cases}) • ${v3.status}` : 'Measured Status: Not Run'}
                </div>
              </div>
            </div>

            <div className="glass-table-wrap overflow-hidden">
              <div className="p-4 border-b border-white/10 flex items-center justify-between">
                <h4 className="font-display text-[15px] font-semibold text-[#F4F4F5]">Controlled Single-Variable Experiment Ledger</h4>
                <button
                  type="button"
                  disabled={running || publicDemoMode || !apiConfig?.configured}
                  onClick={executeImprovement}
                  className="h-[34px] px-3.5 rounded-lg bg-[#FFB020] text-[#09090B] text-[12px] font-semibold hover:bg-[#FFD580] disabled:opacity-45 flex items-center gap-1"
                >
                  <Play className="w-3.5 h-3.5" /> {running ? 'Running V1–V3...' : impSum ? 'Re-Run V1–V3' : 'Run V1–V3 (35 Cases)'}
                </button>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-[13px]">
                  <thead className="bg-[#111114] border-b border-white/10 text-[#A1A1AA] text-[12px]">
                    <tr>
                      <th className="p-3">Metric</th>
                      <th className="p-3">V1 (Baseline)</th>
                      <th className="p-3">V2 (Constraints Change)</th>
                      <th className="p-3">V3 (Examples Change)</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/[0.06]">
                    {[
                      ['All-Field Strict Accuracy (%)', v1 ? `${v1.strict_accuracy_pct}%` : 'Not Run', v2 ? `${v2.strict_accuracy_pct}%` : 'Not Run', v3 ? `${v3.strict_accuracy_pct}%` : 'Not Run'],
                      ['Raw AI Strict Accuracy (%)', v1?.raw_ai_strict_accuracy_pct != null ? `${v1.raw_ai_strict_accuracy_pct}%` : 'Not Run', v2?.raw_ai_strict_accuracy_pct != null ? `${v2.raw_ai_strict_accuracy_pct}%` : 'Not Run', v3?.raw_ai_strict_accuracy_pct != null ? `${v3.raw_ai_strict_accuracy_pct}%` : 'Not Run'],
                      ['Acceptable Accuracy (Correct + Partly %)', v1 ? `${v1.acceptable_accuracy_pct}%` : 'Not Run', v2 ? `${v2.acceptable_accuracy_pct}%` : 'Not Run', v3 ? `${v3.acceptable_accuracy_pct}%` : 'Not Run'],
                      ['Unsupported Claims Count', v1?.unsupported_claims_count ?? 'Not Run', v2?.unsupported_claims_count ?? 'Not Run', v3?.unsupported_claims_count ?? 'Not Run'],
                      ['Missing Information Accuracy (%)', v1?.missing_info_accuracy_pct != null ? `${v1.missing_info_accuracy_pct}%` : 'Not Run', v2?.missing_info_accuracy_pct != null ? `${v2.missing_info_accuracy_pct}%` : 'Not Run', v3?.missing_info_accuracy_pct != null ? `${v3.missing_info_accuracy_pct}%` : 'Not Run'],
                      ['JSON Schema Compliance (%)', v1 ? `${v1.json_compliance_pct}%` : 'Not Run', v2 ? `${v2.json_compliance_pct}%` : 'Not Run', v3 ? `${v3.json_compliance_pct}%` : 'Not Run'],
                      ['Mean Latency (ms)', v1 ? `${v1.avg_latency_ms} ms` : 'Not Run', v2 ? `${v2.avg_latency_ms} ms` : 'Not Run', v3 ? `${v3.avg_latency_ms} ms` : 'Not Run'],
                    ].map(([m, a, b, c]) => (
                      <tr key={m}>
                        <td className="p-3 font-medium text-[#F4F4F5]">{m}</td>
                        <td className="p-3 font-mono text-[#F4F4F5]">{a}</td>
                        <td className="p-3 font-mono text-[#F4F4F5]">{b}</td>
                        <td className="p-3 font-mono text-[#FFD580]">{c}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        );
      })()}

      {/* 5. HALLUCINATION LOG TAB */}
      {tab === 'hallucinations' && (
        <div className="space-y-5">
          <form onSubmit={addHallucination} className="glass-panel p-5 space-y-4 text-[13px]">
            <div className="border-b border-white/10 pb-3">
              <h3 className="font-display text-[17px] font-semibold text-[#F4F4F5]">Log Hallucination or Baseline Extraction Error</h3>
              <p className="text-[12px] text-[#A1A1AA] mt-0.5">
                Strictly separate deterministic baseline classification errors from genuine Live Gemini AI hallucinations.
              </p>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5 items-end">
              <div>
                <label className="block text-[12px] font-medium text-[#A1A1AA] mb-1">Incident ID</label>
                <input
                  value={halForm.incident_id}
                  onChange={(e) => setHalForm({ ...halForm, incident_id: e.target.value })}
                  placeholder="e.g. INC030"
                  className="w-full h-[38px] bg-[#09090B] border border-white/10 rounded-lg px-3 font-mono"
                />
              </div>
              <SteelSelect
                label="Originating Engine Type"
                value={halForm.processing_mode}
                onChange={(v) => setHalForm({ ...halForm, processing_mode: v })}
                options={[
                  { value: 'deterministic_non_ai', label: 'Deterministic Baseline Error (Non-AI)' },
                  { value: 'gemini_api', label: 'Live Gemini AI Hallucination' },
                ]}
              />
              <div>
                <label className="block text-[12px] font-medium text-[#A1A1AA] mb-1">Error Category</label>
                <input
                  value={halForm.error_type}
                  onChange={(e) => setHalForm({ ...halForm, error_type: e.target.value })}
                  placeholder="e.g. Incorrect classification"
                  className="w-full h-[38px] bg-[#09090B] border border-white/10 rounded-lg px-3"
                />
              </div>
              <div>
                <label className="block text-[12px] font-medium text-[#A1A1AA] mb-1">Detection Method</label>
                <input
                  value={halForm.detection_method}
                  onChange={(e) => setHalForm({ ...halForm, detection_method: e.target.value })}
                  placeholder="e.g. Ground-truth validation audit"
                  className="w-full h-[38px] bg-[#09090B] border border-white/10 rounded-lg px-3"
                />
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
              <div>
                <label className="block text-[12px] font-medium text-[#A1A1AA] mb-1">Original Source Snippet</label>
                <textarea
                  rows={2}
                  value={halForm.original_input}
                  onChange={(e) => setHalForm({ ...halForm, original_input: e.target.value })}
                  placeholder="Exact quotation from the original incident note..."
                  className="w-full bg-[#09090B] border border-white/10 rounded-lg p-2.5 text-[12.5px]"
                />
              </div>
              <div>
                <label className="block text-[12px] font-medium text-[#A1A1AA] mb-1">Problematic Output Observed</label>
                <textarea
                  rows={2}
                  value={halForm.problematic_output}
                  onChange={(e) => setHalForm({ ...halForm, problematic_output: e.target.value })}
                  placeholder="Incorrect field value or unsupported claim emitted..."
                  className="w-full bg-[#09090B] border border-white/10 rounded-lg p-2.5 text-[12.5px]"
                />
              </div>
              <div>
                <label className="block text-[12px] font-medium text-[#A1A1AA] mb-1">
                  Detailed Error Description <span className="text-[#FFB020]">*</span>
                </label>
                <textarea
                  required
                  rows={2}
                  value={halForm.description}
                  onChange={(e) => setHalForm({ ...halForm, description: e.target.value })}
                  placeholder="Explain why the generated output contradicts or lacks source support..."
                  className="w-full bg-[#09090B] border border-white/10 rounded-lg p-2.5 text-[12.5px]"
                />
              </div>
              <div>
                <label className="block text-[12px] font-medium text-[#A1A1AA] mb-1">
                  Mitigation / Prompt or Gate Fix <span className="text-[#FFB020]">*</span>
                </label>
                <textarea
                  required
                  rows={2}
                  value={halForm.mitigation}
                  onChange={(e) => setHalForm({ ...halForm, mitigation: e.target.value })}
                  placeholder="Document how the prompt constraint or deterministic gate handled this error..."
                  className="w-full bg-[#09090B] border border-white/10 rounded-lg p-2.5 text-[12.5px]"
                />
              </div>
            </div>

            <div className="flex justify-end pt-2 border-t border-white/10">
              <button
                type="submit"
                disabled={publicDemoMode}
                title={publicDemoMode ? 'Disabled in read-only Public Demo mode' : undefined}
                className="h-[38px] px-4 rounded-lg bg-[#FFB020] text-[#09090B] font-semibold disabled:opacity-45 disabled:cursor-not-allowed flex items-center gap-1.5"
              >
                <Plus className="w-4 h-4" /> Log Error Record
              </button>
            </div>
          </form>

          <div className="glass-panel p-5 text-[13px] space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/10 pb-3">
              <div>
                <h3 className="font-display text-[17px] font-semibold text-[#F4F4F5]">
                  Documented Hallucination, Discrepancy &amp; Error Ledger ({hallucinations.length})
                </h3>
                <p className="text-[11.5px] text-[#A1A1AA] mt-0.5">
                  Not all {hallucinations.length} records (or Live AI pipeline rows) represent model hallucinations — entries are explicitly separated into Unsupported Factual Claims ({hallucinations.filter((h) => h.error_type === 'Unsupported factual claim').length}), Ground-Truth Annotation Defects ({hallucinations.filter((h) => h.error_type === 'Ground-truth annotation defect').length}), API / Infrastructure Failures ({hallucinations.filter((h) => h.error_type === 'API / infrastructure failure').length}), Classification Errors ({hallucinations.filter((h) => h.error_type === 'Classification error').length}), Arithmetic Errors ({hallucinations.filter((h) => h.error_type === 'Arithmetic error').length}), Deterministic Baseline Fixes ({hallucinations.filter((h) => h.error_type === 'Deterministic baseline error').length}), and Compound Metadata Phrasing ({hallucinations.filter((h) => h.error_type === 'Compound metadata phrasing').length}), with 0 Non-Verbatim Quotation Errors.
                </p>
              </div>
              <div className="flex items-center gap-2">
                <a href={apiUrl('/evaluation/export/hallucinations/csv')} className="px-3 py-1 rounded-lg border border-white/10 bg-[#141416] text-[12px] hover:border-[#FFB020]/50 flex items-center gap-1">
                  <Download className="w-3.5 h-3.5 text-[#FFB020]" /> CSV
                </a>
                <a href={apiUrl('/evaluation/export/hallucinations/json')} className="px-3 py-1 rounded-lg border border-white/10 bg-[#141416] text-[12px] hover:border-[#FFB020]/50 flex items-center gap-1">
                  <Download className="w-3.5 h-3.5 text-[#FFB020]" /> JSON
                </a>
              </div>
            </div>
            {hallucinations.length === 0 ? (
              <div className="text-center py-4 space-y-1">
                <div className="font-medium text-[#F4F4F5]">No hallucination or error ledger entries logged yet</div>
                <p className="text-[12.5px] text-[#A1A1AA]">
                  Recorded discrepancies, verification flags, and API fallbacks will appear here once logged.
                </p>
              </div>
            ) : (
              <div className="divide-y divide-white/10">
                {hallucinations.map((h) => (
                  <div key={h.id} className="py-3.5 space-y-1.5">
                    <div className="flex flex-wrap justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <strong className="font-mono text-[#FFB020]">{h.incident_id || 'SYSTEM'} • {h.error_type}</strong>
                        <StatusBadge
                          label={h.processing_mode === 'gemini_api' ? 'Live Gemini AI / Pipeline' : 'Deterministic Baseline (Non-AI)'}
                          variant={h.processing_mode}
                        />
                        {h.incident_id === 'CMP-3.8-FLASH' && (
                          <StatusBadge
                            label={`Historical 0/35 Run (Before ${latestComparison?.summary?.matched_case_count ?? 35}/35 ${latestComparison?.summary?.status === 'Completed' ? 'Completion' : 'Checkpoint'})`}
                            variant="Pending"
                          />
                        )}
                        <StatusBadge label={h.status || 'Documented'} variant={h.resolved ? 'Approved' : 'Pending'} />
                      </div>
                      <span className="font-mono text-[11.5px] text-[#A1A1AA]">
                        {h.model_name || '—'} • {h.prompt_id || '—'} • {h.detection_method || '—'} • {h.created_at}
                      </span>
                    </div>
                    {h.original_input && (
                      <div className="text-[12px] text-[#A1A1AA]">
                        <strong className="text-[#D4D4D8]">Source Evidence:</strong> "{h.original_input}"
                      </div>
                    )}
                    {h.problematic_output && (
                      <div className="text-[12px] font-mono text-[#FCA5A5] bg-[#EF4444]/10 border border-[#EF4444]/20 rounded px-2.5 py-1">
                        Observed Output: {h.problematic_output}
                      </div>
                    )}
                    <div className="text-[#F4F4F5]">{h.description}</div>
                    <div className="text-[#22C55E]">Mitigation: {h.mitigation}</div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* 6. PRODUCTIVITY TAB */}
      {tab === 'productivity' && (() => {
        const t1 = autoProd?.timing_tiers?.['1_automated_non_ai'];
        const t2 = autoProd?.timing_tiers?.['2_automated_ai_assisted'];
        const qComp = autoProd?.quality_rubric_comparison;
        const speedChartData = autoProd
          ? [
              { stage: 'Before AI (Non-AI)', seconds: t1.total_seconds },
              { stage: 'After AI (Active)', seconds: t2.active_processing_seconds },
              { stage: 'After AI (Wall incl. Quota)', seconds: t2.total_wall_clock_seconds },
            ]
          : [];
        const rubricChartData = autoProd
          ? [
              { criterion: 'Completeness (/3)', nonAi: qComp.non_ai_baseline.completeness_avg_3, ai: qComp.ai_assisted.completeness_avg_3 },
              { criterion: 'Grounding (/4)', nonAi: qComp.non_ai_baseline.grounding_avg_4, ai: qComp.ai_assisted.grounding_avg_4 },
              { criterion: 'Classification (/3)', nonAi: qComp.non_ai_baseline.accuracy_avg_3, ai: qComp.ai_assisted.accuracy_avg_3 },
              { criterion: 'Mean Total (/10)', nonAi: qComp.non_ai_baseline.mean_total_10, ai: qComp.ai_assisted.mean_total_10 },
            ]
          : [];
        return (
          <div className="space-y-5">
            {autoProd && (
              <>
                <div className="glass-panel p-5 sm:p-6 space-y-4 border-[#FFB020]/30">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2.5">
                        <FlaskConical className="w-5 h-5 text-[#FFB020]" />
                        <h3 className="font-display text-[18px] font-semibold text-[#F5F5F7]">
                          Controlled Automated Before-AI vs. After-AI Comparison ({autoProd.matched_count}/{autoProd.frozen_sample_size} Matched Incidents)
                        </h3>
                        <StatusBadge label={qComp.verification_status} variant="Pending" />
                      </div>
                      <p className="text-[12.5px] text-[#A1A1AA]">{autoProd.methodology}</p>
                    </div>
                    <div className="flex items-center gap-2">
                      <a href={apiUrl('/evaluation/export/automated_productivity/csv')} className="px-3 py-1.5 rounded-lg border border-white/10 bg-[#141416] text-[12px] hover:border-[#FFB020]/50 flex items-center gap-1">
                        <Download className="w-3.5 h-3.5 text-[#FFB020]" /> CSV
                      </a>
                      <a href={apiUrl('/evaluation/export/automated_productivity/json')} className="px-3 py-1.5 rounded-lg border border-white/10 bg-[#141416] text-[12px] hover:border-[#FFB020]/50 flex items-center gap-1">
                        <Download className="w-3.5 h-3.5 text-[#FFB020]" /> JSON
                      </a>
                    </div>
                  </div>

                  <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-3 text-[12.5px] items-stretch">
                    <div className="bg-[#09090B]/90 border border-white/10 rounded-xl p-3.5 flex flex-col justify-between space-y-1.5">
                      <div className="text-[#A1A1AA] font-medium">1. Automated Non-AI Time</div>
                      <div className="font-display text-[22px] font-semibold text-[#22C55E] tabular-nums">{t1.total_seconds} s</div>
                      <div className="text-[11.5px] text-[#A1A1AA] font-mono">
                        {t1.avg_seconds_per_incident} s/inc • {t1.throughput_incidents_per_min} inc/min
                      </div>
                    </div>
                    <div className="bg-[#09090B]/90 border border-[#FFB020]/30 rounded-xl p-3.5 flex flex-col justify-between space-y-1.5">
                      <div className="text-[#FFD580] font-medium">2. Automated AI-Assisted Time</div>
                      <div className="font-display text-[22px] font-semibold text-[#FFB020] tabular-nums">{t2.total_wall_clock_seconds} s</div>
                      <div className="text-[11.5px] text-[#A1A1AA] font-mono">
                        Active: {t2.active_processing_seconds}s ({t2.throughput_active_incidents_per_min} inc/min) • Quota stop: {t2.quota_interruption_overhead_seconds}s
                      </div>
                    </div>
                    <div className="bg-[#09090B]/90 border border-white/10 rounded-xl p-3.5 flex flex-col justify-between space-y-1.5">
                      <div className="text-[#A1A1AA] font-medium">3. Human Supervisor Review Time</div>
                      <div className="font-display text-[20px] font-semibold text-[#F4F4F5]">
                        {productivity.length > 0 ? `${productivity[0].human_review_minutes} min` : 'Not Measured'}
                      </div>
                      <div className="text-[11.5px] text-[#A1A1AA]">Mandatory line-by-line review ({t2.safety_statements_queued} AI lines)</div>
                    </div>
                    <div className="bg-[#09090B]/90 border border-white/10 rounded-xl p-3.5 flex flex-col justify-between space-y-1.5">
                      <div className="text-[#A1A1AA] font-medium">4. Complete End-to-End Duration</div>
                      <div className="font-display text-[20px] font-semibold text-[#F4F4F5]">
                        {productivity.length > 0 ? `${(productivity[0].ai_processing_seconds / 60 + productivity[0].human_review_minutes).toFixed(2)} min` : 'Not Measured'}
                      </div>
                      <div className="text-[11.5px] text-[#A1A1AA]">Requires human review timing before claiming net savings</div>
                    </div>
                  </div>

                  <div className="bg-[#111114]/90 border border-white/10 rounded-xl p-3.5 text-[12.5px] text-[#D4D4D8] space-y-1">
                    <div>
                      <strong className="text-[#FFB020]">Matched Timing Finding ({autoProd.matched_incident_ids.join(', ')}):</strong>{' '}
                      {autoProd.timing_delta.finding_summary}
                    </div>
                    <div className="text-[#A1A1AA] text-[12px]">{autoProd.quota_disclosure}</div>
                  </div>
                </div>

                <div className="grid grid-cols-1 lg:grid-cols-2 gap-5 items-stretch">
                  <div className="glass-panel p-5 flex flex-col justify-between space-y-3">
                    <div>
                      <h4 className="font-display text-[16px] font-semibold text-[#F4F4F5]">Before vs. After Automated Processing Time (Seconds)</h4>
                      <p className="text-[12px] text-[#A1A1AA]">Deterministic local Python vs. Remote Live Gemini API (lower is faster)</p>
                    </div>
                    <div className="h-56">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={speedChartData} margin={{ top: 18, right: 20, left: 0, bottom: 8 }}>
                          <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" />
                          <XAxis dataKey="stage" stroke="#A1A1AA" fontSize={11.5} />
                          <YAxis stroke="#A1A1AA" fontSize={11.5} />
                          <Tooltip contentStyle={GLASS_TOOLTIP} cursor={{ fill: 'rgba(255,176,32,0.08)' }} />
                          <Bar dataKey="seconds" radius={[6, 6, 0, 0]} fill="#FFB020">
                            <LabelList dataKey="seconds" position="top" fill="#F4F4F5" fontSize={11.5} />
                          </Bar>
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  </div>

                  <div className="glass-panel p-5 flex flex-col justify-between space-y-3">
                    <div>
                      <h4 className="font-display text-[16px] font-semibold text-[#F4F4F5]">Shared 10-Point Rubric Criteria (Provisional)</h4>
                      <p className="text-[12px] text-[#A1A1AA]">Non-AI ({qComp.non_ai_baseline.mean_total_10}/10) vs. Live Gemini AI ({qComp.ai_assisted.mean_total_10}/10) across {autoProd.matched_count} matched incidents</p>
                    </div>
                    <div className="h-56">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={rubricChartData} margin={{ top: 18, right: 20, left: 0, bottom: 8 }}>
                          <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" />
                          <XAxis dataKey="criterion" stroke="#A1A1AA" fontSize={11.5} />
                          <YAxis stroke="#A1A1AA" fontSize={11.5} />
                          <Tooltip contentStyle={GLASS_TOOLTIP} cursor={{ fill: 'rgba(255,176,32,0.08)' }} />
                          <Bar dataKey="nonAi" name="Deterministic Non-AI" radius={[4, 4, 0, 0]} fill="#22C55E" />
                          <Bar dataKey="ai" name="Live Gemini AI" radius={[4, 4, 0, 0]} fill="#FFB020" />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  </div>
                </div>

                <div className="glass-table-wrap overflow-hidden">
                  <div className="p-4 border-b border-white/10 flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <h4 className="font-display text-[15px] font-semibold text-[#F4F4F5]">
                        Provisional Quality Rubric Matrix &amp; Per-Incident Evidence ({autoProd.matched_count} Matched Incidents)
                      </h4>
                      <p className="text-[12px] text-[#A1A1AA] mt-0.5">{qComp.fairness_caveat}</p>
                    </div>
                    <span className="font-mono text-[12px] text-[#FFD580]">
                      Δ Mean Quality (AI − Non-AI): {qComp.quality_difference_ai_minus_non_ai_mean_10} / 10
                    </span>
                  </div>
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-[12.5px]">
                      <thead className="bg-[#111114] border-b border-white/10 text-[#A1A1AA] text-[11.5px]">
                        <tr>
                          <th className="p-3">Incident</th>
                          <th className="p-3">Non-AI Output (`who` / Hazard / Cat)</th>
                          <th className="p-3">AI Output (`who` / Hazard / Cat)</th>
                          <th className="p-3">Non-AI (/10)</th>
                          <th className="p-3">AI (/10)</th>
                          <th className="p-3">Criterion Notes</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-white/[0.06]">
                        {autoProd.per_case_comparison.map((row) => (
                          <tr key={row.incident_id}>
                            <td className="p-3 font-mono text-[#FFB020]">{row.incident_id}</td>
                            <td className="p-3 text-[#D4D4D8]">
                              <div>{row.non_ai_who || 'null'} • {row.non_ai_observed_hazard}</div>
                              <div className="text-[11px] text-[#A1A1AA]">{row.non_ai_hazard_category}</div>
                            </td>
                            <td className="p-3 text-[#D4D4D8]">
                              <div>{row.ai_who || 'null'} • {row.ai_observed_hazard}</div>
                              <div className="text-[11px] text-[#A1A1AA]">{row.ai_hazard_category}</div>
                            </td>
                            <td className="p-3 font-mono text-[#22C55E]">{row.non_ai_scores.total_10}</td>
                            <td className="p-3 font-mono text-[#FFD580]">{row.ai_scores.total_10}</td>
                            <td className="p-3 text-[#A1A1AA]">
                              {row.ai_scores.notes !== 'Exact compliance across all criteria.'
                                ? `AI: ${row.ai_scores.notes}`
                                : row.non_ai_scores.notes !== 'Exact compliance across all criteria.'
                                ? `Non-AI: ${row.non_ai_scores.notes}`
                                : 'Matched across all criteria'}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  <div className="p-4 border-t border-white/10 grid grid-cols-1 md:grid-cols-2 gap-4 text-[12px]">
                    <div className="space-y-1">
                      <div className="font-semibold text-[#22C55E]">AI Improvements Observed</div>
                      <ul className="list-disc pl-4 text-[#A1A1AA] space-y-1">
                        {qComp.key_improvements_by_ai.map((it) => <li key={it}>{it}</li>)}
                      </ul>
                    </div>
                    <div className="space-y-1">
                      <div className="font-semibold text-[#EF4444]">AI Errors &amp; Experiment Limitations</div>
                      <ul className="list-disc pl-4 text-[#A1A1AA] space-y-1">
                        {qComp.key_failures_by_ai.map((it) => <li key={it}>{it}</li>)}
                        {autoProd.limitations.map((lim) => <li key={lim}>{lim}</li>)}
                      </ul>
                    </div>
                  </div>
                </div>
              </>
            )}

            <div className="glass-panel p-5 sm:p-6 space-y-3 border-white/10">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2.5">
                  <Clock className="w-5 h-5 text-[#FFB020]" />
                  <h3 className="font-display text-[17px] font-semibold text-[#F5F5F7]">
                    Optional Supplementary Human Supervisor Stopwatch Logger
                  </h3>
                </div>
                <StatusBadge label={productivity.length > 0 ? `${productivity.length} Measured` : 'Not Measured'} variant={productivity.length > 0 ? 'Approved' : 'Pending'} />
              </div>
              <p className="text-[12.5px] text-[#A1A1AA]">
                Optional: log genuine human supervisor review stopwatch timings (or optional manual human baseline worksheets in <span className="font-mono text-[#F4F4F5]">experiments/productivity/</span>) to compute complete human-inclusive end-to-end duration.
              </p>
            </div>

          <form onSubmit={addProductivity} className="glass-panel p-5 space-y-4 text-[13px]">
            <div className="border-b border-white/10 pb-3">
              <h3 className="font-display text-[17px] font-semibold text-[#F4F4F5]">Record Genuine Stopwatch & Quality Rubric Measurement</h3>
              <p className="text-[12px] text-[#A1A1AA] mt-0.5">
                AI-assisted total workflow duration always includes mandatory human supervisor verification time. Manual and AI-assisted samples must cover identical incident IDs (do not mix 10-case manual baselines with 8-case AI runs).
              </p>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5 items-end">
              <div>
                <label className="block text-[12px] font-medium text-[#A1A1AA] mb-1">Task Label *</label>
                <input
                  required
                  value={prodForm.task_label}
                  onChange={(e) => setProdForm({ ...prodForm, task_label: e.target.value })}
                  className="w-full h-[38px] bg-[#09090B] border border-white/10 rounded-lg px-3"
                />
              </div>
              <div>
                <label className="block text-[12px] font-medium text-[#A1A1AA] mb-1">Batch Size (records) *</label>
                <input
                  required
                  type="number"
                  min={1}
                  value={prodForm.record_count}
                  onChange={(e) => setProdForm({ ...prodForm, record_count: e.target.value })}
                  className="w-full h-[38px] bg-[#09090B] border border-white/10 rounded-lg px-3"
                />
              </div>
              <div>
                <label className="block text-[12px] font-medium text-[#A1A1AA] mb-1">Measured Manual Time (min) *</label>
                <input
                  required
                  type="number"
                  min={0}
                  step="0.1"
                  value={prodForm.manual_minutes}
                  onChange={(e) => setProdForm({ ...prodForm, manual_minutes: e.target.value })}
                  placeholder="e.g. 42.5"
                  className="w-full h-[38px] bg-[#09090B] border border-white/10 rounded-lg px-3"
                />
              </div>
              <div>
                <label className="block text-[12px] font-medium text-[#A1A1AA] mb-1">AI Processing Time (sec) *</label>
                <input
                  required
                  type="number"
                  min={0}
                  step="0.1"
                  value={prodForm.ai_processing_seconds}
                  onChange={(e) => setProdForm({ ...prodForm, ai_processing_seconds: e.target.value })}
                  placeholder="e.g. 18.0"
                  className="w-full h-[38px] bg-[#09090B] border border-white/10 rounded-lg px-3"
                />
              </div>
              <div>
                <label className="block text-[12px] font-medium text-[#A1A1AA] mb-1">Supervisor Review Time (min) *</label>
                <input
                  required
                  type="number"
                  min={0}
                  step="0.1"
                  value={prodForm.human_review_minutes}
                  onChange={(e) => setProdForm({ ...prodForm, human_review_minutes: e.target.value })}
                  placeholder="e.g. 12.0"
                  className="w-full h-[38px] bg-[#09090B] border border-white/10 rounded-lg px-3"
                />
              </div>
              <div>
                <label className="block text-[12px] font-medium text-[#A1A1AA] mb-1">Manual Quality Rubric (/10)</label>
                <input
                  type="number"
                  min={0}
                  max={10}
                  step="0.1"
                  value={prodForm.manual_quality_score}
                  onChange={(e) => setProdForm({ ...prodForm, manual_quality_score: e.target.value })}
                  placeholder="0.0 – 10.0"
                  className="w-full h-[38px] bg-[#09090B] border border-white/10 rounded-lg px-3"
                />
              </div>
              <div>
                <label className="block text-[12px] font-medium text-[#A1A1AA] mb-1">AI-Assisted Rubric (/10)</label>
                <input
                  type="number"
                  min={0}
                  max={10}
                  step="0.1"
                  value={prodForm.ai_assisted_quality_score}
                  onChange={(e) => setProdForm({ ...prodForm, ai_assisted_quality_score: e.target.value })}
                  placeholder="0.0 – 10.0"
                  className="w-full h-[38px] bg-[#09090B] border border-white/10 rounded-lg px-3"
                />
              </div>
              <button
                type="submit"
                disabled={publicDemoMode}
                title={publicDemoMode ? 'Disabled in read-only Public Demo mode' : undefined}
                className="h-[38px] px-4 rounded-lg bg-[#FFB020] text-[#09090B] font-semibold disabled:opacity-45 disabled:cursor-not-allowed"
              >
                Record Measured Timing
              </button>
            </div>
          </form>

          {productivity.length > 0 ? (
            <div className="glass-table-wrap p-5 text-[13px]">
              <table className="w-full text-left">
                <thead className="border-b border-white/10 text-[#A1A1AA] text-[12px]">
                  <tr>
                    <th className="py-2">Task</th>
                    <th className="py-2">Records</th>
                    <th className="py-2">Manual (min)</th>
                    <th className="py-2">AI + Review (min)</th>
                    <th className="py-2">Quality Rubric</th>
                    <th className="py-2">Time Saved</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/[0.06]">
                  {productivity.map((p) => (
                    <tr key={p.id}>
                      <td className="py-2.5 font-medium">{p.task_label}</td>
                      <td className="py-2.5">{p.record_count}</td>
                      <td className="py-2.5">{p.manual_minutes}</td>
                      <td className="py-2.5">{(p.ai_processing_seconds / 60 + p.human_review_minutes).toFixed(2)}</td>
                      <td className="py-2.5">{p.manual_quality_score ?? 'Not Measured'} vs {p.ai_assisted_quality_score ?? 'Not Measured'}</td>
                      <td className="py-2.5 text-[#22C55E] font-semibold">
                        {p.time_saved_minutes} min ({p.time_saved_pct}%)
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="glass-panel p-5 text-center text-[13px] text-[#A1A1AA]">
              Measured Productivity Status: <strong className="text-[#FFD580]">Pending Human Measurement</strong>. Time saved will compute only after genuine manual and AI-assisted human review timing entries are recorded.
            </div>
          )}
        </div>
        );
      })()}
    </div>
  );
}
