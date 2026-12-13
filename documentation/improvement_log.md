# SteelSync — Controlled Prompt Improvement Log & Evidence-Based Reflection

## 1. Controlled Single-Variable Prompt Iterations (V1 → V2 → V3)
All three iterations ran cleanly on **35 held-out ground-truth cases (`v1.0-original`)** using `gemini-3.5-flash-lite` at `temperature=0.0`, changing **exactly one prompt block per version** while keeping schemas, Role, Context, Task, Format, and inputs identical ([v1_v2_v3_experiment.json](../results/evaluation/v1_v2_v3_experiment.json)).

| Version | Variable Changed | Strict All-Field Accuracy | Raw AI Strict Accuracy | Acceptable (`Correct + Partly`) | Unsupported Claims | Missing Info Accuracy | Mean Latency |
|---|---|---|---|---|---|---|---|
| **V1 (`1.0.3`)** | Baseline 6-block prompt | `51.43%` (`18/35`) | `48.57%` (`17/35`) | `97.14%` (`34/35`, `1` Wrong) | `5` | `88.57%` (`31/35`) | `1,594.61 ms` |
| **V2 (`2.0.3`)** | **Constraints only:** explicit negative constraints against inventing unstated metadata, `injury_reported`, and `possible_root_cause` | **`60.0%`** (`21/35`, `+8.57 pp`) | `54.29%` (`19/35`) | **`100.0%`** (`35/35`) | **`1`** (`-4`) | **`100.0%`** (`35/35`) | `1,707.09 ms` |
| **V3 (`3.0.3`)** | **Examples only:** keeps V2 constraints verbatim; adds ambiguous sensory cue example (`DEV_EX_AMB_01`) | **`60.0%`** (`21/35`, `+0.0 pp` delta) | **`57.14%`** (`20/35`, `+2.85 pp`) | **`100.0%`** (`35/35`) | **`1`** | **`100.0%`** (`35/35`) | `1,696.28 ms` |

---

## 2. Evidence-Based Reflection

### What Worked Well
1. **Strict JSON Schema & Type Enforcement:** Delivered `100.0%` structural schema compliance across all 35 evaluation cases (V1–V3), all 10 reliability runs (`INC001`), and all 110 live dataset notes.
2. **Stage-by-Stage Guardrails & Human Gate:** Combining verbatim `source_evidence` validation, taxonomy normalization, Pandas count cross-checking, and version-bound SQLite statement locks prevented stale or unverified approvals.
3. **Zero Quotation Hallucination:** Verbatim substring evidence matching achieved `100.0%` across V1–V3 and audited `110`-record flags (`0` fabricated `source_evidence` spans).

### What Failed or Exposed Limitations
1. **Unstated Role Inference (`INC035`):** Even under V2/V3 constraints, Gemini inferred `who="Forklift operator"` from `"a forklift carrying high crates"`, failing our verbatim metadata check (`Fact unverifiable`).
2. **Boundary Ambiguity (`INC046`):** Gemini classified *"an abnormal clicking sound near the substation exterior fence"* as `Electrical hazard` instead of `Ambiguous / unconfirmed hazard`.
3. **Zero-Temperature Stochastic Variance (Reliability Test):** Running `extraction_v3` 10 independent times on `INC001` at `temperature=0.0` yielded `100%` correctness and schema compliance, but only **`50.0%` modal canonical output consistency** across `2` canonical hashes.
4. **Upstream API Quotas & Stage 4 Fallbacks:** Free-Tier daily limits (`20` RPD on `gemini-3.8-flash` and `gemini-3.5-flash`) initially paused comparisons at `24/35` (`32/35` on Dec 12) and `30/35` before completing **`35/35`** for both models (`EVAL-CMP-CEA1C62F` and `EVAL-ALTCMP-7CB23A3B`) across multi-day checkpoint resumes, while 3 Stage 4 report calls (`INC029`, `INC043`, `INC057`) fell back to deterministic structured statements.

### Why Stricter Negative Constraints Improved V2 Over V1
In V1 (`5` unsupported claims), Gemini repeatedly defaulted `injury_reported` to `false` when notes said nothing about injuries (`INC002`, `INC045`, `INC046`, `INC100` — causing missing-info accuracy to drop to `88.57%` and causing `1` `Wrong` score on `INC046`). Tightening V2's **Constraints** block eliminated every unsupported `injury_reported: false` default immediately (`100.0%` missing-info accuracy, `0` Wrong cases, `-4` unsupported claims, `+8.57 pp` strict gain).

