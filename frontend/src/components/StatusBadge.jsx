import React from 'react';

const STYLES = {
  // Positive / Verified States (Green ONLY when genuinely passed or human-verified)
  Approved: 'bg-[#22C55E]/15 text-[#22C55E] border-[#22C55E]/35',
  'Supervisor Approved': 'bg-[#22C55E]/15 text-[#22C55E] border-[#22C55E]/35',
  'Fact supported': 'bg-[#22C55E]/15 text-[#22C55E] border-[#22C55E]/35',
  'Human verified': 'bg-[#22C55E]/15 text-[#22C55E] border-[#22C55E]/35',
  'Evidence quotation matched': 'bg-[#22C55E]/15 text-[#22C55E] border-[#22C55E]/35',
  Correct: 'bg-[#22C55E]/15 text-[#22C55E] border-[#22C55E]/35',
  Passed: 'bg-[#22C55E]/15 text-[#22C55E] border-[#22C55E]/35',
  gemini_api: 'bg-[#22C55E]/15 text-[#22C55E] border-[#22C55E]/35',

  // Attention / Partial / Recurring Hazard States (Amber — never green for hazards!)
  'Recurring across shifts': 'bg-[#FFB020]/15 text-[#FFD580] border-[#FFB020]/35',
  'Single known shift': 'bg-white/10 text-[#E4E4E7] border-white/20',
  Corrected: 'bg-[#FFB020]/15 text-[#FFD580] border-[#FFB020]/40',
  'Partly Correct': 'bg-[#FFB020]/15 text-[#FFD580] border-[#FFB020]/40',
  'Corrected by Verification Gate': 'bg-[#FFB020]/15 text-[#FFD580] border-[#FFB020]/40',
  Pending: 'bg-[#FFB020]/15 text-[#FFD580] border-[#FFB020]/40',
  'Pending supervisor review': 'bg-[#FFB020]/15 text-[#FFD580] border-[#FFB020]/40',
  'Pending Supervisor Review': 'bg-[#FFB020]/15 text-[#FFD580] border-[#FFB020]/40',
  'Pending human verification': 'bg-[#FFB020]/15 text-[#FFD580] border-[#FFB020]/40',
  'Factual support requiring review': 'bg-[#FFB020]/15 text-[#FFD580] border-[#FFB020]/40',
  'Draft - Pending Supervisor Review': 'bg-[#FFB020]/15 text-[#FFD580] border-[#FFB020]/40',
  'Approved (Prior Scope) — Additional Field Review Required': 'bg-[#FFB020]/20 text-[#FFD580] border-[#FFB020]/50',
  'Classification requires supervisor verification': 'bg-[#FFB020]/15 text-[#FFD580] border-[#FFB020]/40',
  'Worker role not stated verbatim — verify': 'bg-[#FFB020]/15 text-[#FFD580] border-[#FFB020]/40',
  Running: 'bg-[#FFB020]/20 text-[#FFB020] border-[#FFB020]/50',

  // Failure / Rejection States (Red)
  Rejected: 'bg-[#EF4444]/15 text-[#EF4444] border-[#EF4444]/40',
  Failed: 'bg-[#EF4444]/15 text-[#EF4444] border-[#EF4444]/40',
  Wrong: 'bg-[#EF4444]/15 text-[#EF4444] border-[#EF4444]/40',
  'Fact contradicted': 'bg-[#EF4444]/15 text-[#EF4444] border-[#EF4444]/40',
  'Unsupported statement': 'bg-[#EF4444]/15 text-[#EF4444] border-[#EF4444]/40',
  'Supervisor Rejected / Needs Correction': 'bg-[#EF4444]/15 text-[#EF4444] border-[#EF4444]/40',

  // Unverifiable / Indeterminate States (Muted Neutral Slate — distinct from Wrong/Failed)
  Unverifiable: 'bg-slate-500/15 text-slate-300 border-slate-400/30',
  'Fact unverifiable': 'bg-slate-500/15 text-slate-300 border-slate-400/30',

  // Engine & Neutral States
  deterministic_non_ai: 'bg-white/10 text-[#F4F4F5] border-white/20',
  'Deterministic Non-AI Baseline': 'bg-white/10 text-[#F4F4F5] border-white/20',
  'Unknown shift / Insufficient information': 'bg-white/5 text-[#A1A1AA] border-white/15',
  Ready: 'bg-white/5 text-[#A1A1AA] border-white/15',
};

export default function StatusBadge({ label, variant, title, className = '' }) {
  const cls = STYLES[variant || label] || 'bg-white/5 text-[#A1A1AA] border-white/15';
  return (
    <span
      title={title || label}
      className={`inline-flex items-center min-h-[22px] px-2.5 py-0.5 rounded-full text-[11.5px] font-medium leading-none border whitespace-nowrap ${cls} ${className}`}
    >
      {label}
    </span>
  );
}
