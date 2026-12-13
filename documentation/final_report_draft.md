# SteelSync — Final 2–3 Page Academic Case Study Report Outline (Case Study #132, Variant B)

> **Verification Status:** Compiled into the updated 3-page PDF at [SteelSync_Case_Study_Report.pdf](SteelSync_Case_Study_Report.pdf) using live verified metrics, native OOXML Excel PivotTables, complete `35/35` `gemini-3.8-flash` (`EVAL-CMP-CEA1C62F`) + `35/35` `gemini-3.5-flash` (`EVAL-ALTCMP-7CB23A3B`) matched model comparisons, `10/10` automated productivity breakdown, and explicit disclosure of remaining dedicated-Pro-SKU & human-stopwatch boundaries.

---

## Page 1 — Problem Framing, Architecture & Data Design (~0.9 Page)
1. **Plant Context & Business Question:** Jamshedpur manufacturing plant (~`150` unstructured near-miss notes/month across Morning, Evening, Night, and Unknown shifts). Core question: *"Which hazards repeat across shifts?"* with mandatory human verification of every safety line.
2. **Dataset & Leakage Isolation:** `110` synthetic near-miss reports (`synthetic_incidents.csv/.xlsx`), separate `35`-case `ground_truth.json` (`v1.0-original`), and `DEV_EX_*` few-shot examples verified isolated.
3. **4-Stage Pipeline & Guardrails:**
   - Stage 1: ID/shift/duplicate schema gate.
   - Stage 2: Six-block prompt (`extraction_v3`) + normalization preserving raw responses.
   - Stage 3: `counting_v1` + mandatory deterministic Pandas verification (`>=2` distinct known shifts; `Ambiguous / unconfirmed hazard` separated).
   - Stage 4: `report_generation_v1` + atomic safety statements locked behind `HTTP 409` SQLite supervisor review.

## Page 2 — Experimental Results, Prompt Iterations & Productivity Comparison (~1.1 Pages)
1. **110-Record Execution & Cross-Shift Finding:** Both Deterministic Non-AI (`110/110`, `97` hazards / `13` ambiguous, `0/110` approved) and Live `gemini-3.5-flash-lite` (`110/110`, `100` hazards / `10` ambiguous, **`9` canonical reported `observed_hazard` labels** repeating across all `3` known shifts → **`8` recurring parent `hazard_category` buckets**, `Oil leakage: 14` = `6M/4E/4N`; **`5/110` manually Supervisor Approved** [`INC001`, `INC011`, `INC035`, `INC046`, `INC048`; `50` reviewed field statements including `2` human corrections on `INC046` & `INC035`; `0` auto-approved]) completed cleanly. Stage 3 reconciled `21` historical (`RUN-1B586A90`, `108` records) vs `22` latest (`RUN-BB8CD1D3`, `110` records) raw `counting_v1` discrepancies (`Corrected by Verification Gate`, `0` unresolved). Both Baseline and Live AI Excel workbooks contain **3 genuine native OOXML PivotTables (`Native_Hazard_Pivot`, `Native_Category_Pivot`, `Native_Cause_Pivot`) + PivotCache bound to `ProcessedRecordsTable`**, refreshed & calculated in Microsoft Excel `16.102.1` alongside `=COUNTIFS(...)` sheets, reconciled `100%` against Pandas (`0` mismatches, Grand Total `110`).
2. **Controlled Single-Variable Iterations (`35` cases, `EVAL-VAL-F03B12E3` for V3):**
   - `V1 (1.0.3)` → `V2 (2.0.3)` (constraints only): Strict `51.43%` → **`60.0%`** (`+8.57 pp`), unsupported claims `5` → `1`, missing-info `88.57%` → `100.0%`.
   - `V2 (2.0.3)` → `V3 (3.0.3)` (examples only; 2 few-shot `DEV_EX_*` examples): Raw AI strict `54.29%` → **`57.14%`** (`+2.85 pp`), post-guardrail steady at **`60.0%`** (`+0.0 pp`, `100.0%` acceptable = `21` Correct + `14` Partly Correct).