### Why V3 Improved Raw AI Accuracy Without Changing Post-Guardrail Strict Accuracy
Adding `DEV_EX_AMB_01` in V3 improved **raw AI strict accuracy (`54.29% → 57.14%`, `19/35 → 20/35`)** because the raw model emitted cleaner phrasing without relying on post-extraction normalization on a previously un-normalized phrase. However, because deterministic post-guardrail normalization (`normalise_gemini_hazard`) had **already** corrected that phrase cleanly in V2, final post-guardrail strict accuracy remained flat at **`60.0%` (`21/35`)** — proving guardrails and few-shot examples overlapped rather than resolving the remaining V3 bottlenecks (`5` case-only `who` differences, `5` GT omitted `who` defects, `3` role specificity/inference gaps, and `INC046` sound cues).

### Deterministic Baseline (`77.14%`) vs. Live Gemini V3 (`60.0%`) & Fairness Caveat
The deterministic rule baseline scored higher strict accuracy (`77.14%` = `27/35` vs `60.0%` = `21/35`) **not** because regex understands safety text better generally, but for two explicit reasons:
1. **Prior Held-Out Debugging (Fairness Limitation):** During earlier development (`baseline_audit.md`), deterministic precedence rules were explicitly debugged against held-out cases (`INC030`, `INC039`, `INC046`, `INC067`) and exact ground-truth casing conventions (`Lubrication Attendant`, `Press Operator`). In contrast, Gemini V1/V2 (with single independent example `DEV_EX_01`) and V3 (with two few-shot examples `DEV_EX_01` + `DEV_EX_AMB_01` — **few-shot, not zero-shot**) ran strictly out-of-sample against frozen prompts without tuning on `ground_truth.json`.
2. **Formatting Sensitivity:** Case-sensitive scoring penalized `5` valid AI `who` extractions solely for sentence-case second words (`Lubrication attendant` vs `Lubrication Attendant`). On chemical specificity (`INC041` `"Acid mist escape"`) and concise clause isolation (`INC011`), Gemini outperformed deterministic templates.

### Why Deterministic Pandas Counting Was Mandatory
Executing Stage 3 with `counting_v1` over all live AI records produced **`21` historical (`RUN-1B586A90`, `108` records) and `22` cumulative (`RUN-BB8CD1D3`, `110` records) shift and category arithmetic discrepancies** (e.g., `Dust and fume accumulation`: AI reported `10` total vs `9` actual in Python; `Exposed electrical cable`: AI reported `10` vs `11`). Autonomous LLM summation over 100+ JSON rows is unreliable; deterministic Pandas aggregation overruled AI totals (`Corrected by Verification Gate`, `0` unresolved) and enforced `"recurs across >= 2 known shifts"` cleanly.

### Why JSON Schema Compliance & Quotation Matching Do Not Guarantee Factual Accuracy
All 35 V3 runs achieved `100.0%` JSON schema compliance and `100.0%` verbatim `source_evidence` matching, yet strict factual accuracy was `60.0%` (`21/35` + `14` `Partly Correct`). A schema validates **shape**, and substring matching checks **presence of cited text**, but neither catches semantic misclassification (`INC046` sound mapped to `Electrical hazard`) or metadata role inference (`INC035` `"Forklift operator"`).

### Productivity Impact: Speed vs. Quality vs. Flexibility
Across all **`10` matched frozen incidents** ([automated_non_ai_vs_ai_comparison.json](../experiments/productivity/automated_non_ai_vs_ai_comparison.json)):
- **Automated Speed (`10`-Incident Matched Set):** Deterministic Python (`0.1472 s`, `4,076.09 inc/min`) vastly outperformed remote Live Gemini AI (`134.51 s` active processing across Segment 1 + Segment 2, or `138.94 s` incl. `4.4342 s` Segment-1 quota-stop overhead; `4.46 inc/min` active). AI did **not** speed up local automated execution; any productivity gain applies only relative to manual human reporting, and human supervisor review time remains `Not Measured`.
- **Quality & Flexibility:** Non-AI achieved `9.95/10` vs AI `9.75/10` (`Provisional`, skewed by prior baseline tuning), while Live Gemini demonstrated superior out-of-sample adaptability (guided by frozen few-shot examples) on novel phrasing (`INC041` acid mist, `INC011` cause isolation) without code changes, and matched `10.0/10` parity on `INC048` & `INC050`.

### What Should Be Improved in Future Versions (V4+)
1. Retain V2 negative constraints and expand sensory-cue guardrails to treat `"clicking"`, `"humming"`, `"buzzing"`, and unconfirmed sound/odour phrases as `Ambiguous / unconfirmed hazard` when no fault source is stated.
2. Normalize `who` title-casing cleanly or evaluate `who` case-insensitively alongside frozen `v1.0-original`.
3. Resolve the `8` disputed `v2.0-proposed` ground-truth worker roles before conducting out-of-sample generalization tests.
4. Measure genuine human supervisor review stopwatch duration across representative reports before claiming net operational time savings.
