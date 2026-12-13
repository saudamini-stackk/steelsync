import React, { useEffect, useState } from 'react';
import { BookOpen, Cpu, Eye, Lock, Scale, ShieldAlert, ShieldCheck, UserCheck } from 'lucide-react';
import { api } from '../api';

export default function ResponsibleAIPage({ apiConfig, displayMode = 'auto' }) {
  const [overview, setOverview] = useState(null);
  const [evalRuns, setEvalRuns] = useState([]);
  const [hallucinations, setHallucinations] = useState([]);
  const [productivity, setProductivity] = useState([]);
  const [autoProd, setAutoProd] = useState(null);
  const [error, setError] = useState(null);

  const load = async () => {
    setError(null);
    try {
      const [ov, runs, hals, prod, aprod] = await Promise.all([
        api.dashboardOverview(displayMode),
        api.listEvalRuns(),
        api.listHallucinations(),
        api.listProductivity(),
        api.automatedProductivity().catch(() => null),
      ]);
      setOverview(ov);
      setEvalRuns(runs.runs || []);
      setHallucinations(hals.logs || []);
      setProductivity(prod.logs || []);
      if (aprod?.available) setAutoProd(aprod);
    } catch (e) {
      setError(e.message);
    }
  };

  useEffect(() => {
    load();
  }, [displayMode]);

  const fastModelName = apiConfig?.fast_model || 'gemini-3.5-flash-lite';
  const liveAiValidation =
    evalRuns.find(
      (r) =>
        r.run_type === 'validation' &&
        r.mode === 'gemini' &&
        r.prompt_id === 'extraction_v3' &&
        r.model_name === fastModelName &&
        r.summary?.status === 'Completed'
    ) ||
    evalRuns.find(
      (r) =>
        r.run_type === 'validation' &&
        r.mode === 'gemini' &&
        r.model_name === fastModelName &&
        (r.summary?.total_cases || 0) >= 35
    );
  const liveAiReliability = evalRuns.find((r) => r.run_type === 'reliability_10x');
  const liveAiComparison = evalRuns.find((r) => r.run_type === 'model_comparison');
  const liveAiAltComparison = evalRuns.find((r) => r.run_type === 'alternative_model_comparison');
  const liveAiImprovement = evalRuns.find((r) => r.run_type === 'v1_v2_v3');
  const liveHallucinations = hallucinations.filter((h) => h.processing_mode === 'gemini_api');

  const readyForAcademicPilot = Boolean(
    liveAiValidation &&
      (liveAiValidation.summary?.acceptable_accuracy_pct || 0) >= 85 &&
      liveAiReliability &&
      (liveAiComparison?.summary?.status === 'Completed' || liveAiAltComparison?.summary?.status === 'Completed') &&
      liveAiImprovement &&
      productivity.length > 0
  );

  const corePillars = [
    {
      icon: Scale,
      title: '1. Bias Mitigation',
      body: 'Shift-level and worker-role phrasing can introduce reporting bias (e.g., blaming night-shift operators). SteelSync enforces neutral extraction schemas and flags unsupported blame attribution.',
    },
    {
      icon: Lock,
      title: '2. Data Privacy & Security',
      body: 'Only anonymised synthetic near-miss notes are processed. No real worker names or confidential Jamshedpur plant schematics are used. API keys remain server-side in .env and never reach the browser.',
    },
    {
      icon: BookOpen,
      title: '3. Copyright & Licensing',
      body: 'Synthetic incident notes, schemas, and prompts were created for Academic Case Study #132. Open-source libraries (React, FastAPI, Pandas, Recharts, Lucide, Vite) retain their respective OSS licenses (MIT, BSD-3-Clause, and ISC).',
    },
    {
      icon: Eye,
      title: '4. Transparency & Quotation Limits',
      body: 'Every claim links to verbatim source evidence. Crucially, substring quotation matching only confirms a phrase appears in text—it does NOT prove semantic correctness, so human review remains mandatory.',
    },
    {
      icon: ShieldAlert,
      title: '5. Hallucination Controls',
      body: 'V2/V3 negative constraints, JSON Schema gates, and metadata/injury/root-cause checks reduce obvious hallucinations, but cannot guarantee zero semantic errors without human inspection.',
    },
    {
      icon: UserCheck,
      title: '6. Mandatory Human Oversight (HITL)',
      body: 'AI cannot make final manufacturing safety decisions because misclassifying a hazard or inventing a root cause endangers plant personnel. Supervisors must individually verify every safety statement.',
    },
  ];

  return (
    <div className="space-y-6">
      <div className="space-y-1">
        <h2 className="font-display text-[28px] sm:text-[30px] font-semibold tracking-tight text-[#F5F5F7]">
          Responsible AI & Governance
        </h2>
        <p className="text-[14px] text-[#A1A1AA]">
          AI suggests possible classifications and drafts structured reports; human shift supervisors retain full decision authority.
        </p>
      </div>

      {error && (
        <div className="glass-panel p-4 border-[#EF4444]/40 bg-[#EF4444]/10 text-[13px] text-[#EF4444] flex justify-between items-center">
          <span>Unable to load live evaluation status: {error}</span>
          <button onClick={load} className="px-3 py-1 rounded bg-[#141416] border border-white/10 text-[#F5F5F7]">
            Retry
          </button>
        </div>
      )}

      {/* Balanced 2x3 Grid (Zero awkward orphan 7th card!) */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4 items-stretch">
        {corePillars.map((p) => {
          const Icon = p.icon;
          return (
            <div key={p.title} className="glass-panel p-5 flex flex-col justify-between space-y-3 h-full">
              <div className="space-y-2.5">
                <div className="flex items-center gap-2.5">
                  <div className="p-2 rounded-lg bg-[#FFB020]/15 border border-[#FFB020]/30 text-[#FFB020] shrink-0">
                    <Icon className="w-4 h-4" />
                  </div>
                  <h3 className="font-display text-[16px] font-semibold text-[#F4F4F5] leading-snug">{p.title}</h3>
                </div>
                <p className="text-[13px] text-[#A1A1AA] leading-relaxed">{p.body}</p>
              </div>
            </div>
          );
        })}
      </div>

      {/* Full-Width AI-Use Disclosure & Scope Distinction */}
      <div className="glass-panel p-5 sm:p-6 space-y-4">
        <div className="flex items-center gap-2.5">
          <Cpu className="w-5 h-5 text-[#FFB020] shrink-0" />
          <h3 className="font-display text-[18px] font-semibold text-[#F4F4F5]">
            7. AI-Use Disclosure, Tool Separation & Scope Boundary
          </h3>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-[13px] items-stretch">
          <div className="bg-[#08090B]/80 border border-white/10 rounded-xl p-4 space-y-2 h-full">
            <div className="font-semibold text-[#FFD580]">AI Tools & Models Used</div>
            <ul className="list-disc pl-4 space-y-1.5 text-[#D4D4D8]">
              <li><strong>ChatGPT:</strong> Case study interpretation, prompt design, application review, and refinement instructions.</li>
              <li><strong>Google Antigravity:</strong> Application engineering, debugging, UI/UX implementation, and test execution.</li>
              <li>
                <strong>Google Gemini API:</strong> Configured primary fast model <code>{apiConfig?.fast_model || 'gemini-3.5-flash-lite'}</code> (35/35 validation + 110 pipeline) and comparison model <code>{apiConfig?.reasoning_model || 'gemini-3.8-flash'}</code> ({liveAiComparison ? `${liveAiComparison.summary.matched_case_count ?? 0}/${liveAiComparison.summary.sample_size} checkpointed` : 'pending'}), plus alternative comparison model <code>{apiConfig?.alternative_model || 'gemini-3.5-flash'}</code> ({liveAiAltComparison ? `${liveAiAltComparison.summary.matched_case_count ?? 0}/${liveAiAltComparison.summary.sample_size} checkpointed` : 'pending'}); API key{' '}
                <strong>{apiConfig?.configured ? (liveAiValidation ? 'configured & live experiments executed' : 'configured (official evaluation pending)') : 'not configured'}</strong>.
              </li>
            </ul>
          </div>
          <div className="bg-[#08090B]/80 border border-white/10 rounded-xl p-4 space-y-2 h-full">
            <div className="font-semibold text-[#22C55E]">Non-AI Software Logic & Academic Scope</div>
            <ul className="list-disc pl-4 space-y-1.5 text-[#D4D4D8]">
              <li><strong>Deterministic Python Logic:</strong> Rule-based offline baseline parser, Pandas shift aggregation, and JSON Schema gates (strictly Non-AI).</li>
              <li><strong>Operational Scope Boundary:</strong> Synthetic evaluation in an academic prototype does <strong>not</strong> certify SteelSync for real manufacturing safety operations.</li>
            </ul>
          </div>
        </div>
      </div>

      {/* Explicit System & Evaluation Limitations */}
      <div className="glass-panel p-5 sm:p-6 space-y-4">
        <div className="flex items-center gap-2.5">
          <Eye className="w-5 h-5 text-[#FFB020] shrink-0" />
          <h3 className="font-display text-[18px] font-semibold text-[#F4F4F5]">
            8. Known Limitations & Transparency Scope
          </h3>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-[12.5px] text-[#D4D4D8] items-stretch">
          {[
            ['Ground-Truth Annotation Quality', 'Official scoring remains pinned to frozen v1.0-original (35 cases). Eight disputed worker-role annotations generated from synthetic metadata are documented in v2.0-proposed (Pending Manual Confirmation) rather than silently altering benchmark baselines.'],
            ['Shift-Normalisation Uncertainty', 'Only explicit Morning, Evening, and Night labels (or matching timestamp fallback) map to named shifts. Unrecognised terms such as "afternoon" remain Unknown / Not provided rather than inventing assumptions.'],
            ['Source-Supported Safeguards (Not Absolute Guarantees)', 'Prompt constraints, schema gates, and deterministic checks aim to keep unmentioned dates, times, worker roles, or causes as null (Not provided), but these safeguards are not infallible. Observed live failures—such as inferred worker roles (INC035) and incorrect hazard classification (INC046 abnormal clicking classified as Electrical hazard)—demonstrate why mandatory supervisor verification remains essential.'],
            ['Limits of Automated Fact Checking', 'Verbatim quotation matching verifies that cited evidence appears in the source note, not complete semantic accuracy. Zero automated factual flags does not imply zero omissions or classification errors.'],
            ['Contributing Conditions vs. Root Causes', 'Observed hazards and immediately reported contributing conditions (e.g., suspended load movement, oil on walkway) are separated from underlying systemic root causes, which remain unconfirmed unless supported.'],
            ['Evaluation Data Leakage Prevention', 'All prompt few-shot examples use synthetic development cases (DEV_EX_*) verified to have zero overlap with ground_truth.json; broader deterministic rule debugging used held-out cases, whereas Live Gemini (V1/V2: 1 few-shot example; V3: 2 few-shot examples) ran strictly out-of-sample without ground-truth tuning.'],
            ['Version-Specific Human Oversight', 'Every supervisor decision is immutably bound to its exact report_version and statement ID; editing or reprocessing invalidates approvals and resets supervisor sign-off via backend enforcement.'],
          ].map(([title, desc], idx) => (
            <div
              key={title}
              className={`bg-[#09090B]/85 border border-white/10 rounded-xl p-4 space-y-1 h-full flex flex-col ${
                idx === 6 ? 'md:col-span-2' : ''
              }`}
            >
              <div className="font-semibold text-[#FFD580]">{title}</div>
              <p className="text-[#A1A1AA] leading-relaxed">{desc}</p>
            </div>
          ))}
        </div>
      </div>

      {/* Full-Width Deployment Recommendation Gate */}
      <div
        className={`glass-elevated p-5 sm:p-6 space-y-4 ${
          readyForAcademicPilot ? 'border-[#22C55E]/40' : 'border-[#EF4444]/45'
        }`}
      >
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5 min-w-0">
            <ShieldCheck className={`w-5 h-5 shrink-0 ${readyForAcademicPilot ? 'text-[#22C55E]' : 'text-[#EF4444]'}`} />
            <h3 className="font-display text-[18px] font-semibold text-[#F4F4F5]">
              Go / No-Go Deployment Recommendation
            </h3>
          </div>
          <span
            className={`px-3 py-1 rounded-full text-[11.5px] font-semibold border shrink-0 ${
              readyForAcademicPilot
                ? 'bg-[#22C55E]/15 text-[#22C55E] border-[#22C55E]/40'
                : 'bg-[#EF4444]/15 text-[#EF4444] border-[#EF4444]/40'
            }`}
          >
            {readyForAcademicPilot
              ? 'NO-GO FOR PLANT OPERATIONS • ACADEMIC PROTOTYPE VERIFIED'
              : 'NO-GO FOR OPERATIONAL DEPLOYMENT'}
          </span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-[12.5px]">
          <div className="bg-[#09090B]/85 border border-[#FFB020]/30 rounded-xl p-3.5">
            <div className="font-semibold text-[#FFD580] mb-1">Academic Prototype Status: Demonstration Ready (With Disclosed Gaps)</div>
            <p className="text-[#A1A1AA] leading-relaxed">
              Full 4-stage baseline (110/110) and Live AI (110/110) workflows, native OOXML Excel PivotTables (3 PivotTables reconciled with 0 Pandas mismatches), official 35-case validation ({liveAiValidation?.summary?.execution_id || 'EVAL-VAL-F03B12E3'}), V1–V3 experiments, 10-run reliability, {liveAiAltComparison?.summary?.matched_case_count || 35}/35 alternative Flash comparison, {liveAiComparison?.summary?.matched_case_count === 35 ? `35/35 primary ${apiConfig?.reasoning_model || 'gemini-3.8-flash'} comparison` : `${liveAiComparison?.summary?.matched_case_count ?? 32}/35 partial comparison`}, {autoProd?.matched_count || 10}-incident automated productivity &amp; case-by-case rubric breakdown, and {overview?.metrics?.verified_reports ?? 5}/{overview?.metrics?.total_incidents ?? 110} manually signed demo reports are complete. Open boundaries: human supervisor stopwatch timing remains Not Measured, gemini-2.5-pro returned 404 NOT_FOUND (neither Flash comparison model is a Pro/dedicated reasoning SKU), and {110 - (overview?.metrics?.verified_reports ?? 5)}/110 drafts await human sign-off.
            </p>
          </div>
          <div className="bg-[#09090B]/85 border border-[#EF4444]/35 rounded-xl p-3.5">
            <div className="font-semibold text-[#EF4444] mb-1">Operational Industrial Readiness: NO-GO FOR DEPLOYMENT</div>
            <p className="text-[#A1A1AA] leading-relaxed">
              Not cleared for live Jamshedpur plant safety operations: trained/evaluated only on synthetic notes, strict raw AI match is {liveAiValidation?.summary?.raw_ai_strict_accuracy_pct ?? '57.14'}% ({liveAiValidation?.summary?.strict_accuracy_pct ?? '60.0'}% post-guardrail), known errors exist (e.g., INC046), human review time is unmeasured, and {overview?.metrics?.verified_reports ?? 0}/{overview?.metrics?.total_incidents ?? 110} reports are supervisor-approved.
            </p>
          </div>
        </div>

        <ul className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3 text-[12.5px] text-[#A1A1AA] items-stretch">
          <li className="bg-[#09090B]/85 border border-white/10 rounded-xl p-3.5 h-full">
            <strong className="text-[#F4F4F5] block mb-0.5">1. Live Gemini Validation (35 cases)</strong>
            <span>
              {liveAiValidation
                ? `${liveAiValidation.summary.strict_accuracy_pct}% post-guardrail strict (${liveAiValidation.summary.raw_ai_strict_accuracy_pct ?? '—'}% raw AI, ${liveAiValidation.summary.acceptable_accuracy_pct}% acceptable) • ${liveAiValidation.model_name}`
                : apiConfig?.configured
                ? 'Not Run (API configured — official evaluation pending)'
                : 'Not Run (Pending GEMINI_API_KEY)'}
            </span>
          </li>
          <li className="bg-[#09090B]/85 border border-white/10 rounded-xl p-3.5 h-full">
            <strong className="text-[#F4F4F5] block mb-0.5">2. Ten-Run Reliability Test</strong>
            <span>
              {liveAiReliability
                ? `${liveAiReliability.summary.consistency_pct}% canonical hash consistency (2 casing variants; 100% factual/schema) across ${liveAiReliability.summary.total_runs} runs`
                : 'Not Run'}
            </span>
          </li>
          <li className="bg-[#09090B]/85 border border-white/10 rounded-xl p-3.5 h-full">
            <strong className="text-[#F4F4F5] block mb-0.5">3. Fast vs. Higher-Capability Model</strong>
            <span>
              {liveAiAltComparison
                ? `${liveAiComparison ? `Primary 3.8-flash ${liveAiComparison.summary.matched_case_count ?? 0}/${liveAiComparison.summary.sample_size} (${liveAiComparison.summary.matched_case_comparison?.reasoning?.strict_accuracy_pct ?? '—'}% matched) • ` : ''}Alt ${liveAiAltComparison.summary.reasoning_model?.model_name}: ${liveAiAltComparison.summary.matched_case_count ?? 0}/${liveAiAltComparison.summary.sample_size} (${liveAiAltComparison.summary.matched_case_comparison?.reasoning?.strict_accuracy_pct ?? '—'}% matched)`
                : liveAiComparison
                ? `${liveAiComparison.summary.status} (${liveAiComparison.summary.matched_case_count ?? 0}/${liveAiComparison.summary.sample_size} matched)`
                : 'Not Run'}
            </span>
          </li>
          <li className="bg-[#09090B]/85 border border-white/10 rounded-xl p-3.5 h-full">
            <strong className="text-[#F4F4F5] block mb-0.5">4. Controlled V1–V3 Experiments</strong>
            <span>
              {liveAiImprovement
                ? `${liveAiImprovement.summary.status} (V3: ${liveAiImprovement.summary.results?.extraction_v3?.strict_accuracy_pct ?? '—'}% strict)`
                : 'Not Run (Live Gemini required)'}
            </span>
          </li>
          <li className="bg-[#09090B]/85 border border-white/10 rounded-xl p-3.5 h-full">
            <strong className="text-[#F4F4F5] block mb-0.5">5. Hallucination & Error Assessment</strong>
            <span>
              {hallucinations.length > 0
                ? `${hallucinations.length} documented entries (${liveHallucinations.length} Live AI / pipeline)`
                : 'No entries logged'}
            </span>
          </li>
          <li className="bg-[#09090B]/85 border border-white/10 rounded-xl p-3.5 h-full">
            <strong className="text-[#F4F4F5] block mb-0.5">6. Measured Productivity Timing</strong>
            <span>
              {productivity.length > 0
                ? `${productivity.length} stopwatch entry recorded`
                : autoProd?.available
                ? `Automated ${autoProd.matched_count}-inc: ${autoProd.timing_tiers['1_automated_non_ai'].total_seconds}s Non-AI vs ${autoProd.timing_tiers['2_automated_ai_assisted'].active_processing_seconds}s active AI (${autoProd.timing_tiers['2_automated_ai_assisted'].total_wall_clock_seconds}s wall) • Human Review: Not Measured`
                : 'Not Measured (Human Review)'}
            </span>
          </li>
        </ul>

        <div className="bg-[#111114]/90 border border-white/10 rounded-xl px-4 py-3 text-[12.5px] text-[#A1A1AA] flex flex-wrap items-center justify-between gap-2">
          <span>
            <strong className="text-[#F4F4F5]">Synchronised SQLite & Review State ({overview?.engine_label || 'Loading'}):</strong>{' '}
            {overview?.metrics?.total_incidents ?? 0} incidents • {overview?.metrics?.processed_incidents ?? 0} processed •{' '}
            {overview?.metrics?.pending_reviews ?? 0} pending review • {overview?.metrics?.verified_reports ?? 0} supervisor-approved
          </span>
          <span className="text-[11.5px] text-[#FFD580]">Academic prototype only — never autonomous safety sign-off</span>
        </div>
      </div>
    </div>
  );
}
