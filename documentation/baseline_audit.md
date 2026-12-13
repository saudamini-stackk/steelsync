# SteelSync — Baseline Classification & Evaluation Leakage Audit

## 1. Baseline Validation Improvement (65.71% → 77.14%)
Two deterministic Non-AI baseline runs are preserved in `results/`:
- **Pre-Fix Baseline (`validation_audit_extraction_v3_deterministic_non_ai.json`):** `23 Correct`, `12 Partly Correct`, `0 Wrong`, `0 Unverifiable` (**65.71% strict accuracy**).
- **Post-Fix Baseline (`validation_audit_deterministic_non_ai_rules_deterministic_non_ai.json`):** `27 Correct`, `8 Partly Correct`, `0 Wrong`, `0 Unverifiable` (**77.14% strict accuracy**).
- **Important Distinction:** This improvement resulted strictly from fixing phrase-ordering collisions in deterministic Python rules (`backend/app/llm_client.py`) and is **not** an AI prompt engineering experiment.

### Ground-Truth Cases Whose Classification Changed (`4` cases)
1. **`INC030` (`Partly Correct → Correct`):** `Missing machine guard` → `Exposed electrical cable (Electrical hazard)`. Previously collided on `"shield"` inside `"unshielded temporary extension cord"`.
2. **`INC039` (`Partly Correct → Correct`):** `Missing machine guard` → `Hot slag splash (Thermal / molten splash hazard)`. Previously collided on `"shield"` inside `"behind the heat shield"`.
3. **`INC046` (`Partly Correct → Correct`):** `Missing machine guard` → `Abnormal clicking (Ambiguous / unconfirmed hazard)`. Previously collided on `"guard"` inside `"a guard heard an abnormal clicking sound"`.
4. **`INC067` (`Partly Correct → Correct`):** `Missing machine guard` → `Hot slag splash (Thermal / molten splash hazard)`. Previously collided on `"shield"` inside `"behind the heat shield"`.

### Remaining 8 `Partly Correct` Cases (Ground Truth Preserved Untouched)
`INC022`, `INC025`, `INC031`, `INC035`, `INC040`, `INC042`, `INC043`, `INC044` — all 8 match on hazard category, shift, injury, and evidence, differing solely on `who` because the synthetic note generator omitted or generalized the role in prose while writing its template role into `expected.who`. Ground truth was **not** modified.

### 110-Record Dataset Reconciliation
- **Original synthetic notes & IDs (`INC001`–`INC110`):** Unchanged (`110` records).
- **Pre-fix 110-record limitation:** Record-level pre-fix outputs for the 75 non-ground-truth incidents were overwritten in SQLite during reprocessing; however, the 110-record shifts (`Missing machine guard` 20→11, `Hot slag splash` 3→10, `Exposed electrical cable` 10→11, `Ambiguous` 6→13) reflect the exact same `"guard"`/`"shield"` precedence fix.
- **Current SQLite totals:** `97` reported hazards + `13` ambiguous observations = `110` processed records.

---

## 2. Prompt-Example & Evaluation Data Leakage Audit
An audit of `prompts/*/*.json` against `data/ground_truth.json` identified prior overlap (`INC001`, `INC002` text duplicate, `INC004`, `INC009`). All prompt few-shot examples and sample I/O have been replaced with independent synthetic development examples (`DEV_EX_01`, `DEV_EX_AMB_01`, `DEV_EX_CLS_01`, `DEV_EX_CNT_01/02`) while retaining the exact single-variable V1 → V2 → V3 structure and preserving all 35 ground-truth cases untouched.
