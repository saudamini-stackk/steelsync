# SteelSync — From incidents to intelligence.

**Academic Case Study #132 (Variant B):** Incident and Complaint Root-Cause Summariser for a single steel manufacturing plant in **Jamshedpur, India** (~150 near-miss incident notes/month; primary business question: *"Which hazards repeat across shifts?"*; mandatory safety gate: a supervisor must verify every safety-related line).

> **Educational Simulation Notice & Deployment Gate:** SteelSync is an academic prototype using synthetic near-miss notes and carries an active **`NO-GO FOR OPERATIONAL MANUFACTURING DEPLOYMENT`** recommendation. In hosted `PUBLIC_DEMO_MODE=true`, historical Gemini outputs, supervisor reviews, analytics, evaluations, and exports are served strictly read-only without exposing any API key.

---

## Key Features (9 Application Modules)

1. **Overview Dashboard (`/`)** — Dynamic counts for 110 incidents, processed totals, cross-shift recurring hazards (`9` reported hazard labels / `8` parent categories in Live AI), pending supervisor reviews, verified reports (`5`), and pinned official `35`-case validation accuracy (`60.0%` strict Live AI vs. `77.14%` deterministic baseline).
2. **Incident Management (`/incidents`)** — Browse, search, filter, and inspect all `110` synthetic incidents plus isolated `35`-case ground-truth view (`Ground Truth (35)`), with local-mode CRUD and CSV/Excel import.
3. **AI Prompt Pipeline (`/pipeline`)** — Four-stage gated workflow (`Stage 1: Extraction` → `Stage 2: Classification` → `Stage 3: Deterministic Counting & Verification Gate` → `Stage 4: Structured Report Generation`) separating Deterministic Non-AI Baseline from Live Gemini AI (`gemini-3.5-flash-lite`).
4. **Hazard Analytics (`/analytics`)** — Interactive Recharts cross-shift visualizations distinguishing confirmed reported hazards (`100` Live AI / `97` Baseline) from ambiguous observations (`10` Live AI / `13` Baseline), excluding `Unknown` shifts from cross-shift recurrence (`Oil leakage`: `14` = `6 Morning / 4 Evening / 4 Night`), plus native Excel PivotTable workbook export.
5. **Structured Reports (`/reports`)** — Inspection of all `110` Live AI and `110` Baseline structured reports separating `explicitly_stated_cause` from unconfirmed `possible_root_cause`, highlighting supervisor corrections, and exporting JSON/CSV.
6. **Supervisor Review (`/review`)** — Mandatory Human-in-the-Loop (HITL) verification queue displaying atomic safety statements and safety-relevant extracted fields (`who`, `when`, `shift`, `where`, `observed_hazard`, `hazard_category`, `contributing_condition`, `possible_root_cause`, `injury_reported`) with evidence span highlighting, statement revision, audit history, and strict approval gating (`5` manually approved reports preserved: `INC001`, `INC011`, `INC035`, `INC046`, `INC048`, including `2` supervisor corrections on `INC046` & `INC035`).
7. **Prompt Library (`/prompts`)** — Versioned 6-block (`Role`, `Context`, `Task`, `Constraints`, `Examples`, `Format`) prompt templates with SHA-256 hashes, JSON contracts, negative constraints, `[placeholders]`, and Extraction `V1 → V2 → V3` revision history.
8. **Testing & Evaluation Workbench (`/evaluation`)** — Six tabs: `35`-case Validation, `10`-Run Reliability (`INC001`), Fast vs. Higher-Capability Model Comparison (`gemini-3.5-flash-lite` vs. `gemini-3.8-flash` `35/35` complete & `gemini-3.5-flash` `35/35` complete), Controlled `V1–V3` Single-Variable Experiments, Hallucination & Error Ledger (`25` entries), and Automated `10`-Case Productivity Comparison.
9. **Responsible AI & Governance (`/responsible`)** — Bias, privacy, copyright, oversight tier (`Human-in-the-Loop`), AI-use disclosure, readiness gate checks, and explicit `NO-GO` operational safety determination.

---

## System Architecture

```text
Synthetic Near-Miss Note ──▶ [Stage 1: Extraction V1/V2/V3] ──▶ Schema & Identity Guardrail
                                                                      │
Structured Report ◀── [Stage 4: Report Generator] ◀── [Stage 3: Pandas Verification Gate] ◀── [Stage 2: Hazard Classifier]
        │
        ▼
Mandatory Supervisor Review (Approve / Correct / Reject every safety-related item) ──▶ Audit Trail (SQLite)
```

