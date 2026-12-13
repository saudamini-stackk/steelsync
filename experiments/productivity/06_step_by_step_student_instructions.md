# Step-by-Step Instructions: SteelSync Manual vs. AI-Assisted Productivity Experiment

**Case Study:** #132 Variant B — SteelSync (Jamshedpur Manufacturing Plant)
**Frozen Sample (10 Incidents):** `INC001`, `INC004`, `INC011`, `INC019`, `INC030`, `INC035`, `INC041`, `INC046`, `INC048`, `INC050`

---

## Before You Begin
- Make sure you have a stopwatch (phone timer or physical stopwatch) ready.
- **Do NOT look at the SteelSync UI or AI reports before completing Part A (Manual Workflow)**, otherwise your manual completion time and answers will be biased.

---

## Part A: Measure Manual Reporting Without AI
1. Open [01_selected_incidents_source_notes.csv](01_selected_incidents_source_notes.csv) alongside the blank [02_manual_incident_report_worksheet.csv](02_manual_incident_report_worksheet.csv) (or `.md`) and [03_manual_cross_shift_counting_worksheet.csv](03_manual_cross_shift_counting_worksheet.csv).
2. **Start your stopwatch.**
3. Read each of the 10 raw incident notes and fill out all columns in `02_manual_incident_report_worksheet`:
   - Extract `who`, `date`, `time`, `shift`, `location`, `observed_hazard`, `hazard_category`, `explicitly_stated_cause`, `possible_root_cause`, `injury_reported`, `missing_information`, and verbatim `source_evidence`.
   - Leave unstated fields blank or mark `Not provided` — never invent missing details.
4. Immediately open `03_manual_cross_shift_counting_worksheet`, count each hazard category across `Morning`, `Evening`, `Night`, and `Unknown` shifts, calculate `distinct_known_shifts` (ignoring `Unknown`), and identify which hazards repeat across 2+ shifts.
5. **Stop your stopwatch** when both worksheets are complete.
6. Write your exact start time, end time, and elapsed minutes into `05_stopwatch_measurement_sheet`.

---

## Part B: Measure Mandatory Human Supervisor Review of the Isolated AI Draft Reports
1. **Note the isolated AI processing time** already measured and recorded in `05_stopwatch_measurement_sheet.md` and `isolated_ai_run/ai_timed_run_report.json` (`97.71 s` / `1.63 min` wall-clock for `8/10` completed incidents before the Free-Tier 500 RPD daily quota cap on `gemini-3.5-flash-lite` halted on `INC048`; remember total AI workflow time always includes human supervisor verification!).
2. Open the unapproved draft reports generated in `experiments/productivity/isolated_ai_run/draft_reports_for_review.md` (`8` draft reports / `54` atomic safety statements) alongside `01_selected_incidents_source_notes.csv`.
3. **Start your stopwatch.**
4. For **each** generated draft report, verify every safety-related statement against the original raw note:
   - Mark each statement as `Approve`, `Correct` (with corrected text), or `Reject`.
   - Record any missed omissions, false positives, or ambiguity adjustments before signing off the incident.
5. **Stop your stopwatch** once all generated draft reports have every safety statement reviewed and signed off (`8` reports matching `1.63 min` AI runtime, OR wait for daily quota reset to run `INC048`/`INC050` first for a full `10/10` paired timing).
6. Write your exact human review elapsed minutes into `05_stopwatch_measurement_sheet.md`.

---

## Part C: Score Quality & Record Results in SteelSync UI
1. Grade your **Part A Manual Worksheets** and **Part B AI-Assisted Reviewed Output** independently using [04_shared_10point_quality_rubric.md](04_shared_10point_quality_rubric.md) (`Completeness 0–3` + `Grounding 0–4` + `Shift/Classification Accuracy 0–3`).
2. Open SteelSync -> **Testing & Evaluation** -> **Tab 6: Productivity**.
3. Enter your measured **Manual Workflow Time (min)**, **AI Processing Time (min)** (from `05_stopwatch_measurement_sheet`), **Human Supervisor Review Time (min)**, and the two **Quality Scores (/10)**, then submit.
4. Verify the dashboard calculates:
   - `AI-Assisted Total = AI Processing + Human Review`
   - `Time Saved = Manual - AI-Assisted Total`
   - `Percentage Time Saved = (Time Saved / Manual) × 100`
