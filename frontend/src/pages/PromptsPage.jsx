import React, { useEffect, useRef, useState } from 'react';
import { AlertCircle, Copy, GitCompare, Play, RotateCcw, Save, ShieldCheck } from 'lucide-react';
import { api } from '../api';
import { JsonViewer } from '../components/UI';

const CATEGORY_GROUPS = [
  { key: 'extraction', label: 'Extraction (V1–V3)' },
  { key: 'classification', label: 'Classification' },
  { key: 'counting', label: 'Counting' },
  { key: 'report_generation', label: 'Report Generation' },
];

function AutoTextarea({ value, onChange, minRows = 2 }) {
  const ref = useRef(null);
  useEffect(() => {
    if (ref.current) {
      ref.current.style.height = 'auto';
      ref.current.style.height = `${Math.min(Math.max(ref.current.scrollHeight + 2, minRows * 26), 288)}px`;
    }
  }, [value, minRows]);

  return (
    <textarea
      ref={ref}
      rows={minRows}
      value={value}
      onChange={onChange}
      className="w-full bg-[#070708]/90 border border-white/10 focus:border-[#FFB020]/50 focus:outline-none rounded-xl p-3 text-[13px] font-mono text-zinc-200 leading-relaxed resize-y"
    />
  );
}

export default function PromptsPage({ apiConfig, publicDemoMode = false }) {
  const [prompts, setPrompts] = useState([]);
  const [selectedId, setSelectedId] = useState('extraction_v3');
  const [editBlocks, setEditBlocks] = useState(null);
  const [showCompare, setShowCompare] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [testNote, setTestNote] = useState(
    'During the evening shift, a rigger stumbled near Annealing Bay 9 after stepping onto loose floor tiles along the catwalk. No injury occurred.'
  );
  const [testOutput, setTestOutput] = useState(null);
  const [testing, setTesting] = useState(false);
  const [msg, setMsg] = useState(null);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.listPrompts();
      const list = res.prompts || [];
      setPrompts(list);
      if (list.length > 0 && !list.some((p) => p.prompt_id === selectedId)) {
        setSelectedId(list[0].prompt_id);
      }
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const current = prompts.find((p) => p.prompt_id === selectedId);
  const v1 = prompts.find((p) => p.prompt_id === 'extraction_v1');
  const v2 = prompts.find((p) => p.prompt_id === 'extraction_v2');
  const v3 = prompts.find((p) => p.prompt_id === 'extraction_v3');

  const hasUnsavedChanges = Boolean(
    current &&
      editBlocks &&
      (editBlocks.role !== current.blocks.role ||
        editBlocks.context !== current.blocks.context ||
        editBlocks.task !== current.blocks.task ||
        editBlocks.constraintsText !== current.blocks.constraints.join('\n') ||
        editBlocks.format !== current.blocks.format)
  );

  useEffect(() => {
    if (current) {
      setEditBlocks({
        role: current.blocks.role,
        context: current.blocks.context,
        task: current.blocks.task,
        constraintsText: current.blocks.constraints.join('\n'),
        format: current.blocks.format,
      });
    }
  }, [selectedId, prompts]);

  const copyPrompt = () => {
    if (!current) return;
    const text = `Role:\n${current.blocks.role}\n\nContext:\n${current.blocks.context}\n\nTask:\n${current.blocks.task}\n\nConstraints:\n${current.blocks.constraints.map((c) => `- ${c}`).join('\n')}\n\nExamples:\n${JSON.stringify(current.blocks.examples, null, 2)}\n\nFormat:\n${current.blocks.format}`;
    navigator.clipboard.writeText(text);
    setMsg('Copied complete 6-block prompt to clipboard.');
  };

  const saveEdit = async () => {
    if (!current || !editBlocks) return;
    try {
      await api.updatePrompt(current.prompt_id, {
        blocks: {
          ...current.blocks,
          role: editBlocks.role,
          context: editBlocks.context,
          task: editBlocks.task,
          constraints: editBlocks.constraintsText.split('\n').map((s) => s.trim()).filter(Boolean),
          format: editBlocks.format,
        },
      });
      setMsg('Prompt override saved to SQLite.');
      load();
    } catch (e) {
      setMsg(e.message);
    }
  };

  const resetPrompt = async () => {
    if (!current) return;
    await api.resetPrompt(current.prompt_id);
    setMsg('Prompt reset to original file baseline.');
    load();
  };

  const runLiveTest = async () => {
    if (!current || !apiConfig?.configured) return;
    setTesting(true);
    setTestOutput(null);
    try {
      const res = await api.testPrompt({
        prompt_id: current.prompt_id,
        incident_id: 'DEV_TEST',
        incident_note: testNote,
        model_name: apiConfig?.fast_model,
      });
      setTestOutput(res);
    } catch (e) {
      setMsg(e.message);
    } finally {
      setTesting(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-1">
          <h2 className="font-display text-[28px] sm:text-[30px] font-semibold tracking-tight text-[#F5F5F7]">
            Prompt Engineering Library
          </h2>
          <p className="text-[14px] text-[#A1A1AA]">
            Strict 6-block structure (<strong>1. Role → 2. Context → 3. Task → 4. Constraints → 5. Examples → 6. Format</strong>) with leakage-free development examples.
          </p>
        </div>

        <div className="flex items-center gap-2.5">
          {msg && <span className="text-[12.5px] text-[#FFD580]">{msg}</span>}
          <button
            onClick={() => setShowCompare((s) => !s)}
            className="px-3.5 py-2 rounded-lg border border-white/10 bg-[#141416] text-[13px] hover:border-[#FFB020]/50 flex items-center gap-1.5"
          >
            <GitCompare className="w-4 h-4 text-[#FFB020]" />
            {showCompare ? 'Hide V1–V3 Diff' : 'Compare V1 / V2 / V3'}
          </button>
        </div>
      </div>

      {/* Leakage Audit Confirmation Banner */}
      <div className="glass-panel p-3.5 border-[#22C55E]/30 flex items-center gap-2.5 text-[12.5px] text-[#D4D4D8]">
        <ShieldCheck className="w-4 h-4 text-[#22C55E] shrink-0" />
        <span>
          <strong>Leakage-Free Prompt Examples Verified:</strong> All few-shot examples use independent synthetic development IDs (<code>DEV_EX_01</code>, <code>DEV_EX_AMB_01</code>, <code>DEV_EX_CLS_01</code>, <code>DEV_EX_CNT_01/02</code>) with zero overlap against the 35 held-out validation cases.
        </span>
      </div>

      {error && (
        <div className="glass-panel p-4 border-[#EF4444]/40 bg-[#EF4444]/10 text-[13px] text-[#EF4444] flex justify-between items-center">
          <span>Failed to load Prompt Library: {error}</span>
          <button onClick={load} className="px-3 py-1 rounded bg-[#141416] border border-white/10 text-[#F5F5F7]">
            Retry
          </button>
        </div>
      )}

      {/* Controlled V1 -> V2 -> V3 Comparison */}
      {showCompare && v1 && v2 && v3 && (
        <div className="glass-amber p-5 space-y-4">
          <div>
            <h3 className="font-display text-[17px] font-semibold text-[#FFB020]">
              Controlled Single-Variable Prompt Diff (V1 → V2 → V3)
            </h3>
            <p className="text-[12.5px] text-[#A1A1AA]">
              Role, Context, Task, and Format remain identical across all three versions. Changed blocks are highlighted below.
            </p>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-[12.5px] items-stretch">
            {[
              { ver: 'V1 (Baseline)', obj: v1, changed: 'None (Baseline)' },
              { ver: 'V2 (Constraints Iteration)', obj: v2, changed: '4. Constraints block ONLY' },
              { ver: 'V3 (Examples Iteration)', obj: v3, changed: '5. Examples block ONLY (V2 Constraints retained)' },
            ].map((item) => (
              <div key={item.ver} className="bg-[#08090B]/85 border border-white/10 rounded-xl p-4 flex flex-col justify-between space-y-3 h-full">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="font-display font-semibold text-[#FFB020]">{item.ver}</div>
                  <div className="flex items-center gap-1.5 font-mono text-[10.5px] text-[#A1A1AA]">
                    <span className="px-1.5 py-0.5 rounded bg-white/5 border border-white/10">v{item.obj.version}</span>
                    {item.obj.content_hash && (
                      <span className="px-1.5 py-0.5 rounded bg-white/5 border border-white/10 text-[#71717A]">
                        #{item.obj.content_hash}
                      </span>
                    )}
                  </div>
                </div>
                <div className="text-[11.5px] text-[#22C55E]">Changed: {item.changed}</div>
                <div className={`p-2.5 rounded-lg border ${item.ver.includes('V2') ? 'border-[#FFB020]/60 bg-[#FFB020]/10' : 'border-white/10'}`}>
                  <div className="text-[10.5px] uppercase text-[#A1A1AA] mb-1">4. Constraints</div>
                  <ul className="list-disc pl-4 space-y-1 text-[11.5px]">
                    {item.obj.blocks.constraints.map((c, idx) => (
                      <li key={idx}>{c}</li>
                    ))}
                  </ul>
                </div>
                <div className={`p-2.5 rounded-lg border ${item.ver.includes('V3') ? 'border-[#22C55E]/60 bg-[#22C55E]/10' : 'border-white/10'}`}>
                  <div className="text-[10.5px] uppercase text-[#A1A1AA] mb-1">5. Examples</div>
                  <div className="text-[11.5px]">
                    {item.obj.blocks.examples.length} example(s):{' '}
                    <span className="font-mono text-[#FFD580]">
                      {item.obj.blocks.examples.map((e) => e.input.incident_id || 'DEV_CNT').join(', ')}
                    </span>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {loading ? (
        <div className="text-[13px] text-[#A1A1AA]">Loading prompt templates...</div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {/* Sticky Grouped Prompt Navigation */}
          <div className="lg:col-span-4 lg:sticky lg:top-20 lg:max-h-[calc(100vh-7rem)] lg:overflow-y-auto glass-panel p-4 space-y-4">
            {CATEGORY_GROUPS.map((grp) => {
              const items = prompts.filter((p) => p.category === grp.key);
              if (items.length === 0) return null;
              return (
                <div key={grp.key} className="space-y-1.5">
                  <div className="px-2 text-[11px] font-semibold uppercase tracking-wider text-[#71717A]">
                    {grp.label}
                  </div>
                  {items.map((p) => (
                    <button
                      key={p.prompt_id}
                      onClick={() => setSelectedId(p.prompt_id)}
                      className={`w-full text-left rounded-xl p-3 border transition-all ${
                        selectedId === p.prompt_id
                          ? 'border-[#FFB020]/50 bg-[#FFB020]/12'
                          : 'border-white/5 bg-[#0D0D10]/70 hover:border-white/15'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono text-[12px] text-[#FFB020]">{p.prompt_id}</span>
                        <div className="flex items-center gap-1.5">
                          {p.experimental_version && (
                            <span className="text-[10.5px] font-mono px-1.5 py-0.5 rounded-full bg-[#FFB020]/10 border border-[#FFB020]/25 text-[#FFD580]">
                              {p.experimental_version}
                            </span>
                          )}
                          <span className="text-[11px] font-mono px-2 py-0.5 rounded-full bg-white/5 border border-white/10 text-[#D4D4D8]">
                            rev {p.version}
                          </span>
                        </div>
                      </div>
                      <div className="text-[13px] font-medium mt-1 text-[#F5F5F7]">{p.name}</div>
                      {p.content_hash && (
                        <div className="text-[10.5px] font-mono text-[#71717A] mt-0.5">SHA-256: {p.content_hash}</div>
                      )}
                      {p.is_customized && (
                        <div className="text-[11px] text-[#FFD580] mt-0.5">Customized override active</div>
                      )}
                    </button>
                  ))}
                </div>
              );
            })}
          </div>

          {/* Right Prompt Editor */}
          {current && editBlocks && (
            <div className="lg:col-span-8 space-y-5">
              <div className="glass-panel p-5 sm:p-6 space-y-5">
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/10 pb-4">
                  <div className="space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="font-display text-[19px] font-semibold text-[#F5F5F7]">{current.name}</h3>
                      {current.experimental_version && (
                        <span className="px-2 py-0.5 rounded-full bg-[#FFB020]/15 border border-[#FFB020]/35 text-[11px] font-mono text-[#FFB020]">
                          Experimental: {current.experimental_version}
                        </span>
                      )}
                      <span className="px-2 py-0.5 rounded-full bg-white/5 border border-white/15 text-[11px] font-mono text-[#F5F5F7]">
                        Current Revision: v{current.version}
                      </span>
                      {current.content_hash && (
                        <span className="px-2 py-0.5 rounded-full bg-white/5 border border-white/10 text-[11px] font-mono text-[#A1A1AA]">
                          Hash: {current.content_hash}
                        </span>
                      )}
                      <span className="px-2 py-0.5 rounded-full bg-white/[0.04] border border-white/10 text-[11px] text-[#A1A1AA]">
                        Editable Blocks: 1–4, 6 • Read-Only: Examples & Schemas
                      </span>
                      {hasUnsavedChanges && (
                        <span className="px-2 py-0.5 rounded-full bg-[#FFB020]/20 border border-[#FFB020]/50 text-[11px] font-medium text-[#FFD580]">
                          Unsaved changes
                        </span>
                      )}
                    </div>
                    <div className="text-[12px] text-[#A1A1AA] font-mono">
                      Placeholders: {current.placeholders.join(', ')}
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      onClick={copyPrompt}
                      className="h-[36px] px-3 rounded-lg border border-white/10 bg-[#111114] text-[12.5px] text-[#F4F4F5] hover:border-[#FFB020]/50 flex items-center gap-1.5"
                    >
                      <Copy className="w-3.5 h-3.5" /> Copy Prompt
                    </button>
                    <button
                      type="button"
                      disabled={publicDemoMode}
                      title={publicDemoMode ? 'Prompt edits disabled in read-only Public Demo mode' : undefined}
                      onClick={saveEdit}
                      className={`h-[36px] px-3 rounded-lg text-[12.5px] font-semibold flex items-center gap-1.5 transition-colors disabled:opacity-45 disabled:cursor-not-allowed ${
                        hasUnsavedChanges
                          ? 'bg-[#FFB020] text-[#09090B] hover:bg-[#FFD580]'
                          : 'bg-[#FFB020]/80 text-[#09090B] hover:bg-[#FFB020]'
                      }`}
                    >
                      <Save className="w-3.5 h-3.5" /> {hasUnsavedChanges ? 'Save Changes' : 'Save Edit'}
                    </button>
                    <button
                      type="button"
                      disabled={publicDemoMode}
                      title={publicDemoMode ? 'Prompt reset disabled in read-only Public Demo mode' : undefined}
                      onClick={resetPrompt}
                      className="h-[36px] px-3 rounded-lg border border-white/10 bg-[#111114] text-[12.5px] text-[#A1A1AA] hover:text-white disabled:opacity-45 disabled:cursor-not-allowed flex items-center gap-1.5"
                    >
                      <RotateCcw className="w-3.5 h-3.5" /> Reset to Original
                    </button>
                  </div>
                </div>

                {/* Strict Order 1 -> 6 */}
                <div className="space-y-4 text-[13px]">
                  <div>
                    <label className="block text-[12px] font-semibold text-[#FFB020] mb-1.5">1. Role</label>
                    <AutoTextarea
                      minRows={2}
                      value={editBlocks.role}
                      onChange={(e) => setEditBlocks({ ...editBlocks, role: e.target.value })}
                    />
                  </div>
                  <div>
                    <label className="block text-[12px] font-semibold text-[#FFB020] mb-1.5">2. Context</label>
                    <AutoTextarea
                      minRows={2}
                      value={editBlocks.context}
                      onChange={(e) => setEditBlocks({ ...editBlocks, context: e.target.value })}
                    />
                  </div>
                  <div>
                    <label className="block text-[12px] font-semibold text-[#FFB020] mb-1.5">3. Task</label>
                    <AutoTextarea
                      minRows={2}
                      value={editBlocks.task}
                      onChange={(e) => setEditBlocks({ ...editBlocks, task: e.target.value })}
                    />
                  </div>
                  <div>
                    <label className="block text-[12px] font-semibold text-[#FFB020] mb-1.5">
                      4. Constraints (Includes Negative Constraints)
                    </label>
                    <AutoTextarea
                      minRows={4}
                      value={editBlocks.constraintsText}
                      onChange={(e) => setEditBlocks({ ...editBlocks, constraintsText: e.target.value })}
                    />
                  </div>

                  <div>
                    <div className="flex items-center justify-between mb-1.5 min-h-[26px]">
                      <label className="text-[12px] font-semibold text-[#FFB020]">
                        5. Examples (Independent DEV_EX_* Few-Shot Scenarios)
                      </label>
                      <span className="text-[10.5px] font-mono px-2 py-0.5 rounded bg-white/5 border border-white/10 text-[#A1A1AA]">
                        Read-Only
                      </span>
                    </div>
                    <p className="text-[11.5px] text-[#A1A1AA] mb-2">
                      Direct prompt-example leakage check verified zero overlap with ground_truth.json; broader deterministic baseline debugging used held-out notes, whereas Live Gemini prompts (V1/V2: 1 example; V3: 2 few-shot DEV_EX_* examples) ran out-of-sample without test-set tuning.
                    </p>
                    <JsonViewer data={current.blocks.examples} maxHeight="h-72" title={`${current.prompt_id} — Examples`} />
                  </div>

                  <div>
                    <label className="block text-[12px] font-semibold text-[#FFB020] mb-1.5">6. Format</label>
                    <AutoTextarea
                      minRows={2}
                      value={editBlocks.format}
                      onChange={(e) => setEditBlocks({ ...editBlocks, format: e.target.value })}
                    />
                  </div>

                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-2 items-stretch">
                    <div className="flex flex-col">
                      <div className="flex items-center justify-between gap-2 mb-1.5 min-h-[32px]">
                        <label className="text-[12px] font-semibold text-[#A1A1AA] truncate">
                          Sample Input & Output
                        </label>
                        <span className="text-[10.5px] font-mono px-2 py-0.5 rounded bg-white/5 border border-white/10 text-[#71717A] shrink-0">
                          Read-Only
                        </span>
                      </div>
                      <JsonViewer
                        data={{ sample_input: current.sample_input, sample_output: current.sample_output }}
                        maxHeight="h-72"
                        title="Sample Input & Output"
                      />
                    </div>
                    <div className="flex flex-col">
                      <div className="flex items-center justify-between gap-2 mb-1.5 min-h-[32px]">
                        <label className="text-[12px] font-semibold text-[#A1A1AA] truncate">
                          Associated JSON Interface Schema
                        </label>
                        <span className="text-[10.5px] font-mono px-2 py-0.5 rounded bg-white/5 border border-white/10 text-[#71717A] shrink-0">
                          Schema (Read-Only)
                        </span>
                      </div>
                      <JsonViewer
                        data={current.associated_schema || {}}
                        maxHeight="h-72"
                        title="Associated JSON Schema"
                      />
                    </div>
                  </div>

                  <div>
                    <label className="block text-[12px] font-semibold text-[#A1A1AA] mb-1.5">Version History</label>
                    <div className="space-y-1.5 text-[12.5px] bg-[#070708]/80 p-3.5 rounded-xl border border-white/10">
                      {current.version_history.map((vh) => (
                        <div key={vh.version}>
                          <strong className="font-mono text-[#FFB020]">v{vh.version}</strong> ({vh.date}): {vh.change_summary}
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              </div>

              {/* Live Prompt Test Section */}
              <div className="glass-panel p-5 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h4 className="font-display text-[17px] font-semibold">Live Prompt Test (Google Gemini API)</h4>
                  <button
                    disabled={publicDemoMode || testing || !apiConfig?.configured}
                    title={publicDemoMode ? 'Disabled in read-only Public Demo mode' : undefined}
                    onClick={runLiveTest}
                    className="px-3.5 py-2 rounded-lg bg-[#FFB020] text-[#070708] text-[13px] font-semibold hover:bg-[#FFD580] disabled:opacity-45 disabled:cursor-not-allowed flex items-center gap-1.5"
                  >
                    <Play className="w-3.5 h-3.5" /> {testing ? 'Testing...' : 'Test Prompt'}
                  </button>
                </div>

                {!apiConfig?.configured && (
                  <div className="p-3 rounded-xl border border-[#FFB020]/30 bg-[#FFB020]/10 text-[12.5px] text-[#FFD580] flex items-center gap-2">
                    <AlertCircle className="w-4 h-4 shrink-0" />
                    <span>
                      Awaiting live Gemini API integration: configure <code>GEMINI_API_KEY</code> in <code>.env</code> during the live AI phase to execute prompt sandbox tests.
                    </span>
                  </div>
                )}

                <textarea
                  rows={2}
                  value={testNote}
                  onChange={(e) => setTestNote(e.target.value)}
                  className="w-full bg-[#070708]/90 border border-white/10 rounded-xl p-3 text-[13px]"
                />
                {testOutput && <JsonViewer data={testOutput.gemini_result} maxHeight="max-h-72" title="Live Prompt Test Output" />}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
