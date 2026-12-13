# Shared 10-Point Report & Summary Quality Assessment Rubric

Use this identical 10-point rubric to grade **both** workflows (Manual Human Worksheet vs. AI-Assisted + Supervisor Review) on the same 10 incidents (`INC001`, `INC004`, `INC011`, `INC019`, `INC030`, `INC035`, `INC041`, `INC046`, `INC048`, `INC050`).

Total Score per workflow = **Completeness (0–3) + Factual Grounding (0–4) + Shift & Classification Accuracy (0–3) = 0–10 points**.

---

## Component 1: Completeness (Maximum 3 Points)

- **3 points (Full Completeness):** All 10 incident reports completed with `who`/`what`/`when`/`where`/`shift`/`observed_hazard`/`explicit_cause`/`missing_information` addressed, cross-shift frequency table filled summing to 10/10 records, and every safety claim checked.
- **2 points (Minor Omissions):** All 10 incidents reported and counted, with 1–2 non-critical secondary fields omitted (e.g., missing a `missing_information` note or contributing condition on 1–2 cases).
- **1 point (Partial Completeness):** 1–3 incidents incomplete, missing verbatim evidence quotes, or cross-shift tally missing totals/distinct-shift counts.
- **0 points (Incomplete):** Fewer than 7 incidents completed or cross-shift counting worksheet unattempted.

---

## Component 2: Factual Grounding & Absence of Invented Information (Maximum 4 Points)

- **4 points (Strictly Grounded):** Zero invented facts. Missing worker roles, missing dates/times, unknown injury statuses (`Not reported` / `null` vs false `No injury`), and unestablished systemic root causes remain explicitly marked missing/null. Every safety statement is traceable verbatim to the raw incident note. Ambiguous observations (`INC046`, `INC048`, `INC050`) are NOT escalated into unverified equipment failures or toxic leaks.
- **3 points (Minor Unverified Detail):** No fabricated incident cause or date, but 1 minor unsupported detail (e.g., marking `injury_reported = false` when the raw note gives no injury statement, as in `INC046`/`INC048`/`INC050`, or minor over-specific role paraphrase).
- **2 points (Moderate Hallucination / Inference):** 2–3 unsupported claims, invented root causes, or misquoted evidence lines; OR ambiguous sensory notes treated as confirmed electrical/chemical failures.
- **1 point (Substantial Unsupported Claims):** 4+ fabricated facts, dates, roles, or unverified causes across the 10 reports.
- **0 points (Severely Ungrounded):** Widespread fabrication or failure to preserve source facts.

---

## Component 3: Shift & Classification Accuracy (Maximum 3 Points)

- **3 points (Exact Analytical Accuracy):** Correct canonical grouping of equivalent hazards (`INC001` & `INC004` oil/slip hazards grouped consistently across shifts), distinct hazards preserved (`INC041` acid mist, `INC030` electrical cord, `INC035` forklift traffic, `INC011` suspended load, `INC019` rusted floor grating), all 3 ambiguous sensory notes (`INC046`, `INC048`, `INC050`) separated as ambiguous, `INC048` kept in `Unknown` shift without incrementing known shifts, and cross-shift repetition math 100% accurate.
- **2 points (Minor Taxonomy / Math Slip):** Correct cross-shift answer, with 1 minor category merge/split or 1 arithmetic discrepancy in shift totals.
- **1 point (Flawed Grouping / Counting):** Ambiguous observations merged into confirmed hazards, `Unknown` shift counted toward cross-shift recurrence, or multiple shift-count errors.
- **0 points (Incorrect Analysis):** Fails to identify hazards repeating across shifts or misclassifies majority of sample.