3. **Reliability (`10` runs on `INC001`):** `100%` correctness, `100%` schema compliance, **`50%`** canonical hash consistency (`2` capitalization variants `"oil..."` vs `"Oil..."` in `explicitly_stated_cause`; `2,019.8 ms` mean).
4. **Model Comparison (`35/35` Complete Matched Sets — Both 3.8-Flash & 3.5-Flash):**
   - Alternative `gemini-3.5-flash` (`35/35` COMPLETE, non-Pro Flash, `EVAL-ALTCMP-7CB23A3B`): **`62.86%`** (`22/35`) vs **`60.0%`** (`21/35`) strict (`+2.86 pp`), **`60.0%`** vs **`57.14%`** raw AI strict, `0` vs `1` unsupported claims, `9.19s` (`7.21s` median) vs `1.70s` (`1.47s` median) latency (`~5.42x` slower).
   - Primary `gemini-3.8-flash` (`35/35` COMPLETE `INC001`–`INC100`, `EVAL-CMP-CEA1C62F`, `thinking=True` metadata with default dynamic thinking tokens): **`62.86%`** (`22/35`) vs **`60.0%`** (`21/35`) strict (`+2.86 pp`), **`62.86%`** (`22/35`) vs **`57.14%`** (`20/35`) raw AI strict (`+5.72 pp`), `0` vs `1` unsupported claims, `100.0%` vs `97.14%` `hazard_category` accuracy (`INC046` fixed), **`47.79s`** (`46.37s` median) vs `1.70s` (`1.47s` median) latency (`~28.17x` slower; completed final `3` cases `INC076`, `INC090`, `INC100` cleanly after Dec 13 `20 RPD` reset).
   - `[GAP DISCLOSED: gemini-2.5-pro returned 404 MODEL_UNAVAILABLE; neither 3.8-flash nor 3.5-flash is documented by Google as a dedicated Pro or standalone reasoning SKU on the free tier]`.
5. **Automated Productivity & Quality Rubric (`10/10` Matched Incidents Complete — Separate from Human-Inclusive Claims):**
   - Non-AI Python (`0.1472 s`, `4,076.09 inc/min`, **`9.95/10` provisional**) vs. Live Gemini (`134.51 s` active across Seg 1 `93.28s` + Seg 2 `41.23s`, or `138.94 s` wall incl. `4.4342 s` Seg-1 quota stop; `4.46 inc/min` active, **`9.75/10` provisional**), with full case-by-case rubric evidence table (`07_case_by_case_quality_rubric_breakdown.md`), AI wins (`INC041` acid mist, `INC011`), parity (`INC048`, `INC050`), and errors (`INC035`, `INC046`).
   - Human Supervisor Review stopwatch duration remains **`Not Measured`** and rubric confirmation remains **Provisional / Pending Human Confirmation**.

## Page 3 — Error Audit, Responsible AI & Go/No-Go Decision (~0.8 Page)
1. **Hallucination & Error Ledger (`25` Reconciled Entries):** `8` unsupported claims, `8` `v1.0-original` GT defects, `5` API failures (`CMP-3.8-FLASH` historical `503` + `CMP-3.5-FLASH` `504`/`429`), `1` classification error (`INC046`), `1` Stage 3 arithmetic batch (`21`/`22` discrepancies caught by Pandas), `1` baseline fix (`INC030`), `1` compound metadata phrasing (`INC033`), `0` non-verbatim quotation errors.
2. **Responsible AI & Go/No-Go:** Explains why `100%` JSON schema and quotation matching ≠ factual accuracy; discloses baseline held-out debugging caveat and Free-Tier quota limits; concludes **`NO-GO FOR OPERATIONAL MANUFACTURING DEPLOYMENT`** (academic supervisor-gated prototype only).
3. **Viva Walkthrough Checklist:** Dashboard → Incidents (`110` + `35` isolated GT) → 4-stage pipeline → Cross-shift analytics → Evaluation Workbench (Tabs 1–6) → Supervisor Review (`HTTP 409` gate + statement review).
