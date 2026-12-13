# SteelSync — Stage Justification, AI-Use Disclosure & Responsible AI Review

## 1. Justification for Every Pipeline Stage and Human Checkpoint

- **Stage 1 (Input Validation & Duplicate Gate):** Prevents malformed IDs (`INC###`), blank notes, or duplicate submissions from distorting shift hazard counts before any model inference.
- **Stage 2 (Structured Extraction & Cause Grouping):** Separates *observed facts* (`observed_hazard`, `explicitly_stated_cause`) from speculative *possible root causes* (`possible_root_cause: null` unless explicitly supported) while preserving verbatim `source_evidence`.
- **Stage 3 (Count & Independent Verification):** Live `counting_v1` produced `21` shift/category arithmetic discrepancies on `108` records (`RUN-1B586A90`) and `22` on the full `110`-record aggregate (`RUN-BB8CD1D3`); deterministic Pandas independently aggregates Morning, Evening, Night, and Unknown shifts (`Corrected by Verification Gate`, `0` unresolved failures; identifying `9` recurring `observed_hazard` labels rolling into `8` recurring parent `hazard_category` buckets, while keeping `1` recurring ambiguous observation `Unusual smell` separated) and exports **native OOXML Excel PivotTable verification workbooks** ([results/baseline/](../results/baseline) & [results/live_ai/](../results/live_ai) — refreshed in desktop Microsoft Excel `16.102.1` with `PivotCache` + `3` PivotTables bound to `ProcessedRecordsTable` alongside `=COUNTIFS(...)` formulas, `0` Pandas mismatches).
- **Stage 4 & Mandatory Supervisor Checkpoint:** Generates atomic safety statements linked to verbatim evidence and enforces a backend `HTTP 409 Conflict` lock until a human supervisor verifies every statement for the active `report_version`.

---

## 2. Seven-Pillar Responsible AI Review

1. **Bias:** Prohibits attributing blame or inferring unstated worker roles; flags metadata role inference (e.g., `INC035` `"Forklift operator"`).
2. **Privacy:** Uses `110` anonymised synthetic near-miss notes; API credentials stay server-side in `.env` and never enter frontend code or artifacts.
3. **Copyright & Licensing:** Synthetic dataset, schemas, and prompts were authored specifically for Case Study #132; OSS packages (React, FastAPI, Pandas, Recharts, OpenPyXL) retain MIT/BSD/ISC licenses.
4. **Transparency & Quotation Matching Limits:** Substring quotation matching (`100%` in V1–V3) only proves cited phrases exist in source text — it does **not** prove semantic or classification correctness (`INC046`).
5. **Hallucination & Extraction Safeguards (Non-Absolute):** V2/V3 negative constraints reduced unsupported claims from `5` (V1) to `1` (V2/V3), and deterministic verification gates caught `21`/`22` Stage 3 arithmetic errors. However, these safeguards are **not infallible guarantees** — observed live outputs still exhibited inferred metadata (`INC035`) and incorrect hazard classification (`INC046` *abnormal clicking* classified as `Electrical hazard`), reinforcing mandatory human review.
6. **Mandatory Human Oversight (HITL):** Safety classification errors in a manufacturing plant create physical risk; AI reports always remain drafts awaiting line-by-line supervisor sign-off.
7. **AI-Use Disclosure:**
   - **ChatGPT:** Case study analysis, prompt engineering iteration design, and refinement prompts.
   - **Google Antigravity:** Full-stack implementation, auditing, evaluation harness, documentation, and verification.
   - **Google Gemini API (`google-genai`):** Executed `110`-record batch (`gemini-3.5-flash-lite`), `35`-case V1/V2/V3 audits, `10`-run reliability (`INC001`), checkpoint-resumed **`35/35` `gemini-3.8-flash` comparison** (`EVAL-CMP-CEA1C62F` after prior `503`/`20 RPD` stops at `32/35`), complete `35/35` `gemini-3.5-flash` alternative comparison (`EVAL-ALTCMP-7CB23A3B`), and complete `10/10` isolated productivity run (`gemini-2.5-flash` / `gemini-2.5-pro` returned `404 MODEL_UNAVAILABLE` for new API keys).
   - **Deterministic Python Software Logic (Non-AI):** Offline baseline rules (`77.14%` strict on `35` cases, previously debugged against held-out cases), Pandas cross-shift counting, JSON Schema gates, and provisional rubric checks.
   - **Prototype Boundary:** Synthetic academic experiments do **not** qualify SteelSync for live plant safety decisions.

---

## 3. Known Limitations & Transparency Scope
- **Ground-Truth Annotation Quality:** Official validation stays pinned to `v1.0-original` (`35` cases); `8` generator-metadata `who` defects (`INC022`, `INC025`, `INC031`, `INC035`, `INC040`, `INC042`, `INC043`, `INC044`) are logged separately in [ground_truth_proposed_v2.json](../data/ground_truth_proposed_v2.json).
- **Fairness Caveat (Baseline vs. AI):** Non-AI rules were previously refined on held-out cases whereas Gemini V1–V3 (V1/V2: 1 few-shot example; V3: 2 independent `DEV_EX_*` few-shot examples) ran strictly out-of-sample without ground-truth tuning.
- **Model Comparison & Productivity Coverage:** Primary `gemini-3.8-flash` (`thinking=True` metadata; default dynamic thinking tokens observed) completed all **`35/35` matched cases** (`EVAL-CMP-CEA1C62F`: **`62.86%`** strict & raw AI vs `60.0%` / `57.14%` Flash-Lite, `0` vs `1` unsupported, `47.79 s` mean latency) across multi-day `20 RPD` checkpoint resumes, alongside complete `35/35` `gemini-3.5-flash` (`62.86%` vs `60.0%` strict, `9.19 s` mean). Neither Flash model is a dedicated Pro reasoning SKU (`gemini-2.5-pro` returned `404`). All `10/10` isolated productivity incidents completed on `gemini-3.5-flash-lite` with case-by-case provisional rubric breakdown (`9.95/10` Non-AI vs `9.75/10` AI), while human supervisor review stopwatch time remains `Not Measured`.

---

## 4. Go / No-Go Deployment Recommendation

**Decision:** **`NO-GO FOR OPERATIONAL MANUFACTURING DEPLOYMENT.`**

While the **academic prototype demonstration** is functional (full 4-stage baseline/AI execution, official `EVAL-VAL-F03B12E3` validation, reliability, V1–V3 iterations, `25`-entry hallucination ledger, automated `10`-incident productivity comparisons, and `5/110` manually supervisor-approved demo reports with `50` reviewed field statements including `INC046` & `INC035` human corrections), operational industrial plant deployment remains permanently **NO-GO** (synthetic dataset, `57.14%` raw AI / `60.0%` post-guardrail strict accuracy, `INC046`-class classification errors, unmeasured human review stopwatch time, `105/110` reports unreviewed, and unverified dedicated reasoning-SKU comparison).
