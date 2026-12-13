# SteelSync — Six-Block Prompt Library & Contract Reference

Every prompt in [prompts/](../prompts) explicitly implements all **six required prompt engineering building blocks** (**Role**, **Context**, **Task**, **Constraints**, **Examples**, **Format**), plus **negative constraints**, **reusable `[PLACEHOLDER]` inputs**, **strict JSON output formats**, **version numbers**, and **immutable version history**.

## Prompt Inventory

| Prompt ID | Pipeline Stage | Active Revision | File Path | Single-Variable / Functional Role |
|---|---|---|---|---|
| `extraction_v1` | Stage 2a (Baseline) | `1.0.3` | [extraction_v1.json](../prompts/extraction/extraction_v1.json) | Initial 6-block baseline extraction prompt (`DEV_EX_01` clear example) |
| `extraction_v2` | Stage 2a (Iter 1) | `2.0.3` | [extraction_v2.json](../prompts/extraction/extraction_v2.json) | **Constraints-only change** over V1: strengthened negative constraints against inferring missing metadata/injuries/root causes |
| `extraction_v3` | Stage 2a (Iter 2) | `3.0.3` | [extraction_v3.json](../prompts/extraction/extraction_v3.json) | **Examples-only change** over V2: retains V2 constraints identically; adds ambiguous observation example (`DEV_EX_AMB_01`) |
| `classification_v1` | Stage 2b | `1.0.2` | [classification_v1.json](../prompts/classification/classification_v1.json) | Normalises raw hazard wording into canonical plant taxonomy without forcing unconfirmed cues into confirmed hazards |
| `counting_v1` | Stage 3 | `1.0.1` | [counting_v1.json](../prompts/counting/counting_v1.json) | Aggregates hazard frequencies across shifts (`Morning`, `Evening`, `Night`, `Unknown`) prior to mandatory Python/Pandas arithmetic verification |
| `report_generation_v1` | Stage 4 | `1.0.2` | [report_generation_v1.json](../prompts/report_generation/report_generation_v1.json) | Converts extracted JSON + source note into atomic safety statements queued for mandatory supervisor verification |

## Interface Schemas (`schemas/`)
- Stage 1: [stage1_input_validation.schema.json](../schemas/stage1_input_validation.schema.json)
- Stage 2: [stage2_extraction.schema.json](../schemas/stage2_extraction.schema.json) *(paired with deterministic taxonomy normalization guardrails for Stage 2b classification)*
- Stage 3: [stage3_counting_verification.schema.json](../schemas/stage3_counting_verification.schema.json)
- Stage 4: [stage4_report.schema.json](../schemas/stage4_report.schema.json)

## Prompt Data-Leakage Control
All few-shot examples (`DEV_EX_*`) were authored independently and verified via automated regression testing (`test_zero_prompt_ground_truth_leakage`) to have zero overlap with [ground_truth.json](../data/ground_truth.json) (`35` cases) or [synthetic_incidents.csv](../data/synthetic_incidents.csv) (`110` records).
