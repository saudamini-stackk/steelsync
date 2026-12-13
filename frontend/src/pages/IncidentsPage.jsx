import React, { useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import { ChevronLeft, ChevronRight, Edit2, Eye, Plus, RefreshCw, Search, Trash2, Upload, Workflow, X } from 'lucide-react';
import { api } from '../api';
import StatusBadge from '../components/StatusBadge';
import { ConfirmModal, JsonViewer, SteelSelect } from '../components/UI';

export default function IncidentsPage({ onRunBatch, displayMode = 'auto', publicDemoMode = false }) {
  const [incidents, setIncidents] = useState([]);
  const [shiftFilter, setShiftFilter] = useState('All');
  const [search, setSearch] = useState('');
  const [selectedIds, setSelectedIds] = useState([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState(null);

  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(25);

  // Mutually exclusive modal / drawer state: null | 'form' | 'detail' | 'gt' | 'delete'
  const [activeOverlay, setActiveOverlay] = useState(null);
  const [detailInc, setDetailInc] = useState(null);
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [editing, setEditing] = useState(false);
  const [formError, setFormError] = useState(null);
  const [form, setForm] = useState({
    incident_id: '',
    date: '',
    time: '',
    shift: '',
    location: '',
    raw_note: '',
  });

  const [gtModal, setGtModal] = useState(null);
  const [gtSearch, setGtSearch] = useState('');

  const load = async () => {
    setLoading(true);
    try {
      const res = await api.listIncidents(shiftFilter, search, displayMode);
      setIncidents(res.incidents || []);
      setPage(1);
    } catch (e) {
      setMessage({ type: 'error', text: e.message });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [shiftFilter, displayMode]);

  useEffect(() => {
    if (!activeOverlay) return;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    const onKey = (e) => {
      if (e.key === 'Escape') {
        setActiveOverlay(null);
      }
    };
    document.addEventListener('keydown', onKey);
    return () => {
      document.body.style.overflow = prevOverflow;
      document.removeEventListener('keydown', onKey);
    };
  }, [activeOverlay]);

  const handleSearchSubmit = (e) => {
    e.preventDefault();
    load();
  };

  const clearFilters = async () => {
    setSearch('');
    setShiftFilter('All');
    setLoading(true);
    try {
      const res = await api.listIncidents('All', '');
      setIncidents(res.incidents || []);
      setPage(1);
    } catch (e) {
      setMessage({ type: 'error', text: e.message });
    } finally {
      setLoading(false);
    }
  };

  const openNew = () => {
    const maxNum = incidents.reduce((acc, i) => {
      const m = i.incident_id.match(/\d+/);
      return m ? Math.max(acc, Number(m[0])) : acc;
    }, incidents.length);
    setForm({
      incident_id: `INC${String(maxNum + 1).padStart(3, '0')}`,
      date: '',
      time: '',
      shift: '', // Never auto-assign Morning when shift is unknown
      location: '',
      raw_note: '',
    });
    setFormError(null);
    setEditing(false);
    setActiveOverlay('form');
  };

  const openEdit = (inc) => {
    setForm({
      incident_id: inc.incident_id,
      date: inc.date || '',
      time: inc.time || '',
      shift: inc.shift || '',
      location: inc.location || '',
      raw_note: inc.raw_note,
    });
    setFormError(null);
    setEditing(true);
    setActiveOverlay('form');
  };

  const openDetail = (inc) => {
    setDetailInc(inc);
    setActiveOverlay('detail');
  };

  const submitForm = async (e) => {
    e.preventDefault();
    if (saving) return;
    setFormError(null);
    if (!/^INC\d{3,}$/.test(form.incident_id.trim())) {
      setFormError('Incident ID must follow format INC### (e.g., INC111).');
      return;
    }
    if (form.raw_note.trim().length < 10) {
      setFormError('Original incident note must be at least 10 characters.');
      return;
    }
    setSaving(true);
    try {
      await api.saveIncident(
        {
          ...form,
          shift: form.shift || null,
          date: form.date || null,
          time: form.time || null,
          location: form.location || null,
        },
        editing
      );
      setActiveOverlay(null);
      setMessage({
        type: 'success',
        text: editing
          ? `Updated ${form.incident_id}. Any previously generated report was invalidated and requires reprocessing.`
          : `Created ${form.incident_id}.`,
      });
      load();
    } catch (err) {
      setFormError(err.message);
    } finally {
      setSaving(false);
    }
  };

  const confirmDelete = async () => {
    if (!deleteTarget) return;
    try {
      await api.deleteIncident(deleteTarget);
      setSelectedIds((prev) => prev.filter((x) => x !== deleteTarget));
      if (detailInc?.incident_id === deleteTarget) setDetailInc(null);
      setMessage({ type: 'success', text: `Deleted ${deleteTarget} and its associated reports.` });
      setDeleteTarget(null);
      setActiveOverlay(null);
      load();
    } catch (err) {
      setMessage({ type: 'error', text: err.message });
      setDeleteTarget(null);
      setActiveOverlay(null);
    }
  };

  const handleUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const res = await api.uploadIncidents(file);
      setMessage({
        type: 'success',
        text: `Imported ${res.imported_count} new records from ${file.name} (${res.skipped_duplicates} duplicate IDs skipped).`,
      });
      load();
    } catch (err) {
      setMessage({ type: 'error', text: err.message });
    } finally {
      e.target.value = '';
    }
  };

  const handleSeedDataset = async () => {
    try {
      const res = await api.seedIncidents();
      setMessage({
        type: 'success',
        text: `Synthetic CSV synced: ${res.added_count} new records added, ${res.total_count} total in SQLite.`,
      });
      load();
    } catch (e) {
      setMessage({ type: 'error', text: e.message });
    }
  };

  const toggleSelect = (id) => {
    setSelectedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const totalPages = Math.max(1, Math.ceil(incidents.length / pageSize));
  const safePage = Math.min(page, totalPages);
  const visibleIncidents = incidents.slice((safePage - 1) * pageSize, safePage * pageSize);

  const toggleSelectVisible = () => {
    const visIds = visibleIncidents.map((i) => i.incident_id);
    const allSel = visIds.length > 0 && visIds.every((id) => selectedIds.includes(id));
    if (allSel) setSelectedIds((prev) => prev.filter((id) => !visIds.includes(id)));
    else setSelectedIds((prev) => Array.from(new Set([...prev, ...visIds])));
  };

  const viewGroundTruth = async () => {
    try {
      const res = await api.groundTruth();
      setGtModal(res);
      setGtSearch('');
      setActiveOverlay('gt');
    } catch (e) {
      setMessage({ type: 'error', text: e.message });
    }
  };

  const formatDateTime = (inc) => {
    if (!inc.date && !inc.time) return <span className="text-[#71717A]">Date & time unavailable</span>;
    return (
      <span>
        {inc.date || 'Date unavailable'}
        {inc.time ? ` • ${inc.time}` : ''}
      </span>
    );
  };

  const compactStatus = (inc) => {
    if (inc.needs_reprocessing) return <StatusBadge label="Reprocess" variant="Rejected" title="Incident edited; reprocessing required" />;
    if (inc.report_status === 'Supervisor Approved') return <StatusBadge label="Approved" variant="Supervisor Approved" title="Supervisor Approved" />;
    if (inc.report_status === 'Draft - Pending Supervisor Review') return <StatusBadge label="Pending Review" variant="Pending" title="Draft - Pending Supervisor Review" />;
    if (inc.report_status) return <StatusBadge label={inc.report_status} />;
    return <span className="text-[#71717A]">Unprocessed</span>;
  };

  const gtFiltered = (gtModal?.cases || []).filter((c) => {
    if (!gtSearch.trim()) return true;
    const q = gtSearch.toLowerCase();
    return c.incident_id.toLowerCase().includes(q) || c.raw_note.toLowerCase().includes(q);
  });

  return (
    <div className="space-y-5">
      {/* Header & Logically Grouped Actions */}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-1">
          <h2 className="font-display text-[28px] sm:text-[30px] font-semibold tracking-tight text-[#F5F5F7]">
            Incident Management <span className="text-[#FFB020] font-mono text-xl">({incidents.length})</span>
          </h2>
          <p className="text-[14px] text-[#A1A1AA]">
            Source notes are preserved verbatim. Expected evaluation answers remain isolated from AI inference prompts.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="flex flex-wrap items-center gap-2 pr-2 border-r border-white/10">
            <button
              type="button"
              disabled={publicDemoMode}
              title={publicDemoMode ? 'Disabled in read-only Public Demo mode' : 'Sync records from synthetic CSV'}
              onClick={handleSeedDataset}
              className="h-[38px] px-3 rounded-lg border border-white/10 bg-[#111114] text-[12.5px] text-[#A1A1AA] hover:text-[#F4F4F5] disabled:opacity-45 disabled:cursor-not-allowed flex items-center gap-1.5 transition-colors"
            >
              <RefreshCw className="w-3.5 h-3.5 text-[#FFB020]" /> Sync CSV
            </button>
            <button
              type="button"
              onClick={viewGroundTruth}
              className="h-[38px] px-3 rounded-lg border border-white/10 bg-[#111114] text-[12.5px] text-[#A1A1AA] hover:text-[#F4F4F5] flex items-center gap-1.5 transition-colors"
            >
              <Eye className="w-3.5 h-3.5 text-[#FFB020]" /> Ground Truth (35)
            </button>
            <label
              title={
                publicDemoMode
                  ? 'Disabled in read-only Public Demo mode'
                  : 'Accepted formats: CSV (.csv) or Excel (.xlsx, .xls) with incident_id and raw_note columns'
              }
              className={`h-[38px] px-3 rounded-lg border border-white/10 bg-[#111114] text-[12.5px] text-[#F4F4F5] flex items-center gap-1.5 transition-colors ${
                publicDemoMode ? 'opacity-45 cursor-not-allowed' : 'cursor-pointer hover:border-[#FFB020]/40'
              }`}
            >
              <Upload className="w-3.5 h-3.5 text-[#FFB020]" /> Upload CSV/Excel
              <input type="file" accept=".csv,.xlsx,.xls" className="hidden" disabled={publicDemoMode} onChange={handleUpload} />
            </label>
          </div>

          <button
            type="button"
            disabled={publicDemoMode}
            title={publicDemoMode ? 'Disabled in read-only Public Demo mode' : 'Add a new incident record'}
            onClick={openNew}
            className="h-[38px] px-3.5 rounded-lg bg-[#FFB020] text-[#09090B] text-[13px] font-semibold hover:bg-[#FFD580] disabled:opacity-45 disabled:cursor-not-allowed flex items-center gap-1.5 transition-colors"
          >
            <Plus className="w-3.5 h-3.5" /> Add Incident
          </button>
          <button
            type="button"
            disabled={publicDemoMode}
            title={publicDemoMode ? 'Batch pipeline execution disabled in read-only Public Demo mode' : 'Open selected incidents in Pipeline'}
            onClick={() => onRunBatch(selectedIds.length ? selectedIds : incidents.map((i) => i.incident_id))}
            className="h-[38px] px-3.5 rounded-lg border border-[#FFB020]/45 bg-[#FFB020]/12 text-[#FFD580] text-[13px] font-semibold hover:bg-[#FFB020]/20 disabled:opacity-45 disabled:cursor-not-allowed flex items-center gap-1.5 transition-colors"
          >
            <Workflow className="w-3.5 h-3.5" />
            {selectedIds.length ? `Process Selected (${selectedIds.length})` : `Batch Process (${incidents.length})`}
          </button>
        </div>
      </div>

      {message && (
        <div
          className={`px-4 py-3 rounded-xl border text-[13px] flex justify-between items-center ${
            message.type === 'error'
              ? 'bg-[#EF4444]/10 border-[#EF4444]/40 text-[#EF4444]'
              : 'bg-[#22C55E]/10 border-[#22C55E]/40 text-[#22C55E]'
          }`}
        >
          <span>{message.text}</span>
          <button onClick={() => setMessage(null)} className="underline text-[12px]">Dismiss</button>
        </div>
      )}

      {/* Search & Filters */}
      <form onSubmit={handleSearchSubmit} className="glass-panel p-3.5 flex flex-wrap gap-3 items-center">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="w-4 h-4 text-[#A1A1AA] absolute left-3 top-2.5" />
          <input
            aria-label="Search incidents by ID, note text, location, or hazard"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by incident ID, note text, location, or hazard..."
            className="w-full h-[38px] bg-[#101114]/95 border border-white/10 rounded-lg pl-9 pr-3 text-[13px] text-[#F4F4F5] focus:outline-none focus:border-[#FFB020]"
          />
        </div>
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
        <SteelSelect
          value={pageSize}
          onChange={(v) => {
            setPageSize(Number(v));
            setPage(1);
          }}
          className="w-36"
          options={[
            { value: 10, label: '10 per page' },
            { value: 25, label: '25 per page' },
            { value: 50, label: '50 per page' },
          ]}
        />
        <button
          type="submit"
          className="h-[38px] px-4 rounded-lg bg-[#18181C] border border-white/10 text-[13px] text-[#F4F4F5] hover:border-[#FFB020]/40 transition-colors"
        >
          Search
        </button>
        {(search || shiftFilter !== 'All') && (
          <button
            type="button"
            onClick={clearFilters}
            className="h-[38px] px-3 rounded-lg border border-white/10 bg-[#111114] text-[12.5px] text-[#A1A1AA] hover:text-[#F4F4F5]"
          >
            Clear Filters
          </button>
        )}
      </form>

      {/* Main Incident Table — never pushed down by modals! */}
      <div className="glass-table-wrap overflow-hidden">
        <div className="overflow-x-auto max-h-[600px] overflow-y-auto">
          <table className="w-full text-left text-[13px] border-collapse table-auto">
            <thead className="bg-[#141416] border-b border-white/10 text-[#A1A1AA] text-[12px] sticky top-0 z-10">
              <tr>
                <th className="py-3 pl-4 pr-2 w-8 bg-[#141416]">
                  <input
                    type="checkbox"
                    aria-label="Select visible incidents"
                    checked={
                      visibleIncidents.length > 0 &&
                      visibleIncidents.every((i) => selectedIds.includes(i.incident_id))
                    }
                    onChange={toggleSelectVisible}
                  />
                </th>
                <th className="py-3 px-2.5 bg-[#141416] whitespace-nowrap">ID</th>
                <th className="py-3 px-2.5 bg-[#141416] whitespace-nowrap">Shift</th>
                <th className="py-3 px-2.5 bg-[#141416] whitespace-nowrap hidden xl:table-cell">Date & Time</th>
                <th className="py-3 px-2.5 bg-[#141416] whitespace-nowrap hidden lg:table-cell">Location</th>
                <th className="py-3 px-2.5 bg-[#141416]">Source Note Preview</th>
                <th className="py-3 px-2.5 bg-[#141416] whitespace-nowrap">Observed Hazard</th>
                <th className="py-3 px-2.5 bg-[#141416] whitespace-nowrap">Status</th>
                <th className="py-3 pl-2.5 pr-4 bg-[#141416] text-right whitespace-nowrap">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.06]">
              {loading ? (
                <tr>
                  <td colSpan={9} className="p-8 text-center text-[#A1A1AA]">Loading incidents...</td>
                </tr>
              ) : visibleIncidents.length === 0 ? (
                <tr>
                  <td colSpan={9} className="p-8 text-center text-[#A1A1AA]">No matching incidents found.</td>
                </tr>
              ) : (
                visibleIncidents.map((inc) => (
                  <tr key={inc.incident_id} className="hover:bg-white/[0.03] align-top transition-colors">
                    <td className="py-3 pl-4 pr-2">
                      <input
                        type="checkbox"
                        aria-label={`Select ${inc.incident_id}`}
                        checked={selectedIds.includes(inc.incident_id)}
                        onChange={() => toggleSelect(inc.incident_id)}
                      />
                    </td>
                    <td className="py-3 px-2.5 whitespace-nowrap">
                      <button
                        type="button"
                        onClick={() => openDetail(inc)}
                        className="font-mono text-[#FFB020] hover:text-[#FFD580] hover:underline font-medium"
                      >
                        {inc.incident_id}
                      </button>
                    </td>
                    <td className="py-3 px-2.5 whitespace-nowrap">
                      {inc.shift || <span className="text-[#71717A]">Unknown</span>}
                    </td>
                    <td className="py-3 px-2.5 whitespace-nowrap text-[#A1A1AA] hidden xl:table-cell">
                      {formatDateTime(inc)}
                    </td>
                    <td className="py-3 px-2.5 text-[#D4D4D8] hidden lg:table-cell max-w-[160px]">
                      <div className="truncate" title={inc.location || 'Not provided'}>
                        {inc.location || <span className="text-[#71717A]">Not provided</span>}
                      </div>
                    </td>
                    <td className="py-3 px-2.5 min-w-[200px] max-w-[340px]">
                      <p className="text-[#F5F5F7]/90 line-clamp-2 leading-snug">{inc.raw_note}</p>
                    </td>
                    <td className="py-3 px-2.5 max-w-[170px]">
                      {inc.observed_hazard ? (
                        <div className="truncate font-medium" title={`${inc.observed_hazard} — ${inc.hazard_category}`}>
                          {inc.observed_hazard}
                        </div>
                      ) : (
                        <span className="text-[#71717A]">Unprocessed</span>
                      )}
                    </td>
                    <td className="py-3 px-2.5 whitespace-nowrap">{compactStatus(inc)}</td>
                    <td className="py-3 pl-2.5 pr-4 text-right whitespace-nowrap">
                      <div className="inline-flex items-center justify-end gap-1 min-w-[96px]">
                        <button
                          type="button"
                          onClick={() => openDetail(inc)}
                          className="p-1.5 rounded-lg hover:bg-white/10 text-[#A1A1AA] hover:text-[#FFB020] transition-colors"
                          title="Inspect full record details"
                          aria-label={`Inspect ${inc.incident_id}`}
                        >
                          <Eye className="w-3.5 h-3.5" />
                        </button>
                        <button
                          type="button"
                          disabled={publicDemoMode}
                          onClick={() => openEdit(inc)}
                          className="p-1.5 rounded-lg hover:bg-white/10 text-[#A1A1AA] hover:text-[#FFB020] disabled:opacity-35 disabled:cursor-not-allowed transition-colors"
                          title={publicDemoMode ? 'Disabled in read-only Public Demo mode' : 'Edit incident record'}
                          aria-label={`Edit ${inc.incident_id}`}
                        >
                          <Edit2 className="w-3.5 h-3.5" />
                        </button>
                        <button
                          type="button"
                          disabled={publicDemoMode}
                          onClick={() => {
                            setDeleteTarget(inc.incident_id);
                            setActiveOverlay('delete');
                          }}
                          className="p-1.5 rounded-lg hover:bg-white/10 text-[#A1A1AA] hover:text-[#EF4444] disabled:opacity-35 disabled:cursor-not-allowed transition-colors"
                          title={publicDemoMode ? 'Disabled in read-only Public Demo mode' : 'Delete incident record'}
                          aria-label={`Delete ${inc.incident_id}`}
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination Footer */}
        <div className="px-4 py-3 border-t border-white/10 bg-[#111114]/95 flex flex-wrap items-center justify-between gap-3 text-[12.5px] text-[#A1A1AA]">
          <div className="flex flex-wrap items-center gap-3">
            <span>
              Showing{' '}
              <strong className="text-[#F4F4F5] tabular-nums">
                {incidents.length === 0 ? 0 : (safePage - 1) * pageSize + 1}–
                {Math.min(safePage * pageSize, incidents.length)}
              </strong>{' '}
              of <strong className="text-[#F4F4F5] tabular-nums">{incidents.length}</strong> records
            </span>
            {selectedIds.length > 0 && (
              <span className="inline-flex items-center gap-2 text-[#FFD580]">
                • {selectedIds.length} selected across pages
                <button type="button" onClick={() => setSelectedIds([])} className="underline text-[11.5px] text-[#A1A1AA] hover:text-[#F4F4F5]">
                  Clear selection
                </button>
              </span>
            )}
          </div>
          <div className="flex items-center gap-2">
            <button
              disabled={safePage <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              className="px-2.5 py-1.5 rounded-lg border border-white/10 bg-[#141416] disabled:opacity-40 hover:border-[#FFB020]/40 flex items-center gap-1"
            >
              <ChevronLeft className="w-3.5 h-3.5" /> Prev
            </button>
            <span className="tabular-nums">
              Page <strong className="text-[#F5F5F7]">{safePage}</strong> of {totalPages}
            </span>
            <button
              disabled={safePage >= totalPages}
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
              className="px-2.5 py-1.5 rounded-lg border border-white/10 bg-[#141416] disabled:opacity-40 hover:border-[#FFB020]/40 flex items-center gap-1"
            >
              Next <ChevronRight className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </div>

      {/* Modal 1: Add / Edit Incident Glass Modal (Portal) */}
      {activeOverlay === 'form' &&
        typeof document !== 'undefined' &&
        createPortal(
          <div
            className="fixed inset-0 z-[90] bg-black/75 backdrop-blur-md flex items-center justify-center p-4"
            onClick={(e) => {
              if (e.target === e.currentTarget && !saving) setActiveOverlay(null);
            }}
          >
            <form
              onSubmit={submitForm}
              className="glass-elevated w-full max-w-2xl max-h-[90vh] flex flex-col border-[#FFB020]/30 overflow-hidden"
            >
              <div className="shrink-0 flex items-center justify-between border-b border-white/10 p-5 sm:p-6 pb-4">
                <div>
                  <h3 className="font-display text-[19px] font-semibold text-[#FFB020]">
                    {editing ? `Edit Incident ${form.incident_id}` : 'Add Synthetic Incident'}
                  </h3>
                  <p className="text-[12px] text-[#A1A1AA] mt-0.5">
                    {editing
                      ? 'Saving changes invalidates any previously generated report and requires reprocessing.'
                      : 'Enter a synthetic near-miss incident note. Leave unknown fields blank.'}
                  </p>
                </div>
                <button
                  type="button"
                  aria-label="Close incident form"
                  onClick={() => !saving && setActiveOverlay(null)}
                  className="p-1.5 rounded-lg border border-white/10 text-[#A1A1AA] hover:text-white"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>

              <div className="flex-1 min-h-0 overflow-y-auto p-5 sm:p-6 space-y-4 text-[13px]">
                {formError && (
                  <div className="p-3 rounded-lg border border-[#EF4444]/40 bg-[#EF4444]/10 text-[12.5px] text-[#EF4444]">
                    {formError}
                  </div>
                )}

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div>
                    <label className="block text-[12px] font-medium text-[#A1A1AA] mb-1">
                      Incident ID <span className="text-[#FFB020]">*</span>
                    </label>
                    <input
                      required
                      disabled={editing || saving}
                      value={form.incident_id}
                      onChange={(e) => setForm({ ...form, incident_id: e.target.value })}
                      placeholder="INC111"
                      className="w-full h-[38px] bg-[#09090B] border border-white/10 rounded-lg px-3 font-mono disabled:opacity-50"
                    />
                  </div>

                  <SteelSelect
                    label="Shift (Optional — leave Unknown if unstated)"
                    disabled={saving}
                    value={form.shift}
                    onChange={(v) => setForm({ ...form, shift: v })}
                    options={[
                      { value: '', label: 'Unknown / Not provided' },
                      { value: 'Morning', label: 'Morning Shift' },
                      { value: 'Evening', label: 'Evening Shift' },
                      { value: 'Night', label: 'Night Shift' },
                    ]}
                  />

                  <div>
                    <label className="block text-[12px] font-medium text-[#A1A1AA] mb-1">Date (Optional)</label>
                    <input
                      type="date"
                      disabled={saving}
                      value={form.date}
                      onChange={(e) => setForm({ ...form, date: e.target.value })}
                      className="w-full h-[38px] bg-[#09090B] border border-white/10 rounded-lg px-3"
                    />
                  </div>

                  <div>
                    <label className="block text-[12px] font-medium text-[#A1A1AA] mb-1">Exact Time (Optional)</label>
                    <input
                      type="time"
                      disabled={saving}
                      value={form.time}
                      onChange={(e) => setForm({ ...form, time: e.target.value })}
                      className="w-full h-[38px] bg-[#09090B] border border-white/10 rounded-lg px-3"
                    />
                  </div>

                  <div className="sm:col-span-2">
                    <label className="block text-[12px] font-medium text-[#A1A1AA] mb-1">Plant Location (Optional)</label>
                    <input
                      disabled={saving}
                      value={form.location}
                      onChange={(e) => setForm({ ...form, location: e.target.value })}
                      placeholder="e.g., Rolling Mill Stand 2"
                      className="w-full h-[38px] bg-[#09090B] border border-white/10 rounded-lg px-3"
                    />
                  </div>

                  <div className="sm:col-span-2">
                    <label className="block text-[12px] font-medium text-[#A1A1AA] mb-1">
                      Original Incident Note (Preserved Verbatim) <span className="text-[#FFB020]">*</span>
                    </label>
                    <textarea
                      required
                      disabled={saving}
                      rows={4}
                      value={form.raw_note}
                      onChange={(e) => setForm({ ...form, raw_note: e.target.value })}
                      placeholder="Enter synthetic unstructured near-miss incident note..."
                      className="w-full bg-[#09090B] border border-white/10 rounded-lg p-3 leading-relaxed"
                    />
                  </div>
                </div>
              </div>

              <div className="shrink-0 flex justify-end gap-2.5 p-4 sm:px-6 border-t border-white/10 bg-[#111114]/90">
                <button
                  type="button"
                  disabled={saving}
                  onClick={() => setActiveOverlay(null)}
                  className="h-[38px] px-4 rounded-lg border border-white/10 bg-[#18181C] text-[13px] hover:bg-white/5 disabled:opacity-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={saving}
                  className="h-[38px] px-4 rounded-lg bg-[#FFB020] text-[#09090B] text-[13px] font-semibold hover:bg-[#FFD580] disabled:opacity-60"
                >
                  {saving ? 'Saving...' : 'Save Incident'}
                </button>
              </div>
            </form>
          </div>,
          document.body
        )}

      {/* Modal 2: Ground Truth Evaluation Dataset Glass Modal (Portal with dedicated non-clipping scroll body) */}
      {activeOverlay === 'gt' &&
        gtModal &&
        typeof document !== 'undefined' &&
        createPortal(
          <div
            className="fixed inset-0 z-[90] bg-black/75 backdrop-blur-md flex items-center justify-center p-4"
            onClick={(e) => {
              if (e.target === e.currentTarget) setActiveOverlay(null);
            }}
          >
            <div className="glass-elevated w-full max-w-4xl max-h-[86vh] flex flex-col border-[#FFB020]/30 overflow-hidden">
              <div className="shrink-0 p-5 sm:p-6 pb-4 border-b border-white/10 space-y-3 bg-[#18181C]/95">
                <div className="flex items-start justify-between gap-4">
                  <div>
                    <h3 className="font-display text-[19px] font-semibold text-[#FFB020]">
                      Ground-Truth Evaluation Set ({gtModal.total_cases} cases • v1.0-original)
                    </h3>
                    <p className="text-[12px] text-[#A1A1AA] mt-0.5">
                      Stored in data/ground_truth.json. Expected evaluation answers are never transmitted to AI inference prompts; raw notes are evaluated strictly during held-out audit runs. Proposed changes remain separate in v2.0-proposed.
                    </p>
                  </div>
                  <button
                    type="button"
                    aria-label="Close ground truth modal"
                    onClick={() => setActiveOverlay(null)}
                    className="p-1.5 rounded-lg border border-white/10 text-[#A1A1AA] hover:text-white shrink-0"
                  >
                    <X className="w-4 h-4" />
                  </button>
                </div>

                <div className="relative">
                  <Search className="w-4 h-4 text-[#A1A1AA] absolute left-3 top-2.5" />
                  <input
                    aria-label="Search ground-truth cases"
                    value={gtSearch}
                    onChange={(e) => setGtSearch(e.target.value)}
                    placeholder="Search ground-truth cases by Incident ID or note text..."
                    className="w-full h-[38px] bg-[#09090B] border border-white/10 rounded-lg pl-9 pr-3 text-[13px] text-[#F4F4F5]"
                  />
                </div>
              </div>

              <div className="flex-1 min-h-0 overflow-y-auto p-5 sm:p-6 space-y-3.5">
                {gtFiltered.map((c) => (
                  <div key={c.incident_id} className="bg-[#111114]/95 border border-white/10 rounded-xl p-4 space-y-3 text-[13px]">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-mono font-semibold text-[#FFB020]">{c.incident_id}</span>
                      <StatusBadge
                        label={c.raw_note.toLowerCase().includes((c.expected.source_evidence || '').toLowerCase()) ? 'Source Grounded' : 'Check Grounding'}
                        variant={c.raw_note.toLowerCase().includes((c.expected.source_evidence || '').toLowerCase()) ? 'Approved' : 'Pending'}
                      />
                    </div>
                    <p className="text-[#F4F4F5]/95 leading-relaxed">{c.raw_note}</p>
                    <JsonViewer data={c.expected} maxHeight="h-48" title={`${c.incident_id} Expected Ground Truth`} />
                  </div>
                ))}
              </div>
            </div>
          </div>,
          document.body
        )}

      {/* Drawer 3: Incident Detail Drawer (Portal) */}
      {activeOverlay === 'detail' &&
        detailInc &&
        typeof document !== 'undefined' &&
        createPortal(
          <div
            className="fixed inset-0 z-[90] bg-black/70 backdrop-blur-sm flex justify-end"
            onClick={(e) => {
              if (e.target === e.currentTarget) setActiveOverlay(null);
            }}
          >
            <div className="glass-elevated w-full max-w-xl h-full rounded-none border-l border-white/15 p-6 overflow-y-auto space-y-5">
              <div className="flex items-center justify-between border-b border-white/10 pb-4">
                <div>
                  <div className="font-mono text-base font-bold text-[#FFB020]">{detailInc.incident_id}</div>
                  <div className="text-[12.5px] text-[#A1A1AA]">Complete Incident Record & Processing State</div>
                </div>
                <button
                  type="button"
                  aria-label="Close incident details"
                  onClick={() => setActiveOverlay(null)}
                  className="p-1.5 rounded-lg border border-white/10 text-[#A1A1AA] hover:text-white"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>

              <div className="grid grid-cols-2 gap-3 text-[13px]">
                <div className="bg-[#09090B]/90 p-3 rounded-xl border border-white/10">
                  <div className="text-[11px] text-[#A1A1AA]">Shift</div>
                  <div className="mt-1 font-medium">{detailInc.shift || 'Not provided'}</div>
                </div>
                <div className="bg-[#09090B]/90 p-3 rounded-xl border border-white/10">
                  <div className="text-[11px] text-[#A1A1AA]">Location</div>
                  <div className="mt-1 font-medium">{detailInc.location || 'Not provided'}</div>
                </div>
                <div className="bg-[#09090B]/90 p-3 rounded-xl border border-white/10">
                  <div className="text-[11px] text-[#A1A1AA]">Date</div>
                  <div className="mt-1 font-medium">{detailInc.date || 'Not provided'}</div>
                </div>
                <div className="bg-[#09090B]/90 p-3 rounded-xl border border-white/10">
                  <div className="text-[11px] text-[#A1A1AA]">Exact Time</div>
                  <div className="mt-1 font-medium">{detailInc.time || 'Not provided'}</div>
                </div>
              </div>

              <div className="space-y-1.5 text-[13px]">
                <div className="text-[#A1A1AA] text-[12px]">Original Source Incident Note (Preserved Verbatim)</div>
                <div className="bg-[#09090B]/90 border border-white/10 rounded-xl p-4 leading-relaxed">
                  {detailInc.raw_note}
                </div>
              </div>

              <div className="space-y-2 text-[13px]">
                <div className="text-[#A1A1AA] text-[12px]">Extracted Classification & Review Status</div>
                <div className="bg-[#09090B]/90 border border-white/10 rounded-xl p-4 space-y-2">
                  <div><strong>Stored Engine:</strong> {detailInc.processing_mode === 'gemini_api' ? 'Live Gemini AI' : detailInc.processing_mode === 'deterministic_non_ai' ? 'Deterministic Non-AI Baseline' : 'Not Processed'}</div>
                  <div><strong>Observed Hazard:</strong> {detailInc.observed_hazard || 'Unprocessed'}</div>
                  <div><strong>Hazard Category:</strong> {detailInc.hazard_category || 'Unprocessed'}</div>
                  <div><strong>Factual Verification:</strong> {detailInc.factual_status || 'Unprocessed'}</div>
                  <div><strong>Report Status:</strong> {detailInc.report_status || 'Not generated'}</div>
                </div>
              </div>

              <div className="flex flex-wrap gap-2 pt-2 border-t border-white/10">
                <button
                  type="button"
                  onClick={() => openEdit(detailInc)}
                  className="h-[38px] px-3.5 rounded-lg border border-white/10 bg-[#18181C] text-[13px] hover:border-[#FFB020]/50"
                >
                  Edit Record
                </button>
                <button
                  type="button"
                  onClick={() => {
                    const id = detailInc.incident_id;
                    setActiveOverlay(null);
                    onRunBatch([id]);
                  }}
                  className="h-[38px] px-3.5 rounded-lg bg-[#FFB020] text-[#09090B] text-[13px] font-semibold hover:bg-[#FFD580]"
                >
                  Process This Incident
                </button>
              </div>
            </div>
          </div>,
          document.body
        )}

      <ConfirmModal
        open={activeOverlay === 'delete' && Boolean(deleteTarget)}
        title={`Delete Incident ${deleteTarget}?`}
        message="This permanently removes the incident record along with any extracted records, draft or approved reports, and safety statements."
        confirmLabel="Delete Incident"
        onConfirm={confirmDelete}
        onCancel={() => {
          setDeleteTarget(null);
          setActiveOverlay(null);
        }}
      />
    </div>
  );
}
