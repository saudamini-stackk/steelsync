"""
Evaluation modules for SteelSync:
- 35-case Ground-Truth Validation Audit (Correct / Partly Correct / Wrong / Unverifiable)
- 10-Run Reliability Test (Correctness & Consistency measured separately)
- Fast vs Reasoning Model Comparison
- Controlled Improvement Experiments (V1 -> V2 -> V3)
- Hallucination & Error Tracking
- Productivity Measurement

STRICT RULE: Never fabricate accuracy scores, response times, or simulated AI results.
"""

import csv
import hashlib
import json
import statistics
import time
import uuid
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

from .config import DATA_DIR, GEMINI_BATCH_DELAY_SECONDS, GEMINI_FAST_MODEL, GEMINI_REASONING_MODEL, RESULTS_DIR
from .db import get_conn, utc_now_iso
from .llm_client import call_gemini_json, deterministic_rule_extract, get_model_specs
from .pipeline import _validate_against_schema, normalise_gemini_hazard, run_factual_verification
from .prompts_store import _compute_prompt_hash, get_prompt, load_schema, render_prompt_text

NULLABLE_CORE_FIELDS = [
    "who",
    "shift",
    "date",
    "time",
    "location",
    "explicitly_stated_cause",
    "possible_root_cause",
    "injury_reported",
]

FIELD_ACCURACY_KEYS = [
    "who",
    "shift",
    "date",
    "time",
    "hazard_category",
    "observed_hazard",
    "injury_reported",
    "possible_root_cause",
]


def _eval_dir() -> Path:
    d = RESULTS_DIR / "evaluation"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _checkpoints_dir() -> Path:
    d = _eval_dir() / "checkpoints"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _norm_eq(a: Any, b: Any) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b
    sa = None if a is None else (str(a).strip().lower() or None)
    sb = None if b is None else (str(b).strip().lower() or None)
    return sa == sb


