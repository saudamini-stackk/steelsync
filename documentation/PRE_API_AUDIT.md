# SteelSync — Pre-API UI, Data Integrity & Evaluation Audit

**Project:** SteelSync — *From incidents to intelligence.*  
**Case Study:** No. 132 (Variant B — Jamshedpur Manufacturing Plant, ~150 synthetic near-miss notes/month)  
**Scope Note:** Pre-API audit only. `GEMINI_API_KEY` is intentionally **not configured**; zero live Gemini API calls were executed.

---

## 1. Visual Design System & Navigation Fixes

- **Layered Smoked-Glass System (`frontend/src/index.css`):** Upgraded `.glass-panel`, `.glass-elevated`, `.glass-card-interactive`, `.glass-amber`, `.glass-nav`, `.glass-popover`, and `.glass-table-wrap` with frosted-glass translucency (`backdrop-filter: blur(20px–26px)`), subtle inner top-edge highlights, and layered ambient radial glow behind primary panels. Retained palette (`#070708`, `#141416`, `#FFB020`, `#F5F5F7`, `#22C55E`, `#EF4444`).
- **Sidebar Tagline & Scroll Position (`Layout.jsx`, `App.jsx`):** Widened desktop sidebar (`272px`) and enabled wrapping on the tagline so *"From incidents to intelligence."* displays in full without clipping. Added scroll reset (`window.scrollTo`) on route/page change.

---

## 2. Page-by-Page Functional & Structural Verification

1. **Overview Dashboard (`OverviewPage.jsx`):**
   - Aligned both horizontal chart cards with equal header heights (`min-h-[56px]`), `h-80` plot containers, top-8 bars, and aligned bottom footers (`Full Analytics →` moved cleanly to the footer).
   - Added live Supervisor Verification Progress bar calculated from actual DB statement counts (`0 of 769` statements approved post-Stage 4 refresh; `INC001` at `v8`).
   - Displayed explicit UTC timestamps (`formatUtcTimestamp`) while keeping ISO-8601 UTC internally.
2. **Incident Management (`IncidentsPage.jsx`):**
   - Moved Add/Edit Incident and Ground Truth (35 held-out cases) into mutually exclusive glass modals with Escape-to-close, permanent labels, native `<input type="date">` / `<input type="time">`, and `Unknown / Not provided` default shift (`""`) so unknown shifts never default to `"Morning"`.
3. **AI Prompt Pipeline (`PipelinePage.jsx`):**
   - Separated Stage `01`–`04` headers from status badge rows so `STAGE 04` stays single-line across desktop widths.
   - Displayed `Not applicable` on Processing Model controls when Non-AI Baseline is selected, locked displayed outputs to the active selected `run_id` (`Latest Run` vs `Historical Run`), and updated `skip_existing` batch resume in Gemini mode to track `(processing_mode, model_used, prompt_id)`.
4. **Hazard & Root-Cause Analytics (`AnalyticsPage.jsx`, `backend/app/pipeline.py`):**
   - Replaced developer implementation phrasing with operational analytics copy (*"Compare reported hazards and observations across all production shifts."*).
   - **Normalised Contributing-Condition Grouping:** Replaced raw worker-role sentence fragmentation with 11 source-grounded condition groups totaling **116** occurrences across **110** incidents (one incident counts at most once per group; dual-condition notes explain totals > 110):
     - `Mobile equipment blind-spot / no-horn movement` (`16`)
     - `Oil leakage onto walkway / floor` (`15`)
     - `Unresolved / Ambiguous (cause not stated)` (`13`)
     - `Suspended load swinging` (`12`)
     - `Exposed or damaged electrical cable` (`11`)
     - `Loose / unsecured floor grating` (`11`)
     - `Missing or open machine guard` (`11`)
     - `Hot slag / molten splash onto walkway` (`10`)
     - `Inadequate dust / fume containment or ventilation` (`10`)
     - `Water pooling on floor` (`6`)
     - `Local extraction fan switched off` (`1`)
   - **Causal Mechanisms vs. Root Causes:** Extracted **18** distinct explicitly stated immediate causal mechanisms (**23** total occurrences, including `Local ventilation lagging during transfer` (`6`) and `Local extraction fan switched off` (`1`)), kept separate from deeper underlying systemic root causes (`Root cause not established`).
   - Confirmed **9** recurring cross-shift reported hazards, **1** recurring ambiguous observation (`Unusual smell`), and **2** unknown-shift incidents.
