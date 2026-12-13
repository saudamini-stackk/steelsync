import React, { useState } from 'react';
import {
  BarChart3,
  BookOpen,
  CheckSquare,
  ChevronLeft,
  ChevronRight,
  Cpu,
  Database,
  FileText,
  FlaskConical,
  LayoutDashboard,
  ShieldCheck,
  Workflow,
} from 'lucide-react';

const NAV_GROUPS = [
  {
    group: 'Plant Operations',
    items: [
      { id: 'overview', label: 'Overview Dashboard', icon: LayoutDashboard },
      { id: 'incidents', label: 'Incident Management', icon: Database },
      { id: 'pipeline', label: 'AI Prompt Pipeline', icon: Workflow },
    ],
  },
  {
    group: 'Intelligence & Review',
    items: [
      { id: 'analytics', label: 'Hazard Analytics', icon: BarChart3 },
      { id: 'reports', label: 'Incident Reports', icon: FileText },
      { id: 'review', label: 'Supervisor Review', icon: CheckSquare },
    ],
  },
  {
    group: 'Engineering & Governance',
    items: [
      { id: 'prompts', label: 'Prompt Library', icon: BookOpen },
      { id: 'evaluation', label: 'Testing & Evaluation', icon: FlaskConical },
      { id: 'responsible', label: 'Responsible AI', icon: ShieldCheck },
    ],
  },
];

const ALL_ITEMS = NAV_GROUPS.flatMap((g) => g.items);

function SteelSyncLogo() {
  return (
    <svg width="34" height="34" viewBox="0 0 36 36" fill="none" aria-label="SteelSync mark" className="shrink-0">
      <rect x="1.5" y="1.5" width="33" height="33" rx="9" fill="#141416" stroke="rgba(255,176,32,0.45)" strokeWidth="1.2" />
      <path d="M18 7L27 12.2V23.8L18 29L9 23.8V12.2L18 7Z" stroke="#FFB020" strokeWidth="1.6" strokeLinejoin="round" />
      <path d="M12.5 15.2L18 12L23.5 15.2M12.5 20.8L18 24L23.5 20.8" stroke="#FFD580" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="18" cy="18" r="2.2" fill="#FFB020" />
    </svg>
  );
}