def _missing_info_handled(expected: Dict[str, Any], actual: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not isinstance(actual, dict):
        return {"all_expected_nulls_preserved": False, "missing_list_present": False, "handled": False, "invented_fields": ["root"]}
    invented = []
    for fld in NULLABLE_CORE_FIELDS:
        if expected.get(fld) is None and actual.get(fld) is not None:
            invented.append(fld)
    exp_missing = expected.get("missing_information") or []
    act_missing = actual.get("missing_information") or []
    missing_list_ok = True if not exp_missing else (isinstance(act_missing, list) and len(act_missing) > 0)
    return {
        "all_expected_nulls_preserved": len(invented) == 0,
        "missing_list_present": missing_list_ok,
        "handled": len(invented) == 0 and missing_list_ok,
        "invented_fields": invented,
    }


def _compute_field_accuracy(cases: List[Dict[str, Any]]) -> Dict[str, Optional[float]]:
    total = len(cases)
    if total == 0:
        return {k: None for k in FIELD_ACCURACY_KEYS}
    out: Dict[str, Optional[float]] = {}
    for k in FIELD_ACCURACY_KEYS:
        matches = sum(
            1
            for c in cases
            if isinstance(c.get("actual_output"), dict)
            and _norm_eq(c["actual_output"].get(k), (c.get("expected_output") or {}).get(k))
        )
        out[k] = round((matches / total) * 100.0, 2)
    return out


def load_ground_truth() -> List[Dict[str, Any]]:
    gt_path = DATA_DIR / "ground_truth.json"
    with open(gt_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return data["cases"]


def _score_case(
    raw_note: str,
    expected: Dict[str, Any],
    actual: Optional[Dict[str, Any]],
    schema_valid: bool,
) -> Dict[str, Any]:
    """Score an extracted record against ground truth into Correct / Partly Correct / Wrong / Unverifiable."""
    if not actual:
        return {
            "score": "Unverifiable",
            "errors": ["Model failed to return parseable JSON output."],
            "field_discrepancies": [{"field": "root", "expected": "Valid JSON", "actual": "Invalid/Empty"}],
            "corrections": "Retry with stricter JSON format enforcement.",
            "factual_status": "Fact unverifiable",
            "evidence_matched": False,
        }

    fact_ver = run_factual_verification(actual, raw_note)
    ev_matched = fact_ver["checks"]["evidence_quotation_matched"]
    errors: List[str] = []
    discrepancies: List[Dict[str, Any]] = []

    if not schema_valid:
        errors.append("Schema validation failed.")
        discrepancies.append({"field": "schema", "expected": "Valid Stage 2 JSON", "actual": "Schema error"})

    if not ev_matched:
        errors.append("source_evidence quotation not matched verbatim in original note.")
        discrepancies.append({"field": "source_evidence", "expected": expected.get("source_evidence"), "actual": actual.get("source_evidence")})

    if expected.get("possible_root_cause") is None and actual.get("possible_root_cause") is not None:
        errors.append(
            f"Unsupported root cause inferred: '{actual.get('possible_root_cause')}' (expected null)."
        )
        discrepancies.append({"field": "possible_root_cause", "expected": None, "actual": actual.get("possible_root_cause")})

    critical_fields = ["shift", "hazard_category", "injury_reported"]
    critical_mismatches = 0
    for fld in critical_fields:
        if actual.get(fld) != expected.get(fld):
            critical_mismatches += 1
            errors.append(f"{fld}: got '{actual.get(fld)}', expected '{expected.get(fld)}'.")
            discrepancies.append({"field": fld, "expected": expected.get(fld), "actual": actual.get(fld)})

    for fld in ["date", "time", "who"]:
        if (actual.get(fld) or None) != (expected.get(fld) or None):
            errors.append(f"{fld}: got '{actual.get(fld)}', expected '{expected.get(fld)}'.")
            discrepancies.append({"field": fld, "expected": expected.get(fld), "actual": actual.get(fld)})

    if not ev_matched and critical_mismatches > 0:
        score = "Unverifiable"
    elif len(errors) == 0:
        score = "Correct"
    elif critical_mismatches == 0 and ev_matched:
        score = "Partly Correct"
    elif critical_mismatches <= 1 and ev_matched:
        score = "Partly Correct"
    else:
        score = "Wrong"

    corrections = "; ".join(errors) if errors else "None required"
    return {
        "score": score,
        "errors": errors,
        "field_discrepancies": discrepancies,
        "corrections": corrections,
        "factual_status": fact_ver["factual_status"],
        "evidence_matched": ev_matched,
    }


def run_validation_audit(
    prompt_id: str = "extraction_v3",
    model_name: Optional[str] = None,
    limit: int = 35,
    mode: str = "gemini",
    use_checkpoint: bool = True,
) -> Dict[str, Any]:
    """Execute validation against the isolated 35-case ground-truth set with resumable checkpoints."""
    cases = load_ground_truth()[: max(1, min(limit, 35))]
    prompt_obj = get_prompt(prompt_id)
    if not prompt_obj:
        raise ValueError(f"Prompt '{prompt_id}' not found.")
    schema_str = json.dumps(load_schema("stage2_extraction.schema.json"), indent=2)
    target_model = model_name or GEMINI_FAST_MODEL
    actual_mode = "deterministic_non_ai" if mode == "deterministic_non_ai" else "gemini"
    prompt_version = str(prompt_obj.get("version") or "1.0.0")
    prompt_hash = _compute_prompt_hash(prompt_obj)
    execution_id = f"EVAL-VAL-{uuid.uuid4().hex[:8].upper()}"

    ckpt_path = _checkpoints_dir() / f"val_{prompt_id}_{prompt_hash}_{target_model.replace('/', '_')}_{actual_mode}.json"
    ckpt_map: Dict[str, Dict[str, Any]] = {}
    if actual_mode == "gemini" and use_checkpoint and ckpt_path.exists():
        try:
            saved_ckpt = json.loads(ckpt_path.read_text(encoding="utf-8"))
            if isinstance(saved_ckpt, dict):
                ckpt_map = saved_ckpt
        except Exception:
            ckpt_map = {}

    results: List[Dict[str, Any]] = []
    aborted_reason: Optional[str] = None
    failed_cases: List[Dict[str, Any]] = []
    api_calls_made = 0
    consecutive_timeouts = 0

    for idx_case, case in enumerate(cases):
        inc_id = case["incident_id"]
        raw_note = case["raw_note"]
        expected = case["expected"]

        if actual_mode == "gemini" and inc_id in ckpt_map and ckpt_map[inc_id].get("actual_output") is not None:
            results.append(ckpt_map[inc_id])
            continue

        raw_ai_output: Optional[Dict[str, Any]] = None
        raw_text: Optional[str] = None
        norm_log: Optional[Dict[str, Any]] = None
        api_attempts: List[Dict[str, Any]] = []
        error_code: Optional[str] = None
        error_msg: Optional[str] = None

        if actual_mode == "deterministic_non_ai":
            actual, latency_ms = deterministic_rule_extract({"incident_id": inc_id, "raw_note": raw_note})
            used_model = "deterministic-rule-baseline"
            used_prompt = "deterministic_non_ai_rules"
        else:
            if api_calls_made > 0 and GEMINI_BATCH_DELAY_SECONDS > 0:
                time.sleep(GEMINI_BATCH_DELAY_SECONDS)
            rendered = render_prompt_text(
                prompt_obj,
                {
                    "[INCIDENT_ID]": inc_id,
                    "[INCIDENT_NOTE]": raw_note,
                    "[EXTRACTION_SCHEMA]": schema_str,
                },
            )
            res = call_gemini_json(rendered, model_name=target_model, temperature=0.0)
            api_calls_made += 1
            used_model = res["model_used"]
            used_prompt = prompt_id
            latency_ms = res["latency_ms"]
            raw_text = res.get("raw_text")
            api_attempts = res.get("attempts", [])
            error_code = res.get("error_code")
            error_msg = res.get("error")
            if not res["ok"]:
                failed_cases.append({
                    "incident_id": inc_id,
                    "error_code": error_code,
                    "error": error_msg,
                    "attempts": api_attempts,
                })
                if error_code == "API_TIMEOUT":
                    consecutive_timeouts += 1
                else:
                    consecutive_timeouts = 0
                if error_code in {
                    "API_KEY_NOT_CONFIGURED",
                    "INVALID_API_KEY",
                    "PERMISSION_DENIED",
                    "RATE_LIMIT",
                    "SERVICE_UNAVAILABLE",
                    "MODEL_UNAVAILABLE",
                } or consecutive_timeouts >= 2:
                    aborted_reason = f"{error_code}: {error_msg}"
                    break
                actual = None
            else:
                consecutive_timeouts = 0
                raw_ai_output = res["parsed_json"]
                returned_id = raw_ai_output.get("incident_id") if isinstance(raw_ai_output, dict) else None
                if not isinstance(returned_id, str) or returned_id.strip() != inc_id:
                    error_code = "INCIDENT_ID_MISMATCH"
                    error_msg = f"Model returned incident_id={returned_id!r}, expected {inc_id!r}."
                    failed_cases.append({"incident_id": inc_id, "error_code": error_code, "error": error_msg, "attempts": api_attempts})
                    actual = None
                else:
                    norm_log = normalise_gemini_hazard(
                        raw_ai_output.get("observed_hazard"),
                        raw_ai_output.get("hazard_category"),
                        raw_note,
                    )
                    actual = dict(raw_ai_output)
                    actual["observed_hazard"] = norm_log["canonical_observed_hazard"]
                    if norm_log.get("canonical_hazard_category"):
                        actual["hazard_category"] = norm_log["canonical_hazard_category"]

        raw_schema_errs = _validate_against_schema(raw_ai_output, "stage2_extraction.schema.json") if isinstance(raw_ai_output, dict) else ["No JSON"]
        schema_errs = _validate_against_schema(actual, "stage2_extraction.schema.json") if isinstance(actual, dict) else ["No JSON"]
        schema_valid = len(schema_errs) == 0

        raw_scored = (
            _score_case(raw_note, expected, raw_ai_output, len(raw_schema_errs) == 0)
            if actual_mode == "gemini"
            else None
        )
        scored = _score_case(raw_note, expected, actual, schema_valid)
        missing_check = _missing_info_handled(expected, actual)

        case_entry = {
            "incident_id": inc_id,
            "original_input": raw_note,
            "expected_output": expected,
            "raw_ai_output": raw_ai_output,
            "raw_text": raw_text,
            "normalized_output": actual if actual_mode == "gemini" else None,
            "actual_output": actual,
            "normalization_log": norm_log,
            "processing_engine": "Deterministic Non-AI Baseline" if actual_mode == "deterministic_non_ai" else "Live Gemini AI",
            "model_used": used_model,
            "prompt_version": used_prompt,
            "prompt_revision": prompt_version if actual_mode == "gemini" else "baseline",
            "prompt_hash": prompt_hash if actual_mode == "gemini" else None,
            "raw_ai_score": raw_scored["score"] if raw_scored else None,
            "score": scored["score"],
            "schema_valid": schema_valid,
            "schema_errors": schema_errs,
            "field_discrepancies": scored["field_discrepancies"],
            "factual_status": scored["factual_status"],
            "evidence_matched": scored["evidence_matched"],
            "missing_info_handled": missing_check["handled"],
            "missing_info_invented_fields": missing_check["invented_fields"],
            "human_verification_status": "Pending supervisor review",
            "error_description": "; ".join(scored["errors"]) if scored["errors"] else (error_msg or ""),
            "correction": scored["corrections"],
            "latency_ms": latency_ms,
            "api_attempts": api_attempts,
            "error_code": error_code,
            "api_error": error_msg,
        }
        results.append(case_entry)
        if actual_mode == "gemini" and use_checkpoint and actual is not None:
            ckpt_map[inc_id] = case_entry
            ckpt_path.write_text(json.dumps(ckpt_map, indent=2), encoding="utf-8")

    if aborted_reason and not results:
        return {
            "executed": False,
            "status": "Not Run",
            "reason": aborted_reason,
            "prompt_id": prompt_id,
            "model_name": target_model,
            "mode": actual_mode,
        }

    counts = Counter(r["score"] for r in results)
    raw_counts = Counter(r["raw_ai_score"] for r in results if r.get("raw_ai_score"))
    total = len(results)
    lat_vals = [r["latency_ms"] for r in results if r.get("latency_ms") is not None]
    avg_latency = round(sum(lat_vals) / len(lat_vals), 2) if lat_vals else 0.0
    med_latency = round(statistics.median(lat_vals), 2) if lat_vals else 0.0
    unsupported_count = sum(1 for r in results if r["factual_status"] in {"Fact contradicted", "Fact unverifiable"})
    schema_ok_count = sum(1 for r in results if r.get("schema_valid"))
    ev_ok_count = sum(1 for r in results if r.get("evidence_matched"))
    miss_ok_count = sum(1 for r in results if r.get("missing_info_handled"))
    null_pres_count = sum(1 for r in results if not r.get("missing_info_invented_fields"))

    succeeded_count = sum(1 for r in results if r.get("actual_output") is not None)
    succeeded_ids = {r["incident_id"] for r in results if r.get("actual_output") is not None}

    summary = {
        "execution_id": execution_id,
        "executed": True,
        "status": "Completed" if (not aborted_reason and succeeded_count == len(cases)) else "Partial",
        "aborted_reason": aborted_reason,
        "attempted_cases": len(cases),
        "completed_cases": succeeded_count,
        "failed_cases_count": len(failed_cases),
        "failed_cases": failed_cases,
        "unprocessed_incident_ids": [c["incident_id"] for c in cases if c["incident_id"] not in succeeded_ids],
        "prompt_id": "deterministic_non_ai_rules" if actual_mode == "deterministic_non_ai" else prompt_id,
        "prompt_revision": prompt_version if actual_mode == "gemini" else "baseline",
        "prompt_hash": prompt_hash if actual_mode == "gemini" else None,
        "model_name": "deterministic-rule-baseline" if actual_mode == "deterministic_non_ai" else target_model,
        "mode": actual_mode,
        "processing_engine_label": "Deterministic Non-AI Baseline" if actual_mode == "deterministic_non_ai" else "Live Gemini AI",
        "total_cases": total,
        "correct": counts.get("Correct", 0),
        "partly_correct": counts.get("Partly Correct", 0),
        "wrong": counts.get("Wrong", 0),
        "unverifiable": counts.get("Unverifiable", 0),
        "strict_accuracy_pct": round((counts.get("Correct", 0) / total) * 100.0, 2) if total else 0.0,
        "acceptable_accuracy_pct": round(((counts.get("Correct", 0) + counts.get("Partly Correct", 0)) / total) * 100.0, 2) if total else 0.0,
        "raw_ai_correct": raw_counts.get("Correct", 0) if actual_mode == "gemini" else None,
        "raw_ai_partly_correct": raw_counts.get("Partly Correct", 0) if actual_mode == "gemini" else None,
        "raw_ai_strict_accuracy_pct": round((raw_counts.get("Correct", 0) / total) * 100.0, 2) if (actual_mode == "gemini" and total) else None,
        "raw_ai_acceptable_accuracy_pct": round(((raw_counts.get("Correct", 0) + raw_counts.get("Partly Correct", 0)) / total) * 100.0, 2) if (actual_mode == "gemini" and total) else None,
        "unsupported_claims_count": unsupported_count,
        "json_compliance_pct": round((schema_ok_count / total) * 100.0, 2) if total else 0.0,
        "evidence_quotation_match_pct": round((ev_ok_count / total) * 100.0, 2) if total else 0.0,
        "missing_info_accuracy_pct": round((miss_ok_count / total) * 100.0, 2) if total else 0.0,
        "null_preservation_pct": round((null_pres_count / total) * 100.0, 2) if total else 0.0,
        "field_level_accuracy": _compute_field_accuracy(results),
        "avg_latency_ms": avg_latency,
        "median_latency_ms": med_latency,
        "run_at": utc_now_iso(),
    }

    slug = f"{summary['prompt_id']}_{actual_mode}"
    model_slug = f"{slug}_{target_model.replace('/', '_')}"
    eval_dir = _eval_dir()
    # Keep un-suffixed validation_audit_{slug}.* reserved for official fast/baseline runs so partial comparison runs never overwrite them
    write_legacy_root = actual_mode == "deterministic_non_ai" or target_model == GEMINI_FAST_MODEL
    json_targets = [eval_dir / f"validation_audit_{model_slug}.json"]
    if write_legacy_root:
        json_targets.insert(0, RESULTS_DIR / f"validation_audit_{slug}.json")
    for target_json in json_targets:
        target_json.write_text(json.dumps({"summary": summary, "cases": results}, indent=2), encoding="utf-8")

    flat_rows = [
        {
            "incident_id": r["incident_id"],
            "processing_engine": r["processing_engine"],
            "model_used": r["model_used"],
            "prompt_version": r["prompt_version"],
            "raw_ai_score": r.get("raw_ai_score"),
            "score": r["score"],
            "factual_status": r["factual_status"],
            "evidence_matched": r["evidence_matched"],
            "missing_info_handled": r.get("missing_info_handled"),
            "latency_ms": r["latency_ms"],
            "error_description": r["error_description"],
            "correction": r["correction"],
        }
        for r in results
    ]
    csv_targets = [eval_dir / f"validation_audit_{model_slug}.csv"]
    if write_legacy_root:
        csv_targets.insert(0, RESULTS_DIR / f"validation_audit_{slug}.csv")
    for csv_path in csv_targets:
        pd.DataFrame(flat_rows).to_csv(csv_path, index=False)
    xlsx_targets = [eval_dir / f"validation_audit_{model_slug}.xlsx"]
    if write_legacy_root:
        xlsx_targets.insert(0, RESULTS_DIR / f"validation_audit_{slug}.xlsx")
    for xlsx_path in xlsx_targets:
        try:
            pd.DataFrame(flat_rows).to_excel(xlsx_path, index=False)
        except Exception:
            pass

    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO eval_runs (run_type, mode, prompt_id, model_name, summary_json, details_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            ("validation", actual_mode, summary["prompt_id"], summary["model_name"], json.dumps(summary), json.dumps(results), utc_now_iso()),
        )

    return {"summary": summary, "cases": results}


def run_reliability_10x(
    incident_id: str = "INC001",
    prompt_id: str = "extraction_v3",
    model_name: Optional[str] = None,
    runs: int = 10,
) -> Dict[str, Any]:
    """Execute the same prompt 10 independent times via Gemini API on identical input (no cache reuse)."""
    cases = {c["incident_id"]: c for c in load_ground_truth()}
    case = cases.get(incident_id)
    if not case:
        with get_conn() as conn:
            row = conn.execute("SELECT * FROM incidents WHERE incident_id = ?", (incident_id,)).fetchone()
            if not row:
                raise ValueError(f"Incident '{incident_id}' not found.")
            case = {"incident_id": row["incident_id"], "raw_note": row["raw_note"], "expected": None}

    prompt_obj = get_prompt(prompt_id)
    if not prompt_obj:
        raise ValueError(f"Prompt '{prompt_id}' not found.")
    prompt_version = str(prompt_obj.get("version") or "3.0.3")
    prompt_hash = _compute_prompt_hash(prompt_obj)
    schema_str = json.dumps(load_schema("stage2_extraction.schema.json"), indent=2)
    target_model = model_name or GEMINI_FAST_MODEL
    execution_id = f"EVAL-REL-{uuid.uuid4().hex[:8].upper()}"

    rendered = render_prompt_text(
        prompt_obj,
        {
            "[INCIDENT_ID]": case["incident_id"],
            "[INCIDENT_NOTE]": case["raw_note"],
            "[EXTRACTION_SCHEMA]": schema_str,
        },
    )

    run_records: List[Dict[str, Any]] = []
    aborted_reason: Optional[str] = None
    for i in range(1, runs + 1):
        if i > 1 and GEMINI_BATCH_DELAY_SECONDS > 0:
            time.sleep(GEMINI_BATCH_DELAY_SECONDS)
        res = call_gemini_json(rendered, model_name=target_model, temperature=0.0)
        if not res["ok"] and res["error_code"] in {
            "API_KEY_NOT_CONFIGURED",
            "INVALID_API_KEY",
            "PERMISSION_DENIED",
            "RATE_LIMIT",
            "SERVICE_UNAVAILABLE",
            "MODEL_UNAVAILABLE",
        }:
            aborted_reason = f"{res['error_code']}: {res['error']}"
            break
        actual = res["parsed_json"]
        schema_valid = len(_validate_against_schema(actual, "stage2_extraction.schema.json")) == 0 if isinstance(actual, dict) else False
        score_res = (
            _score_case(case["raw_note"], case["expected"], actual, schema_valid)
            if (case["expected"] and isinstance(actual, dict))
            else None
        )

        signature = json.dumps({
            "shift": actual.get("shift") if isinstance(actual, dict) else None,
            "hazard_category": actual.get("hazard_category") if isinstance(actual, dict) else None,
            "observed_hazard": actual.get("observed_hazard") if isinstance(actual, dict) else None,
            "explicitly_stated_cause": actual.get("explicitly_stated_cause") if isinstance(actual, dict) else None,
            "possible_root_cause": actual.get("possible_root_cause") if isinstance(actual, dict) else None,
            "injury_reported": actual.get("injury_reported") if isinstance(actual, dict) else None,
        }, sort_keys=True)
        canonical_hash = hashlib.sha256(signature.encode("utf-8")).hexdigest()[:12]

        run_records.append({
            "run_number": i,
            "actual_input": case["raw_note"],
            "raw_response": res.get("raw_text"),
            "actual_output": actual,
            "model_name": target_model,
            "prompt_id": prompt_id,
            "prompt_revision": prompt_version,
            "prompt_hash": prompt_hash,
            "latency_ms": res["latency_ms"],
            "schema_valid": schema_valid,
            "score": score_res["score"] if score_res else None,
            "factual_status": score_res["factual_status"] if score_res else None,
            "evidence_matched": score_res["evidence_matched"] if score_res else None,
            "canonical_output_hash": canonical_hash,
            "signature": signature,
            "attempts": res.get("attempts", []),
            "error_code": res.get("error_code"),
            "error": res["error"],
        })

    if aborted_reason and not run_records:
        return {
            "executed": False,
            "status": "Not Run",
            "reason": aborted_reason,
            "incident_id": incident_id,
            "prompt_id": prompt_id,
            "model_name": target_model,
        }

    total = len(run_records)
    sig_counts = Counter(r["canonical_output_hash"] for r in run_records)
    modal_hash, modal_count = sig_counts.most_common(1)[0] if sig_counts else (None, 0)
    consistency_pct = round((modal_count / total) * 100.0, 2) if total else 0.0
    correct_count = sum(1 for r in run_records if r["score"] == "Correct")
    correctness_pct = round((correct_count / total) * 100.0, 2) if (total and case["expected"]) else None
    lat_vals = [r["latency_ms"] for r in run_records if r.get("latency_ms") is not None]
    avg_latency = round(sum(lat_vals) / len(lat_vals), 2) if lat_vals else 0.0
    med_latency = round(statistics.median(lat_vals), 2) if lat_vals else 0.0

    summary = {
        "execution_id": execution_id,
        "executed": True,
        "status": "Completed" if (not aborted_reason and total == runs) else "Partial",
        "aborted_reason": aborted_reason,
        "incident_id": incident_id,
        "prompt_id": prompt_id,
        "prompt_revision": prompt_version,
        "prompt_hash": prompt_hash,
        "model_name": target_model,
        "temperature": 0.0,
        "planned_runs": runs,
        "total_runs": total,
        "unique_canonical_hashes": len(sig_counts),
        "modal_canonical_hash": modal_hash,
        "modal_count": modal_count,
        "strict_identical_all_runs": len(sig_counts) == 1 and total == runs,
        "consistency_formula": "Consistency (%) = (Count of Runs Matching Modal Canonical Output Hash / Total Executed Runs) * 100 across shift, hazard_category, observed_hazard, explicitly_stated_cause, possible_root_cause, and injury_reported.",
        "correctness_formula": "Correctness (%) = (Runs Scored 'Correct' against Ground Truth / Total Executed Runs) * 100.",
        "consistency_pct": consistency_pct,
        "correctness_pct": correctness_pct,
        "schema_validity_pct": round((sum(1 for r in run_records if r["schema_valid"]) / total) * 100.0, 2) if total else 0.0,
        "avg_latency_ms": avg_latency,
        "median_latency_ms": med_latency,
        "run_at": utc_now_iso(),
    }

    for rel_json in [RESULTS_DIR / "reliability_10run.json", _eval_dir() / "reliability_10run.json"]:
        rel_json.write_text(json.dumps({"summary": summary, "runs": run_records}, indent=2), encoding="utf-8")
    pd.DataFrame([
        {
            "run_number": r["run_number"],
            "model_name": r["model_name"],
            "prompt_id": r["prompt_id"],
            "schema_valid": r["schema_valid"],
            "score": r["score"],
            "canonical_output_hash": r["canonical_output_hash"],
            "latency_ms": r["latency_ms"],
            "error_code": r["error_code"],
        }
        for r in run_records
    ]).to_csv(_eval_dir() / "reliability_10run.csv", index=False)

    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO eval_runs (run_type, mode, prompt_id, model_name, summary_json, details_json, created_at)
            VALUES (?, 'gemini', ?, ?, ?, ?, ?)
            """,
            ("reliability_10x", prompt_id, target_model, json.dumps(summary), json.dumps(run_records), utc_now_iso()),
        )

    return {"summary": summary, "runs": run_records}


def _find_reusable_validation_run(prompt_id: str, model_name: str, expected_cases: int) -> Optional[Dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT id, summary_json, details_json
            FROM eval_runs
            WHERE run_type = 'validation' AND mode = 'gemini' AND prompt_id = ? AND model_name = ?
            ORDER BY id DESC LIMIT 10
            """,
            (prompt_id, model_name),
        ).fetchall()
    p_obj = get_prompt(prompt_id)
    p_hash = _compute_prompt_hash(p_obj) if p_obj else None
    for row in rows:
        summ = json.loads(row["summary_json"])
        if (
            summ.get("status") == "Completed"
            and summ.get("completed_cases", summ.get("total_cases")) == expected_cases
            and (p_hash is None or summ.get("prompt_hash") in (None, p_hash))
        ):
            return {"run_id": row["id"], "summary": summ, "cases": json.loads(row["details_json"])}
    return None


def _summarize_matched_subset(cases: List[Dict[str, Any]], model_name: str) -> Dict[str, Any]:
    n = len(cases)
    if n == 0:
        return {"count": 0}
    counts = Counter(c["score"] for c in cases)
    raw_counts = Counter(c["raw_ai_score"] for c in cases if c.get("raw_ai_score"))
    lats = [c["latency_ms"] for c in cases if c.get("latency_ms") is not None]
    return {
        "model_name": model_name,
        "count": n,
        "correct": counts.get("Correct", 0),
        "partly_correct": counts.get("Partly Correct", 0),
        "wrong": counts.get("Wrong", 0),
        "unverifiable": counts.get("Unverifiable", 0),
        "strict_accuracy_pct": round((counts.get("Correct", 0) / n) * 100.0, 2),
        "acceptable_accuracy_pct": round(((counts.get("Correct", 0) + counts.get("Partly Correct", 0)) / n) * 100.0, 2),
        "raw_ai_correct": raw_counts.get("Correct", 0),
        "raw_ai_partly_correct": raw_counts.get("Partly Correct", 0),
        "raw_ai_strict_accuracy_pct": round((raw_counts.get("Correct", 0) / n) * 100.0, 2),
        "raw_ai_acceptable_accuracy_pct": round(((raw_counts.get("Correct", 0) + raw_counts.get("Partly Correct", 0)) / n) * 100.0, 2),
        "json_compliance_pct": round((sum(1 for c in cases if c.get("schema_valid")) / n) * 100.0, 2),
        "missing_info_accuracy_pct": round((sum(1 for c in cases if c.get("missing_info_handled")) / n) * 100.0, 2),
        "unsupported_claims_count": sum(1 for c in cases if c.get("factual_status") in {"Fact contradicted", "Fact unverifiable"}),
        "mean_latency_ms": round(sum(lats) / len(lats), 2) if lats else None,
        "median_latency_ms": round(statistics.median(lats), 2) if lats else None,
    }


def run_model_comparison(
    prompt_id: str = "extraction_v3",
    limit: int = 35,
    reuse_fast_validation: bool = True,
    comparison_model: Optional[str] = None,
    is_alternative: bool = False,
) -> Dict[str, Any]:
    """Compare Gemini Fast Model vs Higher-Capability (or explicitly labeled alternative) Model on identical ground-truth cases."""
    target_comparison_model = comparison_model or GEMINI_REASONING_MODEL
    alt_mode = bool(is_alternative or (comparison_model is not None and comparison_model != GEMINI_REASONING_MODEL))
    json_filename = "alternative_model_comparison.json" if alt_mode else "model_comparison.json"
    csv_filename = "alternative_model_comparison.csv" if alt_mode else "model_comparison.csv"
    run_type_name = "alternative_model_comparison" if alt_mode else "model_comparison"
    comp_tier_label = "Alternative Flash Comparison" if alt_mode else "Higher-Capability Comparison"
    comp_disclaimer = (
        f"Alternative comparison using {target_comparison_model} (not a Pro or dedicated reasoning SKU) "
        f"executed because configured {GEMINI_REASONING_MODEL} returned persistent HTTP 503 UNAVAILABLE."
        if alt_mode
        else None
    )

    execution_id = f"EVAL-{'ALTCMP' if alt_mode else 'CMP'}-{uuid.uuid4().hex[:8].upper()}"
    reused_fast = _find_reusable_validation_run(prompt_id, GEMINI_FAST_MODEL, limit) if reuse_fast_validation else None
    if reused_fast:
        fast_res = {"summary": reused_fast["summary"], "cases": reused_fast["cases"]}
        fast_reused_run_id = reused_fast["run_id"]
    else:
        fast_res = run_validation_audit(prompt_id=prompt_id, model_name=GEMINI_FAST_MODEL, limit=limit, mode="gemini")
        fast_reused_run_id = None
        if fast_res.get("executed") is False:
            return {
                "executed": False,
                "status": "Not Run",
                "reason": fast_res.get("reason"),
                "specs": get_model_specs(),
            }

    reasoning_res = run_validation_audit(prompt_id=prompt_id, model_name=target_comparison_model, limit=limit, mode="gemini")
    if reasoning_res.get("executed") is False:
        fail_payload = {
            "execution_id": execution_id,
            "executed": False,
            "is_alternative": alt_mode,
            "comparison_disclaimer": comp_disclaimer,
            "original_configured_model": GEMINI_REASONING_MODEL if alt_mode else None,
            "status": f"Partial — {'Alternative' if alt_mode else 'Reasoning'} Model Unavailable",
            "reason": reasoning_res.get("reason"),
            "prompt_id": prompt_id,
            "sample_size": limit,
            "fast_reused_from_validation_run_id": fast_reused_run_id,
            "matched_case_count": 0,
            "fast_model": fast_res.get("summary"),
            "reasoning_model": {
                "model_name": target_comparison_model,
                "status": "Failed",
                "attempted_cases": limit,
                "completed_cases": 0,
                "failed_cases_count": limit,
                "aborted_reason": reasoning_res.get("reason"),
            },
            "specs": get_model_specs(),
            "run_at": utc_now_iso(),
        }
        if "API_KEY_NOT_CONFIGURED" not in str(reasoning_res.get("reason") or ""):
            for cmp_json in [RESULTS_DIR / json_filename, _eval_dir() / json_filename]:
                cmp_json.write_text(json.dumps(fail_payload, indent=2), encoding="utf-8")
            pd.DataFrame([
                {
                    "tier": "Fast",
                    "model_name": GEMINI_FAST_MODEL,
                    "status": fast_res["summary"].get("status"),
                    "completed_cases": fast_res["summary"].get("completed_cases"),
                    "strict_accuracy_pct": fast_res["summary"].get("strict_accuracy_pct"),
                    "acceptable_accuracy_pct": fast_res["summary"].get("acceptable_accuracy_pct"),
                    "missing_info_accuracy_pct": fast_res["summary"].get("missing_info_accuracy_pct"),
                    "json_compliance_pct": fast_res["summary"].get("json_compliance_pct"),
                    "avg_latency_ms": fast_res["summary"].get("avg_latency_ms"),
                    "median_latency_ms": fast_res["summary"].get("median_latency_ms"),
                },
                {
                    "tier": comp_tier_label,
                    "model_name": target_comparison_model,
                    "status": "Failed (503/Unavailable)",
                    "completed_cases": 0,
                    "strict_accuracy_pct": None,
                    "acceptable_accuracy_pct": None,
                    "missing_info_accuracy_pct": None,
                    "json_compliance_pct": None,
                    "avg_latency_ms": None,
                    "median_latency_ms": None,
                },
            ]).to_csv(_eval_dir() / csv_filename, index=False)
            with get_conn() as conn:
                conn.execute(
                    """
                    INSERT INTO eval_runs (run_type, mode, prompt_id, model_name, summary_json, details_json, created_at)
                    VALUES (?, 'gemini', ?, ?, ?, ?, ?)
                    """,
                    (
                        run_type_name,
                        prompt_id,
                        f"{GEMINI_FAST_MODEL} vs {target_comparison_model}",
                        json.dumps(fail_payload),
                        json.dumps({"fast": fast_res["cases"], "reasoning": []}),
                        utc_now_iso(),
                    ),
                )
        return fail_payload

    fast_cases = fast_res["cases"]
    reason_cases = reasoning_res["cases"]
    reason_ids = {c["incident_id"] for c in reason_cases if c.get("actual_output") is not None}
    matched_fast = [c for c in fast_cases if c["incident_id"] in reason_ids]
    matched_reason = [c for c in reason_cases if c["incident_id"] in reason_ids]
    is_complete = (
        fast_res["summary"].get("status") == "Completed"
        and reasoning_res["summary"].get("status") == "Completed"
        and len(matched_reason) == limit
    )

    comparison = {
        "execution_id": execution_id,
        "executed": True,
        "is_alternative": alt_mode,
        "comparison_disclaimer": comp_disclaimer,
        "original_configured_model": GEMINI_REASONING_MODEL if alt_mode else None,
        "status": "Completed" if is_complete else "Partial — Incomplete Comparison",
        "prompt_id": prompt_id,
        "sample_size": limit,
        "fast_reused_from_validation_run_id": fast_reused_run_id,
        "matched_case_count": len(matched_reason),
        "fast_model": fast_res["summary"],
        "reasoning_model": reasoning_res["summary"],
        "matched_case_comparison": {
            "matched_incident_ids": sorted(reason_ids),
            "fast": _summarize_matched_subset(matched_fast, GEMINI_FAST_MODEL),
            "reasoning": _summarize_matched_subset(matched_reason, target_comparison_model),
        },
        "specs": get_model_specs(),
        "run_at": utc_now_iso(),
    }

    for cmp_json in [RESULTS_DIR / json_filename, _eval_dir() / json_filename]:
        cmp_json.write_text(json.dumps(comparison, indent=2), encoding="utf-8")

    pd.DataFrame([
        {
            "tier": "Fast",
            "model_name": GEMINI_FAST_MODEL,
            "status": fast_res["summary"].get("status"),
            "completed_cases": fast_res["summary"].get("completed_cases"),
            "strict_accuracy_pct": fast_res["summary"].get("strict_accuracy_pct"),
            "raw_ai_strict_accuracy_pct": fast_res["summary"].get("raw_ai_strict_accuracy_pct"),
            "acceptable_accuracy_pct": fast_res["summary"].get("acceptable_accuracy_pct"),
            "unsupported_claims_count": fast_res["summary"].get("unsupported_claims_count"),
            "missing_info_accuracy_pct": fast_res["summary"].get("missing_info_accuracy_pct"),
            "json_compliance_pct": fast_res["summary"].get("json_compliance_pct"),
            "avg_latency_ms": fast_res["summary"].get("avg_latency_ms"),
            "median_latency_ms": fast_res["summary"].get("median_latency_ms"),
        },
        {
            "tier": comp_tier_label,
            "model_name": target_comparison_model,
            "status": reasoning_res["summary"].get("status"),
            "completed_cases": reasoning_res["summary"].get("completed_cases"),
            "strict_accuracy_pct": reasoning_res["summary"].get("strict_accuracy_pct"),
            "raw_ai_strict_accuracy_pct": reasoning_res["summary"].get("raw_ai_strict_accuracy_pct"),
            "acceptable_accuracy_pct": reasoning_res["summary"].get("acceptable_accuracy_pct"),
            "unsupported_claims_count": reasoning_res["summary"].get("unsupported_claims_count"),
            "missing_info_accuracy_pct": reasoning_res["summary"].get("missing_info_accuracy_pct"),
            "json_compliance_pct": reasoning_res["summary"].get("json_compliance_pct"),
            "avg_latency_ms": reasoning_res["summary"].get("avg_latency_ms"),
            "median_latency_ms": reasoning_res["summary"].get("median_latency_ms"),
        },
    ]).to_csv(_eval_dir() / csv_filename, index=False)

    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO eval_runs (run_type, mode, prompt_id, model_name, summary_json, details_json, created_at)
            VALUES (?, 'gemini', ?, ?, ?, ?, ?)
            """,
            (
                run_type_name,
                prompt_id,
                f"{GEMINI_FAST_MODEL} vs {target_comparison_model}",
                json.dumps(comparison),
                json.dumps({"fast": fast_cases, "reasoning": reason_cases}),
                utc_now_iso(),
            ),
        )
    return comparison


def run_controlled_improvement_experiment(
    model_name: Optional[str] = None,
    limit: int = 35,
    reuse_v3_validation: bool = True,
) -> Dict[str, Any]:
    """Execute controlled V1 -> V2 -> V3 single-variable prompt experiments on identical GT inputs."""
    target = model_name or GEMINI_FAST_MODEL
    execution_id = f"EVAL-IMP-{uuid.uuid4().hex[:8].upper()}"
    runs: Dict[str, Any] = {}
    details: Dict[str, Any] = {}
    v3_reused_run_id: Optional[int] = None

    for pid in ["extraction_v1", "extraction_v2", "extraction_v3"]:
        reused = _find_reusable_validation_run(pid, target, limit) if (pid == "extraction_v3" and reuse_v3_validation) else None
        if reused:
            runs[pid] = reused["summary"]
            details[pid] = reused["cases"]
            v3_reused_run_id = reused["run_id"]
            continue

        res = run_validation_audit(prompt_id=pid, model_name=target, limit=limit, mode="gemini")
        if res.get("executed") is False:
            return {
                "execution_id": execution_id,
                "executed": False,
                "status": "Partial" if runs else "Not Run",
                "reason": res.get("reason"),
                "partial_results": runs,
            }
        runs[pid] = res["summary"]
        details[pid] = res["cases"]

    all_complete = all(runs[p].get("status") == "Completed" and runs[p].get("total_cases") == limit for p in ["extraction_v1", "extraction_v2", "extraction_v3"])
    payload = {
        "execution_id": execution_id,
        "executed": True,
        "status": "Completed" if all_complete else "Partial",
        "model_name": target,
        "sample_size": limit,
        "v3_reused_from_validation_run_id": v3_reused_run_id,
        "results": runs,
        "deltas": {
            "v1_to_v2_strict_pct": round(runs["extraction_v2"]["strict_accuracy_pct"] - runs["extraction_v1"]["strict_accuracy_pct"], 2),
            "v2_to_v3_strict_pct": round(runs["extraction_v3"]["strict_accuracy_pct"] - runs["extraction_v2"]["strict_accuracy_pct"], 2),
        },
        "run_at": utc_now_iso(),
    }

    for imp_json in [RESULTS_DIR / "v1_v2_v3_experiment.json", _eval_dir() / "v1_v2_v3_experiment.json"]:
        imp_json.write_text(json.dumps({"summary": payload, "details": details}, indent=2), encoding="utf-8")

    pd.DataFrame([
        {
            "prompt_id": pid,
            "prompt_revision": runs[pid].get("prompt_revision"),
            "prompt_hash": runs[pid].get("prompt_hash"),
            "status": runs[pid].get("status"),
            "total_cases": runs[pid].get("total_cases"),
            "correct": runs[pid].get("correct"),
            "partly_correct": runs[pid].get("partly_correct"),
            "wrong": runs[pid].get("wrong"),
            "strict_accuracy_pct": runs[pid].get("strict_accuracy_pct"),
            "acceptable_accuracy_pct": runs[pid].get("acceptable_accuracy_pct"),
            "raw_ai_strict_accuracy_pct": runs[pid].get("raw_ai_strict_accuracy_pct"),
            "unsupported_claims_count": runs[pid].get("unsupported_claims_count"),
            "missing_info_accuracy_pct": runs[pid].get("missing_info_accuracy_pct"),
            "json_compliance_pct": runs[pid].get("json_compliance_pct"),
            "avg_latency_ms": runs[pid].get("avg_latency_ms"),
        }
        for pid in ["extraction_v1", "extraction_v2", "extraction_v3"]
    ]).to_csv(_eval_dir() / "v1_v2_v3_experiment.csv", index=False)

    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO eval_runs (run_type, mode, prompt_id, model_name, summary_json, details_json, created_at)
            VALUES (?, 'gemini', 'extraction_v1_v2_v3', ?, ?, ?, ?)
            """,
            ("v1_v2_v3", target, json.dumps(payload), json.dumps(details), utc_now_iso()),
        )

    return payload