5. **Incident Reports (`ReportsPage.jsx`):**
   - Sticky left report navigator (`lg:sticky lg:top-20`) paired with 9 structured, collapsible sections on the right (`print:block` opens all sections for print) plus explicit `who` and `injury_reported` fields.
6. **Supervisor Review & Immutable Audit History (`ReviewPage.jsx`, `backend/app/pipeline.py`):**
   - Upgraded Stage 4 atomic safety statement coverage to **769** statements across **110** reports (`Explicit Causal Mechanism` and `Date & Time` claims added alongside `Event`, `Observed Hazard`, `Hazard Category`, `Contributing Condition`, `Location`, `Shift`, `Worker Role`, and `Injury Status`).
   - Reconciled the `INC001` `v7` audit discrepancy: `review_history` recorded a single statement-level approval (`INC001-deterministic_non_ai-v7-S1`: `Pending -> Approved`) while `S2..S6` remained `Pending` and the report remained `Draft - Pending Supervisor Review`. Audit rows now display `Report vN`, `statement_label`, `action_label`, `Human Review` vs `Automated Test`, and UTC timestamp without mutating past records. After refreshing Stage 4 for expanded coverage, `INC001` advanced cleanly to `v8` (`Draft - Pending Supervisor Review`) while preserving the `v7` history row.

---

## 3. Shift-Normalisation & Prompt Governance

- **Shift Policy (`documentation/shift_policy.md`, `backend/app/db.py`):** Accepts only explicit `Morning`, `Evening`, `Night` (or unambiguous timestamps during extraction). Any unrecognised term (e.g., `"afternoon"`) remains `Unknown / Not provided` (`null`).
- **Independent Prompt Examples & SHA-256 Revision Metadata (`prompts/*`, `backend/app/prompts_store.py`, `PromptsPage.jsx`):**
  - Replaced `"afternoon shift"` in `extraction_v1..v3` and `report_generation_v1` `DEV_EX_01` examples with `"evening shift"`.
  - Synchronised top-level `version` fields with the latest `version_history` entries, added explicit `experimental_version` (`V1`, `V2`, `V3`) badges, and computed 12-char SHA-256 `content_hash` digests on `/api/prompts`.
  - Verified zero exact or near-match (`Jaccard >= 0.75`) leakage between prompt examples and `data/ground_truth.json`.

---

## 4. Ground-Truth Annotation Audit (`v1.0-original` vs `v2.0-proposed`)

Official validation scoring remains pinned to **`v1.0-original`** (`data/ground_truth.json`, 35 cases): deterministic baseline achieved **27 Correct, 8 Partly Correct, 0 Wrong, 0 Unverifiable (77.14% all-field strict match)**.  
Inspection of all 8 remaining `Partly Correct` cases confirmed every single discrepancy was a `who` (worker role) annotation copied from synthetic generator metadata that does not appear verbatim in the source note (`INC022`, `INC025`, `INC031`, `INC035`, `INC040`, `INC042`, `INC043`, `INC044`).  
Rather than silently mutating benchmark data, all 8 proposed fixes are logged in `data/ground_truth_proposed_v2.json` (`v2.0-proposed` — `Pending Manual Confirmation`) and exposed via `GET /api/evaluation/ground-truth-audit` in the Evaluation Workbench.

---

## 5. Pending Live AI Phase Items

1. Configure `GEMINI_API_KEY` in root `.env` and validate compatible Gemini models (`gemini-3.5-flash-lite` / `gemini-3.8-flash`; `gemini-2.5-flash` and `gemini-2.5-pro` return `404 NOT_FOUND` for new users).
2. Execute 35-case validation across `extraction_v1`, `extraction_v2`, and `extraction_v3` using Live Gemini mode.
3. Run 10-run reliability experiment (`temperature=0.0`), fast vs. reasoning model comparison, and measured human vs. AI productivity timing log.
4. Perform manual supervisor review / sign-off confirmation on the 8 `v2.0-proposed` ground-truth annotations if adopted for post-API analysis.