export default function Layout({
  activePage,
  onNavigate,
  apiConfig,
  activeEngineLabel,
  displayMode = 'auto',
  onDisplayModeChange,
  availableModes,
  children,
}) {
  const [collapsed, setCollapsed] = useState(() =>
    typeof window !== 'undefined' ? window.innerWidth < 1024 : false
  );

  return (
    <div className="min-h-screen flex bg-[#09090B] text-[#F4F4F5]">
      {/* Fixed, independently scrollable smoked-glass sidebar */}
      <aside
        className={`no-print ${
          collapsed ? 'w-[72px]' : 'w-[272px]'
        } shrink-0 sticky top-0 h-screen border-r border-white/[0.09] glass-nav flex flex-col transition-all duration-200 z-30`}
      >
        <div className="min-h-[68px] py-2.5 px-3.5 border-b border-white/10 flex items-center justify-between gap-2 shrink-0">
          {!collapsed ? (
            <div className="flex items-center gap-2.5 min-w-0">
              <SteelSyncLogo />
              <div className="min-w-0">
                <div className="font-display font-bold text-[15px] tracking-wider text-[#F5F5F7]">
                  STEEL<span className="text-[#FFB020]">SYNC</span>
                </div>
                <div className="text-[11px] leading-snug text-[#A1A1AA]">
                  From incidents to intelligence.
                </div>
              </div>
            </div>
          ) : (
            <div className="mx-auto">
              <SteelSyncLogo />
            </div>
          )}
          {!collapsed && (
            <button
              onClick={() => setCollapsed(true)}
              title="Collapse sidebar"
              aria-label="Collapse sidebar"
              className="p-1.5 rounded-lg border border-white/10 text-[#A1A1AA] hover:text-[#FFB020] hover:border-[#FFB020]/40 transition-colors"
            >
              <ChevronLeft className="w-4 h-4" />
            </button>
          )}
        </div>

        {collapsed && (
          <div className="px-2 pt-2 flex justify-center">
            <button
              onClick={() => setCollapsed(false)}
              title="Expand sidebar"
              aria-label="Expand sidebar"
              className="w-full py-1.5 rounded-lg border border-white/10 text-[#A1A1AA] hover:text-[#FFB020] hover:border-[#FFB020]/40 flex justify-center transition-colors"
            >
              <ChevronRight className="w-4 h-4" />
            </button>
          </div>
        )}

        <nav className="flex-1 px-2.5 py-3 space-y-4 overflow-y-auto">
          {NAV_GROUPS.map((grp) => (
            <div key={grp.group} className="space-y-1">
              {!collapsed && (
                <div className="px-3 pb-1 text-[11px] font-semibold uppercase tracking-wider text-[#71717A]">
                  {grp.group}
                </div>
              )}
              {grp.items.map((item) => {
                const Icon = item.icon;
                const active = activePage === item.id;
                return (
                  <button
                    key={item.id}
                    onClick={() => onNavigate(item.id)}
                    title={item.label}
                    className={`relative w-full flex items-center gap-3 px-3 py-2 rounded-lg text-[13px] font-medium transition-all duration-150 ${
                      active
                        ? 'bg-[#FFB020]/12 text-[#FFD580] border border-[#FFB020]/30'
                        : 'text-[#A1A1AA] hover:text-[#F5F5F7] hover:bg-white/[0.04] border border-transparent'
                    } ${collapsed ? 'justify-center px-0' : ''}`}
                  >
                    {active && (
                      <span
                        aria-hidden="true"
                        className="absolute left-0 top-1.5 bottom-1.5 w-[3px] rounded-r bg-[#FFB020] shadow-[0_0_10px_rgba(255,176,32,0.8)]"
                      />
                    )}
                    <Icon className={`w-4 h-4 shrink-0 ${active ? 'text-[#FFB020]' : ''}`} />
                    {!collapsed && <span className="truncate">{item.label}</span>}
                  </button>
                );
              })}
            </div>
          ))}
        </nav>

        <div className="p-3 border-t border-white/10 text-[12px] shrink-0">
          {!collapsed ? (
            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <span className="text-[#A1A1AA] flex items-center gap-1.5">
                  <Cpu className="w-3.5 h-3.5 text-[#FFB020]" /> Gemini API
                </span>
                <span
                  title={
                    apiConfig?.public_demo_mode
                      ? 'Public Demo Mode: displays saved historical Gemini outputs in read-only mode; no API key required or exposed.'
                      : undefined
                  }
                  className={`px-2 py-0.5 rounded-full text-[11px] font-medium border ${
                    apiConfig?.configured
                      ? 'bg-[#22C55E]/15 text-[#22C55E] border-[#22C55E]/35'
                      : 'bg-[#FFB020]/15 text-[#FFD580] border-[#FFB020]/35'
                  }`}
                >
                  {apiConfig?.public_demo_mode
                    ? 'Read-Only Demo'
                    : apiConfig?.configured
                    ? 'Configured'
                    : 'Not Configured'}
                </span>
              </div>
              <div className="text-[11px] text-[#71717A] truncate">
                Jamshedpur Plant • Case #132 (Var B)
              </div>
            </div>
          ) : (
            <div
              className="flex justify-center"
              title={
                apiConfig?.public_demo_mode
                  ? 'Public Demo Mode (Read-Only Historical Outputs)'
                  : apiConfig?.configured
                  ? 'Gemini API Configured'
                  : 'Gemini API Not Configured'
              }
            >
              <span
                className={`w-2.5 h-2.5 rounded-full ${
                  apiConfig?.configured ? 'bg-[#22C55E]' : 'bg-[#FFB020]'
                }`}
              />
            </div>
          )}
        </div>
      </aside>

      {/* Main Content with clean translucent sticky global header */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="no-print sticky top-0 z-20 h-16 px-6 lg:px-8 border-b border-white/10 glass-nav flex items-center justify-between gap-4">
          <div className="min-w-0 flex items-center gap-3">
            <h1 className="font-display font-semibold text-lg text-[#F4F4F5] truncate">
              {ALL_ITEMS.find((n) => n.id === activePage)?.label}
            </h1>
            {activeEngineLabel && (
              <span
                className={`hidden sm:inline-flex items-center px-2.5 py-0.5 rounded-full text-[11px] font-medium border ${
                  activeEngineLabel.includes('Gemini')
                    ? 'bg-[#22C55E]/15 text-[#22C55E] border-[#22C55E]/35'
                    : activeEngineLabel.includes('Baseline')
                    ? 'bg-white/10 text-[#F4F4F5] border-white/20'
                    : 'bg-[#FFB020]/15 text-[#FFD580] border-[#FFB020]/35'
                }`}
              >
                {apiConfig?.public_demo_mode && activeEngineLabel.includes('Gemini')
                  ? `${activeEngineLabel} (Historical)`
                  : activeEngineLabel}
              </span>
            )}
            {apiConfig?.public_demo_mode && (
              <span
                title="Public Demo Mode (Read-Only): Displaying pre-executed historical Gemini & Non-AI baseline outputs. New AI runs, edits, and supervisor approvals are disabled; NO-GO for operational manufacturing use."
                className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-medium border border-[#FFB020]/40 bg-[#FFB020]/12 text-[#FFD580] cursor-help"
              >
                <span className="w-1.5 h-1.5 rounded-full bg-[#FFB020]" />
                Public Demo • Read-Only
              </span>
            )}
          </div>
          <div className="flex items-center gap-2 text-[12px] shrink-0">
            {(availableModes?.gemini_api || availableModes?.deterministic_non_ai) && onDisplayModeChange && (
              <div
                role="group"
                aria-label="Stored Engine View"
                className="inline-flex items-center rounded-lg border border-white/10 bg-[#101114]/95 p-0.5 text-[11.5px]"
              >
                {[
                  { id: 'auto', label: 'Auto' },
                  ...(availableModes?.gemini_api ? [{ id: 'gemini_api', label: 'Live AI' }] : []),
                  ...(availableModes?.deterministic_non_ai ? [{ id: 'deterministic_non_ai', label: 'Baseline' }] : []),
                ].map((opt) => (
                  <button
                    key={opt.id}
                    type="button"
                    onClick={() => onDisplayModeChange(opt.id)}
                    className={`px-2.5 py-1 rounded-md font-medium transition-colors ${
                      displayMode === opt.id
                        ? 'bg-[#FFB020] text-[#09090B]'
                        : 'text-[#A1A1AA] hover:text-[#F4F4F5]'
                    }`}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>
            )}
            <span className="hidden md:inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg border border-white/10 bg-[#101114]/90 text-[#A1A1AA]">
              Fast: <strong className="font-mono text-[11.5px] text-[#F4F4F5]">{apiConfig?.fast_model || 'gemini-3.5-flash-lite'}</strong>
            </span>
            <span className="hidden lg:inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg border border-white/10 bg-[#101114]/90 text-[#A1A1AA]">
              Reasoning: <strong className="font-mono text-[11.5px] text-[#F4F4F5]">{apiConfig?.reasoning_model || 'gemini-3.8-flash'}</strong>
            </span>
          </div>
        </header>

        <main className="flex-1 p-6 lg:p-8 max-w-[1600px] w-full mx-auto min-w-0">{children}</main>
      </div>
    </div>
  );
}