In production/container mode, a **single-service Docker container** serves both the compiled Vite/React SPA (`frontend/dist`) and FastAPI JSON API (`/api/*`) on a single origin, eliminating cross-origin CORS complexity.

- **Frontend:** React 18, Vite 5, Tailwind CSS, Recharts, Lucide React
- **Backend:** Python 3.12, FastAPI, Uvicorn, Pandas, OpenPyXL, `jsonschema`, SQLite
- **AI SDK:** `google-genai` (`GEMINI_FAST_MODEL=gemini-3.5-flash-lite`, `GEMINI_REASONING_MODEL=gemini-3.8-flash`, alternative `gemini-3.5-flash`; free-tier only, no billing enabled)
- **Excel Verification:** Formula (`=COUNTIFS(...)`) workbooks **and** genuine refreshable OOXML native Excel PivotTables (`Native_Hazard_Pivot`, `Native_Category_Pivot`, `Native_Cause_Pivot` keeping `Possible Root Cause` separate, bound to `ProcessedRecordsTable`) in [results/baseline/](results/baseline/steelsync_baseline_pivot_verification.xlsx) and [results/live_ai/](results/live_ai/steelsync_live_pivot_verification.xlsx) with `0` Pandas mismatches ([pivot_crosscheck_audit.json](results/pivot_crosscheck_audit.json)).

---

## Free Public Web Deployment (`PUBLIC_DEMO_MODE=true`)

SteelSync includes a single-service `Dockerfile` and `render.yaml` configured for **Render Free Web Service** (no credit card required).

### Read-Only Public Demo Guarantees
Setting `PUBLIC_DEMO_MODE=true`:
- Auto-hydrates a fresh SQLite database from [results/seed_snapshot.json.gz](results/seed_snapshot.json.gz) on startup with **no Gemini API key** and zero outbound API calls.
- Enforces **HTTP `403`** at the FastAPI middleware layer on all mutating `/api/*` endpoints (`POST`, `PUT`, `PATCH`, `DELETE`) and live model probe routes (`GET /api/config/models/verify`).
- Preserves read-only inspection of all 9 pages, historical Gemini outputs (`Live Gemini AI (Historical)`), `5` supervisor approvals + `2` human corrections, `60` audit rows, CSV/JSON/native Excel downloads, and displays a subtle `Public Demo • Read-Only` indicator in the top header.

### Render Free-Tier Characteristics & Limitations
- **Resources:** `512 MB` RAM, shared `~0.1` vCPU, `750` free instance hours/month, `5 GB` outbound bandwidth/month.
- **Cold Starts:** Services sleep after **15 minutes** of inactivity; the first request after sleep incurs a **30–60 second** cold start.
- **Ephemeral Filesystem:** Render's free plan does not attach persistent storage. SQLite lives at `/tmp/steelsync_demo.db` and deterministically re-hydrates the clean seeded snapshot on every container restart/redeploy.

### Deploy Using Docker / Render
1. Push this repository (excluding `.env`, `backups/`, runtime `*.db`, `submission/`) to GitHub.
2. On Render, select **New → Blueprint** (reads [render.yaml](render.yaml)) or **New → Web Service (Docker)** on the **Free** plan.
3. Verify `PUBLIC_DEMO_MODE=true` is set; leave `GEMINI_API_KEY` unset for public hosting.
4. Or test locally with Docker:
   ```bash
   docker build -t steelsync-demo .
   docker run --rm -p 8001:8001 steelsync-demo
   # Open http://127.0.0.1:8001
   ```

---

## Local Development Setup (Full Interactive Mode)

### 1. Environment Variables
```bash
cp .env.example .env
# Optional: set GEMINI_API_KEY=<your_google_ai_studio_free_tier_key>
# Keep PUBLIC_DEMO_MODE=false for local supervisor review / prompt editing / pipeline tests
```
> Never commit `.env` or API keys to version control. All pages, baseline mode, and saved historical Gemini artifacts work even without `GEMINI_API_KEY`.

