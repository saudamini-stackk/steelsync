# SteelSync — Resumable Experiments & Free-Tier Quota Recovery Guide

## 1. Preserved Experimental Checkpoints & Quota Limits

Latest verified telemetry ([quota_availability_recheck.json](../results/evaluation/quota_availability_recheck.json) and [evaluation_metrics_reconciliation.json](../results/evaluation/evaluation_metrics_reconciliation.json)):

| Experiment | Model ID | Completed / Scope | Checkpoint / State Path | Quota Limit Hit | Remaining Reset Window (Last Observed) |
|---|---|---|---|---|---|
| **Primary Model Comparison** | `gemini-3.8-flash` | **`35 / 35` Complete** (`EVAL-CMP-CEA1C62F`, `INC001`–`INC100`) | [val_extraction_v3_c0817d34bd7c_gemini-3.8-flash_gemini.json](../results/evaluation/checkpoints/val_extraction_v3_c0817d34bd7c_gemini-3.8-flash_gemini.json) | Completed cleanly (after prior `503`/`20 RPD` stops at `32/35`) | N/A |
| **Alternative Flash Comparison** | `gemini-3.5-flash` | **`35 / 35` Complete** (`EVAL-ALTCMP-7CB23A3B`, `0` failed) | [val_extraction_v3_c0817d34bd7c_gemini-3.5-flash_gemini.json](../results/evaluation/checkpoints/val_extraction_v3_c0817d34bd7c_gemini-3.5-flash_gemini.json) | Completed cleanly | N/A |
| **Isolated Productivity Timed Run** | `gemini-3.5-flash-lite` | **`10 / 10` Complete** (`Seg 1` 8 inc + `Seg 2` `INC048`/`INC050`) | `experiments/productivity/isolated_ai_run/productivity_pilot.db` *(excluded from Git/archives; results exported in [automated_non_ai_vs_ai_comparison.json](../experiments/productivity/automated_non_ai_vs_ai_comparison.json))* | Completed cleanly | N/A |

> **Rule:** Never probe exhausted quotas repeatedly, never substitute models silently, and never repeat already-checkpointed cases.

---

## 2. Completion Status Across All Checkpointed Experiments

1. **Primary Validation (`gemini-3.5-flash-lite`, `35/35` Official — `EVAL-VAL-F03B12E3`):** Complete (`60.0%` post-guardrail strict, `57.14%` raw AI strict, `1,696.28 ms` mean latency). Preserved unchanged.
2. **Alternative Model Comparison (`gemini-3.5-flash`: COMPLETED `35/35`):**
   - Finished all `35/35` cases cleanly (`EVAL-ALTCMP-7CB23A3B`: `62.86%` vs `60.0%` strict, `60.0%` vs `57.14%` raw AI strict, `0` vs `1` unsupported claims, `9,189.94 ms` vs `1,696.28 ms` mean latency). Do **not** rerun.
3. **Primary Higher-Capability Comparison (`gemini-3.8-flash`: COMPLETED `35/35`):**
   - Resumed on Dec 13 cleanly from the `32/35` checkpoint (`INC076`, `INC090`, `INC100` all scored `Correct`), finishing **`35/35` (`EVAL-CMP-CEA1C62F`: `62.86%` vs `60.0%` post-guardrail; `62.86%` vs `57.14%` raw AI; `0` vs `1` unsupported claims; `47,791.6 ms` vs `1,696.28 ms` mean latency)**. Do **not** rerun.
4. **Isolated Productivity (`10/10` Complete):**
   - Already completed cleanly across Segment 1 (`93.28s` active + `4.4342s` quota stop = `97.71s`) and Segment 2 (`41.23s` active on `INC048` & `INC050`), combined **`134.51s` active** (`138.94s` wall incl. Seg-1 quota stop), plus case-by-case quality breakdown (`07_case_by_case_quality_rubric_breakdown.md`). Only human supervisor review stopwatch timing & provisional rubric sign-off remain human-dependent.

---

## 3. Reasoning-Model Substitution Assessment (Case Study Disclosure)
Case Study #132 (Variant B) asks to compare a **fast AI model** against a **reasoning-oriented AI model**:
- `gemini-2.5-pro` (`thinking=True`, Pro tier) returned **`404 NOT_FOUND`** on the project's Free-Tier API key (`unavailable to new users`).
- `gemini-3.8-flash` (configured comparison tier) reports `thinking=True` in provider `models.list()` metadata and emitted default dynamic thinking tokens during live probes (`~47.79 s` mean latency vs `1.70 s` for Flash-Lite), completing **`35/35` matched cases** (`EVAL-CMP-CEA1C62F`: `62.86%` vs `60.0%` post-guardrail; **`62.86%` vs `57.14%` raw AI**; `0` vs `1` unsupported) across multi-day `20 RPD` checkpoint resumes after prior `503`/`429` stops at `32/35`.
- `gemini-3.5-flash` (also `thinking=True` metadata) completed **`35/35`** matched cases cleanly (`9.19s` vs `1.70s`, `62.86%` vs `60.0%` strict). However, **neither `gemini-3.8-flash` nor `gemini-3.5-flash` is documented by Google as a dedicated Pro or standalone reasoning SKU**, so this scope boundary vs. the original reasoning-oriented requirement remains explicitly disclosed.