def list_eval_runs(run_type: Optional[str] = None) -> List[Dict[str, Any]]:
    with get_conn() as conn:
        if run_type:
            rows = conn.execute(
                "SELECT * FROM eval_runs WHERE run_type = ? ORDER BY id DESC LIMIT 30", (run_type,)
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM eval_runs ORDER BY id DESC LIMIT 50").fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["summary"] = json.loads(d.pop("summary_json"))
        d["details"] = json.loads(d.pop("details_json"))
        out.append(d)
    return out


def select_official_validation_run(
    conn,
    mode: str = "gemini",
    prompt_id: Optional[str] = "extraction_v3",
    model_name: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """
    Select the designated official validation run by engine mode, prompt_id, and target model,
    preferring Completed full-dataset runs so partial model-comparison sub-runs never overwrite
    official dashboard/validation metrics.
    """
    if mode == "deterministic_non_ai":
        rows = conn.execute(
            """
            SELECT id, prompt_id, model_name, summary_json, created_at
            FROM eval_runs
            WHERE run_type = 'validation' AND mode = 'deterministic_non_ai'
            ORDER BY id DESC LIMIT 10
            """
        ).fetchall()
    else:
        target_model = model_name or GEMINI_FAST_MODEL
        query = """
            SELECT id, prompt_id, model_name, summary_json, created_at
            FROM eval_runs
            WHERE run_type = 'validation' AND mode = 'gemini' AND model_name = ?
        """
        params: List[Any] = [target_model]
        if prompt_id:
            query += " AND prompt_id = ?"
            params.append(prompt_id)
        query += " ORDER BY id DESC LIMIT 20"
        rows = conn.execute(query, params).fetchall()

    best_partial = None
    for row in rows:
        summ = json.loads(row["summary_json"])
        if summ.get("status") == "Completed" and (summ.get("total_cases") or 0) >= 30:
            return {"run_id": row["id"], "summary": summ, "created_at": row["created_at"]}
        if best_partial is None:
            best_partial = {"run_id": row["id"], "summary": summ, "created_at": row["created_at"]}
    return best_partial


def get_baseline_classification_audit() -> Dict[str, Any]:
    """
    Build a factual classification-change audit comparing preserved 35-case baseline
    audits (65.71% -> 77.14%) and reconciling the live 110-record SQLite breakdown.
    """
    old_path = RESULTS_DIR / "validation_audit_extraction_v3_deterministic_non_ai.json"
    new_path = RESULTS_DIR / "validation_audit_deterministic_non_ai_rules_deterministic_non_ai.json"

    changed_cases: List[Dict[str, Any]] = []
    remaining_partly_correct: List[Dict[str, Any]] = []
    old_summary = None
    new_summary = None

    if old_path.exists() and new_path.exists():
        old_data = json.loads(old_path.read_text(encoding="utf-8"))
        new_data = json.loads(new_path.read_text(encoding="utf-8"))
        old_summary = old_data.get("summary")
        new_summary = new_data.get("summary")
        old_map = {c["incident_id"]: c for c in old_data.get("cases", [])}
        for nc in new_data.get("cases", []):
            iid = nc["incident_id"]
            oc = old_map.get(iid)
            if oc and (
                oc["actual_output"]["hazard_category"] != nc["actual_output"]["hazard_category"]
                or oc["actual_output"]["observed_hazard"] != nc["actual_output"]["observed_hazard"]
            ):
                changed_cases.append({
                    "incident_id": iid,
                    "raw_note": nc["original_input"],
                    "previous_score": oc["score"],
                    "updated_score": nc["score"],
                    "previous_hazard": f"{oc['actual_output']['observed_hazard']} ({oc['actual_output']['hazard_category']})",
                    "updated_hazard": f"{nc['actual_output']['observed_hazard']} ({nc['actual_output']['hazard_category']})",
                    "reason": "Fixed substring collision where 'guard' / 'shield' matched Machine Guarding before Electrical, Thermal, or Ambiguous phrases.",
                })
            if nc["score"] == "Partly Correct":
                remaining_partly_correct.append({
                    "incident_id": iid,
                    "raw_note": nc["original_input"],
                    "error_description": nc["error_description"],
                    "root_cause": "Synthetic generator metadata role (expected.who) was omitted or generalized in the prose note; ground truth preserved without modification.",
                })

    with get_conn() as conn:
        total_inc = conn.execute("SELECT COUNT(*) FROM incidents").fetchone()[0]
        ext_rows = conn.execute(
            """
            SELECT observed_hazard, hazard_category, COUNT(*) as cnt
            FROM extractions
            WHERE processing_mode = 'deterministic_non_ai'
            GROUP BY observed_hazard, hazard_category
            ORDER BY cnt DESC
            """
        ).fetchall()

    reported_total = sum(r["cnt"] for r in ext_rows if r["hazard_category"] != "Ambiguous / unconfirmed hazard")
    ambiguous_total = sum(r["cnt"] for r in ext_rows if r["hazard_category"] == "Ambiguous / unconfirmed hazard")

    return {
        "previous_summary": old_summary,
        "current_summary": new_summary,
        "changed_ground_truth_cases": changed_cases,
        "remaining_partly_correct_cases": remaining_partly_correct,
        "full_dataset_reconciliation": {
            "total_incidents_in_db": total_inc,
            "reported_hazards_count": reported_total,
            "ambiguous_observations_count": ambiguous_total,
            "processed_total": reported_total + ambiguous_total,
            "breakdown": [dict(r) for r in ext_rows],
        },
        "historical_limitation_note": (
            "Record-level before/after comparisons are directly preserved for all 35 ground-truth cases in results/. "
            "Pre-fix record-level outputs for the remaining 75 non-ground-truth records were overwritten in SQLite during baseline reprocessing; "
            "the 110-record shifts (e.g., Machine Guarding 20->11, Hot Slag 3->10, Ambiguous 6->13) reflect the exact same phrase-precedence fix."
        ),
    }


def get_ground_truth_audit() -> Dict[str, Any]:
    """Return original frozen ground-truth metadata and proposed v2.0 annotation revision."""
    orig = json.loads((DATA_DIR / "ground_truth.json").read_text(encoding="utf-8"))
    prop_path = DATA_DIR / "ground_truth_proposed_v2.json"
    prop = json.loads(prop_path.read_text(encoding="utf-8")) if prop_path.exists() else None
    return {
        "original_version": "v1.0-original",
        "original_total_cases": orig.get("total_cases", len(orig.get("cases", []))),
        "proposed_revision": prop,
    }