### 2. Backend Setup & Run
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8001
```

### 3. Frontend Setup & Run
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

### 4. Automated Test Suite
```bash
backend/.venv/bin/pytest tests -v
cd frontend && npm run build
```

---

## Measured Experimental Results (`2026-12-12`)

### Validation & Controlled Single-Variable Prompt Experiments (`35` Ground-Truth Cases)
| Workflow / Experiment | Strict All-Field | Raw AI Strict | Acceptable (`Correct + Partly`) | Unsupported Claims | Missing Info / Schema | Mean Latency |
|---|---|---|---|---|---|---|
| **Deterministic Non-AI Baseline** *(debugged earlier on eval cases)* | `77.14%` (`27/35`) | N/A | `100.0%` (`35/35`) | `0` | `100.0%` / `100.0%` | `0.13 ms` |
| **Live AI V1 (`extraction_v1` `1.0.3`, `gemini-3.5-flash-lite`)** | `51.43%` (`18/35`) | `48.57%` | `97.14%` (`34/35`, `1` Wrong) | `5` | `88.57%` / `100.0%` | `1,594.61 ms` |
| **Live AI V2 (`extraction_v2` `2.0.3`, Constraints change)** | `60.0%` (`21/35`) | `54.29%` | `100.0%` (`35/35`) | `1` | `100.0%` / `100.0%` | `1,707.09 ms` |
| **Live AI V3 (`extraction_v3` `3.0.3`, Examples change — `EVAL-VAL-F03B12E3`)** | `60.0%` (`21/35`) | `57.14%` | `100.0%` (`35/35`) | `1` | `100.0%` / `100.0%` | `1,696.28 ms` |

- **10-Run Reliability (`INC001`, `extraction_v3`, `temp=0.0`):** `10/10` schema & factual accuracy (`100.0%`); `50.0%` modal canonical consistency (`5` vs `5` lowercase `"oil..."` vs `"Oil..."` in `explicitly_stated_cause`); `2,019.8 ms` mean latency.
- **Alternative Model Comparison (`35/35` matched complete, `EVAL-ALTCMP-7CB23A3B`):** `gemini-3.5-flash` achieved `62.86%` (`22/35`) strict / `60.0%` raw / `0` unsupported / `9,189.94 ms` mean latency vs. `gemini-3.5-flash-lite` `60.0%` (`21/35`) strict / `57.14%` raw / `1` unsupported (`INC035`) / `1,696.28 ms` mean latency (`~5.42x` slower).
- **Primary Comparison (`35/35` matched complete, `EVAL-CMP-CEA1C62F`):** `gemini-3.8-flash` achieved `62.86%` (`22/35`) strict & `62.86%` raw AI strict, `0` unsupported claims, `47,791.6 ms` mean (`46,369.52 ms` median) latency vs. `gemini-3.5-flash-lite` `60.0%` (`21/35`) strict, `57.14%` raw AI strict, `1` unsupported (`INC035`), `1,696.28 ms` mean (`1,465.04 ms` median) latency (`~28.17x` slower under `20 RPD` cap, completed across multi-day checkpoint resumes after prior `503`/`429` stops at `32/35`). Because `gemini-2.5-pro` returns `404 MODEL_UNAVAILABLE` and `gemini-3.8-flash` is not marketed as a standalone Pro reasoning SKU, this API tier limitation remains explicitly disclosed.
- **Automated Productivity (`10` Matched Incidents):** Deterministic Non-AI ran in `0.1472 s` (`0.0147 s/inc`, provisional quality `9.95/10`) vs. Automated Live Gemini AI `134.51 s` active (`13.45 s/inc`, `138.94 s` incl. Seg-1 quota stop, provisional quality `9.75/10`). Human supervisor review timings remain `Not Measured`.

---

## Responsible AI, Limitations & AI-Use Disclosure

- **Operational Status:** **`NO-GO FOR REAL INDUSTRIAL SAFETY DEPLOYMENT`** — strict Live AI accuracy (`60.0%`), `1` real-incident misclassification observed (`INC046` Electrical hazard error caught by supervisor review), unmeasured human review latency, and `20 RPD` free-tier quota limits require mandatory human verification (`Human-in-the-Loop`).
- **Privacy & Synthetic Data:** All `110` incidents are synthetic/anonymized (`worker` roles only, zero personal names/emails/phone numbers). No real plant secrets or customer PII exist.
- **AI-Use Disclosure:** Generative AI was used via Google Gemini API (`gemini-3.5-flash-lite`, `gemini-3.5-flash`, `gemini-3.8-flash` on free tier) inside the SteelSync application pipeline under test, and Antigravity AI coding assistance supported full-stack implementation, Excel automation verification, documentation audit, and test scripting. All case-study design decisions, dataset rules, supervisor approvals (`INC001`, `INC011`, `INC035`, `INC046`, `INC048`), and factual results were grounded strictly against measured files and deterministic verification gates.

See [documentation/final_results_summary.md](documentation/final_results_summary.md), [documentation/compliance_checklist.md](documentation/compliance_checklist.md), and [documentation/responsible_ai.md](documentation/responsible_ai.md) for full audit trails.
