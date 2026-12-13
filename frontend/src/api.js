export const API_BASE = (import.meta.env?.VITE_API_BASE_URL || '/api').replace(/\/$/, '');

export function apiUrl(path) {
  const suffix = path.startsWith('/') ? path : `/${path}`;
  return `${API_BASE}${suffix}`;
}

async function request(path, options = {}) {
  let res;
  try {
    res = await fetch(apiUrl(path), {
      headers: {
        ...(options.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }),
        ...(options.headers || {}),
      },
      ...options,
    });
  } catch (networkErr) {
    throw new Error(
      `Cannot reach SteelSync backend API (${networkErr.message}). Ensure FastAPI is running or check VITE_API_BASE_URL.`
    );
  }

  const text = await res.text();
  let data = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = { detail: text };
    }
  }

  if (!res.ok) {
    let errMsg = '';
    if (data && typeof data.detail === 'string' && data.detail.trim()) {
      errMsg = data.detail;
    } else if (data?.detail?.message) {
      errMsg = data.detail.message;
    } else if (data && typeof data === 'object' && Object.keys(data).length > 0) {
      errMsg = JSON.stringify(data.detail ?? data);
    } else if (res.status >= 500) {
      errMsg = `Backend proxy error (HTTP ${res.status}). Ensure SteelSync FastAPI backend is reachable.`;
    } else {
      errMsg = `Request failed with HTTP ${res.status} (${res.statusText || 'Unknown error'}).`;
    }
    const err = new Error(errMsg);
    err.status = res.status;
    err.payload = data;
    throw err;
  }

  return data;
}

export const api = {
  health: () => request('/health'),
  configStatus: () => request('/config/status'),
  verifyModelsLive: () => request('/config/models/verify'),
  dashboardOverview: (mode = 'auto') => request(`/dashboard/overview?mode=${encodeURIComponent(mode)}`),

  listIncidents: (shift = 'All', search = '', mode = 'auto') => {
    const params = new URLSearchParams();
    if (shift && shift !== 'All') params.set('shift', shift);
    if (search) params.set('search', search);
    if (mode) params.set('mode', mode);
    const qs = params.toString();
    return request(`/incidents${qs ? `?${qs}` : ''}`);
  },
  seedIncidents: () => request('/incidents/seed', { method: 'POST' }),
  saveIncident: (inc, isEdit = false) =>
    request(isEdit ? `/incidents/${encodeURIComponent(inc.incident_id)}` : '/incidents', {
      method: isEdit ? 'PUT' : 'POST',
      body: JSON.stringify(inc),
    }),
  deleteIncident: (id) => request(`/incidents/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  uploadIncidents: (file) => {
    const form = new FormData();
    form.append('file', file);
    return request('/incidents/upload', { method: 'POST', body: form });
  },

  runPipeline: (payload) =>
    request('/pipeline/run', { method: 'POST', body: JSON.stringify(payload) }),
  pipelineState: (mode = 'auto') => request(`/pipeline/state?mode=${encodeURIComponent(mode)}`),
  pipelineRunDetail: (runId) => request(`/pipeline/runs/${encodeURIComponent(runId)}`),

  hazardAnalytics: (shift = 'All', category = 'All', mode = 'auto') => {
    const params = new URLSearchParams();
    if (shift !== 'All') params.set('shift', shift);
    if (category !== 'All') params.set('category', category);
    if (mode) params.set('mode', mode);
    const qs = params.toString();
    return request(`/analytics/hazards${qs ? `?${qs}` : ''}`);
  },

  listReports: (status = 'All', shift = 'All', mode = 'auto') => {
    const params = new URLSearchParams();
    if (status !== 'All') params.set('status', status);
    if (shift !== 'All') params.set('shift', shift);
    if (mode) params.set('mode', mode);
    const qs = params.toString();
    return request(`/reports${qs ? `?${qs}` : ''}`);
  },

  reviewStatement: (statementId, payload) =>
    request(`/review/statement/${encodeURIComponent(statementId)}`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  approveReport: (incidentId, payload, mode = 'auto') =>
    request(`/review/report/${encodeURIComponent(incidentId)}/approve?mode=${encodeURIComponent(mode)}`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  reviewHistory: (incidentId = null) =>
    request(`/review/history${incidentId ? `?incident_id=${encodeURIComponent(incidentId)}` : ''}`),

  listPrompts: () => request('/prompts'),
  updatePrompt: (promptId, payload) =>
    request(`/prompts/${encodeURIComponent(promptId)}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  resetPrompt: (promptId) =>
    request(`/prompts/${encodeURIComponent(promptId)}/reset`, { method: 'POST' }),
  testPrompt: (payload) =>
    request('/prompts/test', { method: 'POST', body: JSON.stringify(payload) }),

  groundTruth: () => request('/evaluation/ground-truth'),
  runValidation: (payload) =>
    request('/evaluation/validation', { method: 'POST', body: JSON.stringify(payload) }),
  runReliability: (payload) =>
    request('/evaluation/reliability', { method: 'POST', body: JSON.stringify(payload) }),
  runComparison: (payload) =>
    request('/evaluation/comparison', { method: 'POST', body: JSON.stringify(payload) }),
  runImprovement: (payload) =>
    request('/evaluation/improvement', { method: 'POST', body: JSON.stringify(payload) }),
  listEvalRuns: (runType = null) =>
    request(`/evaluation/runs${runType ? `?run_type=${encodeURIComponent(runType)}` : ''}`),
  baselineAudit: () => request('/evaluation/baseline-audit'),
  groundTruthAudit: () => request('/evaluation/ground-truth-audit'),

  listHallucinations: () => request('/evaluation/hallucinations'),
  createHallucination: (payload) =>
    request('/evaluation/hallucinations', { method: 'POST', body: JSON.stringify(payload) }),

  automatedProductivity: () => request('/evaluation/automated-productivity'),
  listProductivity: () => request('/evaluation/productivity'),
  createProductivity: (payload) =>
    request('/evaluation/productivity', { method: 'POST', body: JSON.stringify(payload) }),
};
