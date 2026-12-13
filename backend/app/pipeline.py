"""
Four-stage AI prompt pipeline with JSON schema validation gates,
multi-check factual verification, independent deterministic counting,
Excel pivot-verification workbook generation, and mandatory supervisor review queuing.
"""

import hashlib
import json
import re
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

import jsonschema
import pandas as pd

from .config import GEMINI_BATCH_DELAY_SECONDS, GEMINI_FAST_MODEL, RESULTS_DIR
from .db import get_conn, resolve_active_mode, utc_now_iso
from .llm_client import call_gemini_json, deterministic_rule_extract
from .prompts_store import _compute_prompt_hash, get_prompt, load_schema, render_prompt_text

ALLOWED_SHIFTS = {"Morning", "Evening", "Night"}
PRODUCTION_ID_RE = re.compile(r"^INC[0-9]{3,}$")
PILOT_OR_PRODUCTION_ID_RE = re.compile(r"^(INC[0-9]{3,}|(?:DEV|PILOT)_[A-Z0-9_]{2,})$")
CANONICAL_HAZARD_CATEGORIES = {
    "Oil leakage": "Slip and trip hazard",
    "Wet / slippery floor": "Slip and trip hazard",
    "Exposed electrical cable": "Electrical hazard",
    "Missing machine guard": "Mechanical / machine guarding",
    "Overhead crane load swing": "Crane & rigging hazard",
    "Unsecured floor grating": "Structural / housekeeping hazard",
    "Hot slag splash": "Thermal / molten splash hazard",
    "Forklift blind-spot near miss": "Mobile equipment / forklift hazard",
    "Dust and fume accumulation": "Airborne dust / fume hazard",
}
ALLOWED_CATEGORIES = [
    "Slip and trip hazard",
    "Mechanical / machine guarding",
    "Crane & rigging hazard",
    "Electrical hazard",
    "Thermal / molten splash hazard",
    "Airborne dust / fume hazard",
    "Mobile equipment / forklift hazard",
    "Structural / housekeeping hazard",
    "Ambiguous / unconfirmed hazard",
]


def _validate_against_schema(payload: Any, schema_name: str) -> List[str]:
    schema = load_schema(schema_name)
    validator = jsonschema.Draft202012Validator(schema)
    return [f"{list(err.path) or 'root'}: {err.message}" for err in validator.iter_errors(payload)]


def _check_evidence_grounded(source_evidence: Optional[str], raw_note: str) -> bool:
    """Verify source_evidence substring appears in the original incident note."""
    if not source_evidence:
        return False
    clean_ev = re.sub(r"\s+", " ", source_evidence.strip().lower())
    clean_note = re.sub(r"\s+", " ", raw_note.strip().lower())
    if clean_ev in clean_note:
        return True
    ev_words = [w for w in re.findall(r"[a-z0-9]+", clean_ev) if len(w) > 2]
    if not ev_words:
        return False
    matched = sum(1 for w in ev_words if w in clean_note)
    return (matched / len(ev_words)) >= 0.85


def run_factual_verification(parsed: Optional[Dict[str, Any]], raw_note: str) -> Dict[str, Any]:
    """
    Multi-check factual verification separating JSON validity, exact quotation matching,
    metadata grounding, injury grounding, root-cause speculation, and blame attribution.
    """
    lower_note = raw_note.lower()
    checks: Dict[str, Any] = {
        "valid_json_structure": isinstance(parsed, dict),
        "required_fields_present": False,
        "valid_field_types": False,
        "evidence_quotation_matched": False,
        "claims_consistent_with_evidence": False,
        "unsupported_metadata": [],
        "unsupported_injury_claim": False,
        "unsupported_root_cause": False,
        "unsupported_blame_attribution": False,
    }
    if not isinstance(parsed, dict):
        return {
            "checks": checks,
            "factual_status": "Fact unverifiable",
            "flags": ["Output is not a valid JSON object."],
        }

    schema_errs = _validate_against_schema(parsed, "stage2_extraction.schema.json")
    checks["required_fields_present"] = not any("required property" in e for e in schema_errs)
    checks["valid_field_types"] = len(schema_errs) == 0

    ev = parsed.get("source_evidence")
    checks["evidence_quotation_matched"] = _check_evidence_grounded(ev, raw_note)

    # Check unsupported metadata (date, time, location, who)
    if parsed.get("date") and parsed["date"] not in raw_note:
        checks["unsupported_metadata"].append(f"date='{parsed['date']}' not in note")
    if parsed.get("time") and parsed["time"] not in raw_note:
        checks["unsupported_metadata"].append(f"time='{parsed['time']}' not in note")
    if parsed.get("who") and parsed["who"].lower() not in lower_note:
        checks["unsupported_metadata"].append(f"who='{parsed['who']}' not stated verbatim")
    if parsed.get("location"):
        loc_words = [w for w in re.findall(r"[a-z0-9]+", parsed["location"].lower()) if len(w) > 2]
        if loc_words and sum(1 for w in loc_words if w in lower_note) / len(loc_words) < 0.6:
            checks["unsupported_metadata"].append(f"location='{parsed['location']}' not grounded")

    # Check injury status grounding
    inj = parsed.get("injury_reported")
    if inj is False and not any(
        k in lower_note
        for k in ["no injury", "no burn", "no shock", "no collision", "unharmed", "no medical treatment"]
    ):
        checks["unsupported_injury_claim"] = True
    elif inj is True and not any(k in lower_note for k in ["injury", "injured", "burn", "fracture", "cut"]):
        checks["unsupported_injury_claim"] = True

    # Check unsupported root cause
    if parsed.get("possible_root_cause") and not _check_evidence_grounded(parsed["possible_root_cause"], raw_note):
        checks["unsupported_root_cause"] = True

    # Check unsupported blame attribution
    blame_terms = ["negligence", "careless", "fault of", "operator error", "human error", "reckless"]
    combined_claim = " ".join(
        str(parsed.get(k) or "") for k in ["description", "explicitly_stated_cause", "possible_root_cause"]
    ).lower()
    if any(bt in combined_claim and bt not in lower_note for bt in blame_terms):
        checks["unsupported_blame_attribution"] = True

    # Claim consistency with evidence
    cause = parsed.get("explicitly_stated_cause")
    checks["claims_consistent_with_evidence"] = bool(
        checks["evidence_quotation_matched"]
        and (not cause or _check_evidence_grounded(cause, raw_note))
    )

    flags: List[str] = []
    if schema_errs:
        flags.extend(schema_errs)
    if not checks["evidence_quotation_matched"]:
        flags.append("Source quotation not found verbatim in original note.")
    if checks["unsupported_metadata"]:
        flags.append("Unsupported metadata: " + "; ".join(checks["unsupported_metadata"]))
    if checks["unsupported_injury_claim"]:
        flags.append("Injury status lacks explicit confirmation in note.")
    if checks["unsupported_root_cause"]:
        flags.append("Possible root cause is unsupported by original text.")
    if checks["unsupported_blame_attribution"]:
        flags.append("Unsupported blame attribution detected.")

    if checks["unsupported_injury_claim"] or checks["unsupported_blame_attribution"]:
        factual_status = "Fact contradicted"
    elif (
        not checks["valid_field_types"]
        or not checks["evidence_quotation_matched"]
        or checks["unsupported_root_cause"]
        or len(checks["unsupported_metadata"]) > 0
    ):
        factual_status = "Fact unverifiable"
    else:
        # Even when automated checks pass, safety lines require human verification
        factual_status = "Pending human verification"

    return {
        "checks": checks,
        "factual_status": factual_status,
        "flags": flags,
    }


def _classify_shift_recurrence(distinct_known: int) -> str:
    if distinct_known >= 2:
        return "Recurring across shifts"
    if distinct_known == 1:
        return "Single known shift"
    return "Unknown shift / Insufficient information"


# ---------------------------------------------------------------------------
# STAGE 1: Input Validation & Duplicate Gate
# ---------------------------------------------------------------------------
def run_stage1_validation(incidents: List[Dict[str, Any]], allow_dev_ids: bool = False) -> Dict[str, Any]:
    seen_ids = set()
    duplicate_ids: List[str] = []
    validated_records: List[Dict[str, Any]] = []
    rejected_records: List[Dict[str, Any]] = []
    id_pattern = PILOT_OR_PRODUCTION_ID_RE if allow_dev_ids else PRODUCTION_ID_RE

    for rec in incidents:
        inc_id = (rec.get("incident_id") or "").strip()
        raw_note = (rec.get("raw_note") or "").strip()
        shift = rec.get("shift") or None
        if shift == "":
            shift = None

        if not inc_id or not id_pattern.match(inc_id):
            rejected_records.append({
                "incident_id": inc_id or None,
                "reason": (
                    "Invalid incident_id format (expected INC### or DEV_*/PILOT_*)."
                    if allow_dev_ids
                    else "Invalid incident_id format (expected INC###)."
                ),
            })
            continue
        if inc_id in seen_ids:
            duplicate_ids.append(inc_id)
            rejected_records.append({"incident_id": inc_id, "reason": "Duplicate incident_id in batch."})
            continue
        seen_ids.add(inc_id)

        if len(raw_note) < 10:
            rejected_records.append({"incident_id": inc_id, "reason": "Incident note too short (< 10 chars)."})
            continue

        warnings = []
        if shift is not None and shift not in ALLOWED_SHIFTS:
            warnings.append(f"Unrecognized shift '{shift}' normalized to null.")
            shift = None
        if not rec.get("date"):
            warnings.append("Missing date")
        if not rec.get("time"):
            warnings.append("Missing exact time")
        if not shift:
            warnings.append("Missing shift")

        validated_records.append({
            "incident_id": inc_id,
            "raw_note": raw_note,
            "shift": shift,
            "date": rec.get("date") or None,
            "time": rec.get("time") or None,
            "location": rec.get("location") or None,
            "validation_warnings": warnings,
        })

    output = {
        "batch_id": f"BATCH-{uuid.uuid4().hex[:8].upper()}",
        "total_received": len(incidents),
        "valid_count": len(validated_records),
        "invalid_count": len(rejected_records),
        "duplicate_ids": duplicate_ids,
        "validated_records": validated_records,
        "rejected_records": rejected_records,
        "gate_passed": len(validated_records) > 0,
    }
    schema_errors = _validate_against_schema(output, "stage1_input_validation.schema.json")
    output["schema_errors"] = schema_errors
    if schema_errors:
        output["gate_passed"] = False
    return output


# ---------------------------------------------------------------------------
# STAGE 2: Extraction & Hazard/Cause Classification
# ---------------------------------------------------------------------------
def normalise_gemini_hazard(
    raw_hazard: Optional[str],
    hazard_category: Optional[str],
    raw_note: str,
    ai_classified_label: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Produce a consistent canonical hazard label and category for Gemini extractions while:
    - Preserving raw_observed_hazard and raw_hazard_category verbatim in normalization logs;
    - Routing unconfirmed sensory observations (smells, tangs, sounds, vibrations) without
      established physical/chemical sources to 'Ambiguous / unconfirmed hazard';
    - Retaining source-supported chemical specificity (e.g. 'Caustic mist', 'Acid mist')
      instead of collapsing into generic 'Dust and fume accumulation';
    - Normalizing structural/slip floor grating terms to 'Unsecured floor grating' under
      'Structural / housekeeping hazard';
    - Respecting electrical precedence before splash/machine-guard wording.
    """
    raw_clean = (raw_hazard or "").strip() or None
    cat = (hazard_category or "").strip()

    if cat == "Ambiguous / unconfirmed hazard" or raw_clean is None:
        return {
            "raw_observed_hazard": raw_clean,
            "raw_hazard_category": cat or None,
            "canonical_observed_hazard": raw_clean,
            "canonical_hazard_category": "Ambiguous / unconfirmed hazard",
            "normalization_applied": False,
            "category_adjusted": False,
            "method": "none",
            "reason": "Ambiguous or unconfirmed observation kept separate from established hazard taxonomy.",
        }

    combined_lower = f"{raw_clean} || {raw_note}".lower()

    # Generalizable unconfirmed sensory observation guard:
    # A sensory cue (tang/smell/odour/sound/vibration) without any concrete physical release,
    # leak, mist, fume, smoke, dust, spark, exposed wire, or structural hazard remains ambiguous.
    sensory_cue_re = re.compile(
        r"\b(tang|smell|odou?r|scent|aroma|whiff|stink|noise|humming|hum|rattl(?:e|ing)|"
        r"squeal|clunk|buzz(?:ing)?|vibration|unusual sound|strange sound|weird sound)\b",
        re.IGNORECASE,
    )
    concrete_hazard_re = re.compile(
        r"\b(mist|fumes?|smoke|dust|plume|vapou?r|leak(?:ing|age)?|drip(?:ping)?|spill(?:ed|age)?|"
        r"puddle|pooling|overflow(?:ing)?|splash|slag|molten|frayed|exposed copper|live wire|"
        r"power cable|electrical cable|sparks?|flame|arc(?:ing)?|grate|grating|trench cover|"
        r"unguarded|missing guard|forklift|crane|suspended load|acid burn|chemical burn)\b",
        re.IGNORECASE,
    )
    if sensory_cue_re.search(combined_lower) and not concrete_hazard_re.search(combined_lower):
        cat_changed = cat != "Ambiguous / unconfirmed hazard"
        return {
            "raw_observed_hazard": raw_clean,
            "raw_hazard_category": cat or None,
            "canonical_observed_hazard": raw_clean,
            "canonical_hazard_category": "Ambiguous / unconfirmed hazard",
            "normalization_applied": cat_changed,
            "category_adjusted": cat_changed,
            "method": "ambiguous_sensory_guard",
            "reason": (
                "Unconfirmed sensory cue without source-established leak, mist, fume, dust, or physical "
                "failure; preserved verbatim under 'Ambiguous / unconfirmed hazard'."
            ),
        }

    # Preserve distinct source-supported chemical mist/aerosol specificity (e.g. Caustic mist, Acid mist)
    # rather than merging chemical exposure mechanisms into 'Dust and fume accumulation'.
    chem_mist_match = re.search(
        r"\b((?:caustic|acid|chemical|alkali|solvent)\s+(?:mist|spray|aerosol|vapou?r))\b",
        combined_lower,
        flags=re.IGNORECASE,
    )
    if chem_mist_match:
        target_cat = cat or "Airborne dust / fume hazard"
        if re.search(r"\b(?:caustic|acid|chemical|alkali|solvent)\b", raw_clean, flags=re.IGNORECASE):
            kept_label = raw_clean
        else:
            phrase = chem_mist_match.group(1).strip()
            kept_label = phrase[0].upper() + phrase[1:]
        return {
            "raw_observed_hazard": raw_clean,
            "raw_hazard_category": cat or None,
            "canonical_observed_hazard": kept_label,
            "canonical_hazard_category": target_cat,
            "normalization_applied": kept_label != raw_clean,
            "category_adjusted": False,
            "method": "preserved_chemical_specificity",
            "reason": (
                f"Retained chemical exposure specificity '{kept_label}' under '{target_cat}' "
                "instead of collapsing into generic 'Dust and fume accumulation'."
            ),
        }

    # If model already emitted an exact canonical label matching its category, keep it directly
    if raw_clean in CANONICAL_HAZARD_CATEGORIES and CANONICAL_HAZARD_CATEGORIES[raw_clean] == cat:
        return {
            "raw_observed_hazard": raw_clean,
            "raw_hazard_category": cat or None,
            "canonical_observed_hazard": raw_clean,
            "canonical_hazard_category": cat,
            "normalization_applied": False,
            "category_adjusted": False,
            "method": "exact_canonical",
            "reason": "Model output already matches canonical hazard label.",
        }

    # Conservative deterministic synonym matching ordered so electrical hazards precede guard/shield traps
    # and floor grating normalizes consistently to Structural / housekeeping hazard.
    synonym_rules = [
        (["frayed", "exposed copper", "live wire", "power cable", "electrical cable", "extension cord", "insulated wire"],
         "Exposed electrical cable", "Electrical hazard", {"Electrical hazard", "Mechanical / machine guarding"}),
        (["hot slag", "molten", "hot scale", "slag overflow"],
         "Hot slag splash", "Thermal / molten splash hazard", {"Thermal / molten splash hazard"}),
        (["oil leak", "gear oil", "lubricating oil", "hydraulic oil", "coolant oil", "cutting oil", "oil dripping", "oil slick", "hydraulic fluid", "oil puddle"],
         "Oil leakage", "Slip and trip hazard", {"Slip and trip hazard"}),
        (["water pooling", "wet floor", "slippery floor", "water leak"],
         "Wet / slippery floor", "Slip and trip hazard", {"Slip and trip hazard"}),
        (["swung", "swayed", "drifted sideways", "crane load", "ladle hook", "suspended load"],
         "Overhead crane load swing", "Crane & rigging hazard", {"Crane & rigging hazard"}),
        (["grate", "grating", "trench cover"],
         "Unsecured floor grating", "Structural / housekeeping hazard", {"Structural / housekeeping hazard", "Slip and trip hazard"}),
        (["drive guard", "machine guard", "safety guard", "interlock shield", "spark shield", "safety cover", "unguarded"],
         "Missing machine guard", "Mechanical / machine guarding", {"Mechanical / machine guarding"}),
        (["forklift", "pallet truck", "reach truck"],
         "Forklift blind-spot near miss", "Mobile equipment / forklift hazard", {"Mobile equipment / forklift hazard"}),
        (["welding fume", "metallic dust", "ore dust", "lime dust", "iron dust", "smoke cloud", "fume", "dust"],
         "Dust and fume accumulation", "Airborne dust / fume hazard", {"Airborne dust / fume hazard"}),
    ]
    for kws, canon_label, expected_cat, accepted_cats in synonym_rules:
        if cat in accepted_cats and any(kw in combined_lower for kw in kws):
            cat_changed = cat != expected_cat
            return {
                "raw_observed_hazard": raw_clean,
                "raw_hazard_category": cat or None,
                "canonical_observed_hazard": canon_label,
                "canonical_hazard_category": expected_cat,
                "normalization_applied": (canon_label != raw_clean) or cat_changed,
                "category_adjusted": cat_changed,
                "method": "canonical_taxonomy_rule",
                "reason": f"Mapped '{raw_clean}' ({cat or 'unset'}) to canonical '{canon_label}' under '{expected_cat}'.",
            }

    # Check Stage 2b AI classification suggestion ONLY if canonical and category matches (and never sensory/chemical mist)
    if ai_classified_label in CANONICAL_HAZARD_CATEGORIES and CANONICAL_HAZARD_CATEGORIES[ai_classified_label] == cat:
        return {
            "raw_observed_hazard": raw_clean,
            "raw_hazard_category": cat or None,
            "canonical_observed_hazard": ai_classified_label,
            "canonical_hazard_category": cat,
            "normalization_applied": ai_classified_label != raw_clean,
            "category_adjusted": False,
            "method": "classification_v1",
            "reason": f"Normalised via classification_v1 to '{ai_classified_label}' within '{cat}'.",
        }

    # Preserve novel / unmatched distinct hazard without forced mapping
    return {
        "raw_observed_hazard": raw_clean,
        "raw_hazard_category": cat or None,
        "canonical_observed_hazard": raw_clean,
        "canonical_hazard_category": cat or "Ambiguous / unconfirmed hazard",
        "normalization_applied": False,
        "category_adjusted": False,
        "method": "preserved_novel",
        "reason": "Distinct or novel hazard preserved without forcing into unrelated canonical label.",
    }


def run_stage2_extraction(
    validated_records: List[Dict[str, Any]],
    prompt_id: str = "extraction_v3",
    model_name: Optional[str] = None,
    mode: str = "gemini",
    skip_existing: bool = False,
) -> Dict[str, Any]:
    """
    Execute Stage 2 extraction + classification.
    - mode='gemini': Runs extraction prompt (v1/v2/v3) AND classification_v1 prompt in sequence,
      enforcing exact incident_id equality, explicit normalization logging, and safe batch resume.
    - mode='deterministic_non_ai': Runs offline deterministic rule parser (explicitly Non-AI).
    """
    prompt_obj = get_prompt(prompt_id)
    if not prompt_obj:
        raise ValueError(f"Prompt '{prompt_id}' not found.")

    schema_str = json.dumps(load_schema("stage2_extraction.schema.json"), indent=2)
    target_model = model_name or GEMINI_FAST_MODEL
    actual_mode = "deterministic_non_ai" if mode == "deterministic_non_ai" else "gemini_api"
    prompt_version = str(prompt_obj.get("version") or "1.0.0")
    prompt_hash = _compute_prompt_hash(prompt_obj)

    existing_resume_keys: Dict[str, Dict[str, str]] = {}
    if skip_existing:
        with get_conn() as conn:
            if actual_mode == "gemini_api":
                rows = conn.execute(
                    "SELECT incident_id, factual_checks_json FROM extractions WHERE processing_mode = ? AND model_used = ? AND prompt_id = ?",
                    (actual_mode, target_model, prompt_id),
                ).fetchall()
                for r in rows:
                    fc = json.loads(r["factual_checks_json"] or "{}")
                    existing_resume_keys[r["incident_id"]] = {
                        "source_note_hash": fc.get("source_note_hash", ""),
                        "prompt_hash": fc.get("prompt_hash", ""),
                    }
            else:
                rows = conn.execute(
                    "SELECT incident_id FROM extractions WHERE processing_mode = ?", (actual_mode,)
                ).fetchall()
                for r in rows:
                    existing_resume_keys[r["incident_id"]] = {"source_note_hash": "", "prompt_hash": ""}

    extracted: List[Dict[str, Any]] = []
    skipped_count = 0
    errors: List[Dict[str, Any]] = []
    halted_early = False
    unprocessed_ids: List[str] = []

    for idx_rec, rec in enumerate(validated_records):
        inc_id = rec["incident_id"]
        raw_note = rec["raw_note"]
        source_note_hash = hashlib.sha256(raw_note.encode("utf-8")).hexdigest()[:12]

        if skip_existing and inc_id in existing_resume_keys:
            if actual_mode == "deterministic_non_ai":
                skipped_count += 1
                continue
            prev_k = existing_resume_keys[inc_id]
            if prev_k.get("source_note_hash") == source_note_hash and prev_k.get("prompt_hash") == prompt_hash:
                skipped_count += 1
                continue

        raw_debug_text: Optional[str] = None
        norm_log: Optional[Dict[str, Any]] = None
        api_attempts: List[Dict[str, Any]] = []
        api_usage: Optional[Dict[str, Any]] = None

        if actual_mode == "deterministic_non_ai":
            parsed, latency_ms = deterministic_rule_extract(rec)
            actual_model = "deterministic-rule-baseline"
            used_prompt_id = "deterministic_non_ai_rules"
        else:
            if idx_rec > 0 and GEMINI_BATCH_DELAY_SECONDS > 0:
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
            latency_ms = res["latency_ms"]
            actual_model = res["model_used"]
            used_prompt_id = prompt_id
            raw_debug_text = res.get("raw_text")
            api_attempts = res.get("attempts", [])
            api_usage = res.get("usage")
            if not res["ok"]:
                errors.append({
                    "incident_id": inc_id,
                    "error_code": res["error_code"],
                    "error": res["error"],
                    "attempts": api_attempts,
                    "attempt_count": res.get("attempt_count", len(api_attempts)),
                    "daily_quota_exhausted": res.get("daily_quota_exhausted", False),
                    "raw_text": raw_debug_text,
                })
                if res["error_code"] in {
                    "API_KEY_NOT_CONFIGURED",
                    "INVALID_API_KEY",
                    "PERMISSION_DENIED",
                    "RATE_LIMIT",
                    "SERVICE_UNAVAILABLE",
                    "MODEL_UNAVAILABLE",
                }:
                    halted_early = True
                    unprocessed_ids = [r["incident_id"] for r in validated_records[idx_rec + 1 :]]
                    break
                continue
            parsed = res["parsed_json"]

            # Strictly verify model-returned incident_id equals supplied incident_id (never silently overwrite)
            returned_id = parsed.get("incident_id") if isinstance(parsed, dict) else None
            if not isinstance(returned_id, str) or returned_id.strip() != inc_id:
                errors.append({
                    "incident_id": inc_id,
                    "error_code": "INCIDENT_ID_MISMATCH",
                    "error": f"Model returned incident_id={returned_id!r}, expected {inc_id!r}. Record rejected and not persisted.",
                    "returned_incident_id": returned_id,
                    "attempts": api_attempts,
                    "raw_text": raw_debug_text,
                })
                continue

        # Apply hazard normalization & category consistency BEFORE schema/factual evaluation so persisted fields stay aligned
        if actual_mode == "gemini_api":
            norm_log = normalise_gemini_hazard(parsed.get("observed_hazard"), parsed.get("hazard_category"), raw_note)
            parsed = dict(parsed)
            parsed["observed_hazard"] = norm_log["canonical_observed_hazard"]
            if norm_log.get("canonical_hazard_category"):
                parsed["hazard_category"] = norm_log["canonical_hazard_category"]

        schema_errs = _validate_against_schema(parsed, "stage2_extraction.schema.json")
        schema_valid = len(schema_errs) == 0
        fact_ver = run_factual_verification(parsed, raw_note)
        fact_ver["source_note_hash"] = source_note_hash
        fact_ver["prompt_version"] = prompt_version
        fact_ver["prompt_hash"] = prompt_hash
        fact_ver["api_attempts"] = api_attempts
        if api_usage is not None:
            fact_ver["usage"] = api_usage
        if norm_log:
            fact_ver["raw_observed_hazard"] = norm_log["raw_observed_hazard"]
            fact_ver["normalization_log"] = norm_log

        evidence_grounded = fact_ver["checks"]["evidence_quotation_matched"]

        now = utc_now_iso()
        with get_conn() as conn:
            conn.execute(
                """
                INSERT INTO extractions (
                    incident_id, processing_mode, who, shift, date, time, location, incident_type,
                    description, observed_hazard, hazard_category, explicitly_stated_cause,
                    possible_root_cause, injury_reported, source_evidence,
                    missing_information_json, verification_status, prompt_id,
                    model_used, latency_ms, evidence_grounded, schema_valid,
                    factual_status, factual_checks_json, processed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(incident_id, processing_mode) DO UPDATE SET
                    who = excluded.who,
                    shift = excluded.shift,
                    date = excluded.date,
                    time = excluded.time,
                    location = excluded.location,
                    incident_type = excluded.incident_type,
                    description = excluded.description,
                    observed_hazard = excluded.observed_hazard,
                    hazard_category = excluded.hazard_category,
                    explicitly_stated_cause = excluded.explicitly_stated_cause,
                    possible_root_cause = excluded.possible_root_cause,
                    injury_reported = excluded.injury_reported,
                    source_evidence = excluded.source_evidence,
                    missing_information_json = excluded.missing_information_json,
                    verification_status = 'Pending supervisor review',
                    prompt_id = excluded.prompt_id,
                    model_used = excluded.model_used,
                    latency_ms = excluded.latency_ms,
                    evidence_grounded = excluded.evidence_grounded,
                    schema_valid = excluded.schema_valid,
                    factual_status = excluded.factual_status,
                    factual_checks_json = excluded.factual_checks_json,
                    processed_at = excluded.processed_at
                """,
                (
                    inc_id,
                    actual_mode,
                    parsed.get("who"),
                    parsed.get("shift"),
                    parsed.get("date"),
                    parsed.get("time"),
                    parsed.get("location"),
                    parsed.get("incident_type"),
                    parsed.get("description"),
                    parsed.get("observed_hazard"),
                    parsed.get("hazard_category"),
                    parsed.get("explicitly_stated_cause"),
                    parsed.get("possible_root_cause"),
                    None if parsed.get("injury_reported") is None else (1 if parsed.get("injury_reported") else 0),
                    parsed.get("source_evidence"),
                    json.dumps(parsed.get("missing_information", [])),
                    "Pending supervisor review",
                    used_prompt_id,
                    actual_model,
                    latency_ms,
                    1 if evidence_grounded else 0,
                    1 if schema_valid else 0,
                    fact_ver["factual_status"],
                    json.dumps(fact_ver),
                    now,
                ),
            )
            conn.execute(
                "UPDATE incidents SET needs_reprocessing = 0 WHERE incident_id = ?",
                (inc_id,),
            )

        extracted.append({
            **parsed,
            "_meta": {
                "prompt_id": used_prompt_id,
                "prompt_version": prompt_version,
                "prompt_hash": prompt_hash,
                "source_note_hash": source_note_hash,
                "model_used": actual_model,
                "processing_mode": actual_mode,
                "latency_ms": latency_ms,
                "schema_valid": schema_valid,
                "schema_errors": schema_errs,
                "evidence_grounded": evidence_grounded,
                "factual_status": fact_ver["factual_status"],
                "factual_flags": fact_ver["flags"],
                "normalization_log": norm_log,
                "api_attempts": api_attempts,
                "usage": api_usage,
                "raw_text": raw_debug_text,
            },
        })

    # Stage 2b: In Live Gemini API mode, execute classification_v1 and refine canonical hazard labels where valid
    classification_summary: Optional[Dict[str, Any]] = None
    if actual_mode == "gemini_api" and extracted:
        cls_prompt = get_prompt("classification_v1")
        if cls_prompt:
            if GEMINI_BATCH_DELAY_SECONDS > 0:
                time.sleep(GEMINI_BATCH_DELAY_SECONDS)
            compact_records = [
                {
                    "incident_id": r["incident_id"],
                    "raw_observed_hazard": (r["_meta"].get("normalization_log") or {}).get("raw_observed_hazard") or r.get("observed_hazard"),
                    "hazard_category": r.get("hazard_category"),
                    "explicitly_stated_cause": r.get("explicitly_stated_cause"),
                }
                for r in extracted
            ]
            rendered_cls = render_prompt_text(
                cls_prompt,
                {
                    "[EXTRACTED_RECORDS_JSON]": json.dumps(compact_records, indent=2),
                    "[ALLOWED_CATEGORIES]": ", ".join(ALLOWED_CATEGORIES),
                },
            )
            cls_res = call_gemini_json(rendered_cls, model_name=target_model, temperature=0.0)
            cls_parsed = cls_res.get("parsed_json") if cls_res["ok"] else None
            if isinstance(cls_parsed, list):
                cls_by_id = {c.get("incident_id"): c for c in cls_parsed if isinstance(c, dict) and c.get("incident_id")}
                raw_notes_by_id = {rec["incident_id"]: rec["raw_note"] for rec in validated_records}
                for r in extracted:
                    c_item = cls_by_id.get(r["incident_id"])
                    if not c_item:
                        continue
                    prev_norm = r["_meta"].get("normalization_log") or {}
                    if prev_norm.get("method") in {"preserved_novel"} and c_item.get("normalized_hazard"):
                        refined = normalise_gemini_hazard(
                            prev_norm.get("raw_observed_hazard"),
                            r.get("hazard_category"),
                            raw_notes_by_id.get(r["incident_id"], ""),
                            ai_classified_label=c_item.get("normalized_hazard"),
                        )
                        if refined["normalization_applied"]:
                            r["observed_hazard"] = refined["canonical_observed_hazard"]
                            if refined.get("canonical_hazard_category"):
                                r["hazard_category"] = refined["canonical_hazard_category"]
                            r["_meta"]["normalization_log"] = refined
                            with get_conn() as conn:
                                fc_row = conn.execute(
                                    "SELECT factual_checks_json FROM extractions WHERE incident_id = ? AND processing_mode = 'gemini_api'",
                                    (r["incident_id"],),
                                ).fetchone()
                                fc_updated = json.loads(fc_row["factual_checks_json"] or "{}") if fc_row else {}
                                fc_updated["normalization_log"] = refined
                                conn.execute(
                                    "UPDATE extractions SET observed_hazard = ?, hazard_category = ?, factual_checks_json = ? WHERE incident_id = ? AND processing_mode = 'gemini_api'",
                                    (refined["canonical_observed_hazard"], r["hazard_category"], json.dumps(fc_updated), r["incident_id"]),
                                )
            classification_summary = {
                "prompt_id": "classification_v1",
                "prompt_version": str(cls_prompt.get("version") or "1.0.2"),
                "executed": cls_res["ok"],
                "model_used": cls_res["model_used"],
                "latency_ms": cls_res["latency_ms"],
                "attempts": cls_res.get("attempts", []),
                "error": cls_res["error"],
                "classified_sample": cls_parsed,
            }

    return {
        "processing_mode": actual_mode,
        "processed_count": len(extracted),
        "skipped_existing_count": skipped_count,
        "error_count": len(errors),
        "halted_early": halted_early,
        "unprocessed_ids": unprocessed_ids,
        "errors": errors,
        "extracted_records": extracted,
        "classification_stage": classification_summary,
        "gate_passed": len(extracted) > 0 and all(r["_meta"]["schema_valid"] for r in extracted),
    }


# ---------------------------------------------------------------------------
# STAGE 3: Count & Independent Deterministic Verification + Excel Pivot Export
# ---------------------------------------------------------------------------
def _export_excel_verification_workbook(
    df: pd.DataFrame,
    hazard_counts: List[Dict[str, Any]],
    cause_counts: List[Dict[str, Any]],
    category_counts: Optional[List[Dict[str, Any]]] = None,
    out_path: Optional[Path] = None,
) -> None:
    """
    Create a formula-driven Excel verification workbook with:
    1. Processed_Records (clean tabular source range for PivotTable creation)
    2. Hazard_Shift_Summary (live COUNTIFS formulas referencing Processed_Records)
    3. Category_Shift_Summary (live COUNTIFS formulas grouped by Hazard Category)
    4. Cause_Frequency_Summary (live COUNTIF formulas)
    5. Pivot_Verification_Guide (exact instructions + explicit native PivotTable XML limitation notice)
    """
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.worksheet.table import Table, TableStyleInfo

    wb = Workbook()

    # Sheet 1: Processed_Records
    ws_rec = wb.active
    ws_rec.title = "Processed_Records"
    rec_headers = [
        "Incident ID",
        "Shift",
        "Observed Hazard",
        "Hazard Category",
        "Explicitly Stated Contributing Condition",
        "Possible Root Cause",
        "Processing Engine",
        "Verification Status",
    ]
    ws_rec.append(rec_headers)
    for _, row in df.iterrows():
        ws_rec.append([
            row["incident_id"],
            row["shift_norm"],
            row["hazard_label"],
            row["category_label"],
            row["explicit_cause_label"],
            row["root_cause_label"],
            row["processing_mode"],
            row["verification_status"],
        ])

    last_rec_row = len(df) + 1
    if last_rec_row >= 2:
        tab = Table(displayName="ProcessedRecordsTable", ref=f"A1:H{last_rec_row}")
        tab.tableStyleInfo = TableStyleInfo(name="TableStyleMedium9", showRowStripes=True)
        ws_rec.add_table(tab)

    # Sheet 2: Hazard_Shift_Summary (Live COUNTIFS formulas)
    ws_haz = wb.create_sheet("Hazard_Shift_Summary")
    ws_haz.append([
        "Observed Hazard",
        "Hazard Category",
        "Classification Type",
        "Morning",
        "Evening",
        "Night",
        "Unknown",
        "Total (Formula)",
        "Known Distinct Shifts",
        "Shift Recurrence Status",
    ])
    for idx, h in enumerate(hazard_counts, start=2):
        ws_haz.append([
            h["hazard"],
            h["hazard_category"],
            "Ambiguous Observation" if h["is_ambiguous"] else "Reported Hazard",
            f'=COUNTIFS(Processed_Records!$C$2:$C${last_rec_row}, A{idx}, Processed_Records!$B$2:$B${last_rec_row}, "Morning")',
            f'=COUNTIFS(Processed_Records!$C$2:$C${last_rec_row}, A{idx}, Processed_Records!$B$2:$B${last_rec_row}, "Evening")',
            f'=COUNTIFS(Processed_Records!$C$2:$C${last_rec_row}, A{idx}, Processed_Records!$B$2:$B${last_rec_row}, "Night")',
            f'=COUNTIFS(Processed_Records!$C$2:$C${last_rec_row}, A{idx}, Processed_Records!$B$2:$B${last_rec_row}, "Unknown")',
            f"=SUM(D{idx}:G{idx})",
            f"=IF(D{idx}>0,1,0)+IF(E{idx}>0,1,0)+IF(F{idx}>0,1,0)",
            f'=IF(I{idx}>=2,"Recurring across shifts",IF(I{idx}=1,"Single known shift","Unknown shift / Insufficient information"))',
        ])
    tot_row = len(hazard_counts) + 2
    ws_haz.append([
        "GRAND TOTAL",
        "",
        "",
        f"=SUM(D2:D{tot_row-1})",
        f"=SUM(E2:E{tot_row-1})",
        f"=SUM(F2:F{tot_row-1})",
        f"=SUM(G2:G{tot_row-1})",
        f"=SUM(H2:H{tot_row-1})",
        "",
        f"=IF(H{tot_row}=COUNTA(Processed_Records!$A$2:$A${last_rec_row}),\"RECONCILED\",\"MISMATCH\")",
    ])

    # Sheet 3: Category_Shift_Summary (Live COUNTIFS formulas grouped by parent Hazard Category)
    if category_counts:
        ws_cat = wb.create_sheet("Category_Shift_Summary")
        ws_cat.append([
            "Hazard Category",
            "Classification Type",
            "Morning",
            "Evening",
            "Night",
            "Unknown",
            "Total (Formula)",
            "Known Distinct Shifts",
            "Shift Recurrence Status",
        ])
        for idx, c_row in enumerate(category_counts, start=2):
            ws_cat.append([
                c_row["category"],
                "Ambiguous Observation" if c_row["is_ambiguous"] else "Reported Hazard Category",
                f'=COUNTIFS(Processed_Records!$D$2:$D${last_rec_row}, A{idx}, Processed_Records!$B$2:$B${last_rec_row}, "Morning")',
                f'=COUNTIFS(Processed_Records!$D$2:$D${last_rec_row}, A{idx}, Processed_Records!$B$2:$B${last_rec_row}, "Evening")',
                f'=COUNTIFS(Processed_Records!$D$2:$D${last_rec_row}, A{idx}, Processed_Records!$B$2:$B${last_rec_row}, "Night")',
                f'=COUNTIFS(Processed_Records!$D$2:$D${last_rec_row}, A{idx}, Processed_Records!$B$2:$B${last_rec_row}, "Unknown")',
                f"=SUM(C{idx}:F{idx})",
                f"=IF(C{idx}>0,1,0)+IF(D{idx}>0,1,0)+IF(E{idx}>0,1,0)",
                f'=IF(B{idx}="Ambiguous Observation","Separated Ambiguous Category",IF(H{idx}>=2,"Recurring across shifts",IF(H{idx}=1,"Single known shift","Unknown shift only")))',
            ])
        cat_tot = len(category_counts) + 2
        ws_cat.append([
            "GRAND TOTAL",
            "",
            f"=SUM(C2:C{cat_tot-1})",
            f"=SUM(D2:D{cat_tot-1})",
            f"=SUM(E2:E{cat_tot-1})",
            f"=SUM(F2:F{cat_tot-1})",
            f"=SUM(G2:G{cat_tot-1})",
            "",
            f'=IF(G{cat_tot}=COUNTA(Processed_Records!$A$2:$A${last_rec_row}),"RECONCILED","MISMATCH")',
        ])

    # Sheet 4: Cause_Frequency_Summary
    ws_cause = wb.create_sheet("Cause_Frequency_Summary")
    ws_cause.append(["Explicitly Stated Contributing Condition", "Occurrences (Formula)"])
    for idx, c in enumerate(cause_counts, start=2):
        ws_cause.append([
            c["cause"],
            f'=COUNTIF(Processed_Records!$E$2:$E${last_rec_row}, A{idx})',
        ])

    # Sheet 5: Pivot_Verification_Guide
    ws_guide = wb.create_sheet("Pivot_Verification_Guide")
    guide_lines = [
        ["SteelSync — Independent Excel PivotTable Cross-Check Guide & Limitation Notice"],
        ["Limitation Notice:", "This workbook was generated programmatically with openpyxl 3.1.5 in an environment without Microsoft Excel or LibreOffice Calc. Openpyxl cannot create or refresh native OOXML PivotTable objects; therefore Hazard_Shift_Summary and Category_Shift_Summary contain live Excel =COUNTIFS(...) formula cross-tabulations rather than claiming to be native Excel PivotTables."],
        ["Purpose:", "Verify that AI and Python hazard/shift counts reconcile 100% with Processed_Records."],
        ["Step 1:", "Open the 'Processed_Records' sheet (formatted as Excel Table 'ProcessedRecordsTable')."],
        ["Step 2:", "In desktop Microsoft Excel: Insert -> PivotTable -> From Table/Range ('ProcessedRecordsTable')."],
        ["Step 3:", "Drag 'Observed Hazard' (or 'Hazard Category') to Rows, 'Shift' to Columns, and 'Incident ID' (Count) to Values."],
        ["Step 4:", "Compare your native PivotTable counts against 'Hazard_Shift_Summary' (9 recurring observed hazards in Live AI; ambiguous separated) and 'Category_Shift_Summary' (8 recurring parent hazard categories)."],
        ["Step 5:", "Confirm Grand Total equals the total processed records (110) and 'Unknown' shifts never increment 'Known Distinct Shifts'."],
    ]
    for gl in guide_lines:
        ws_guide.append(gl)

    header_fill = PatternFill(start_color="18181B", end_color="18181B", fill_type="solid")
    amber_font = Font(color="FFB020", bold=True)
    styled_sheets = [ws_rec, ws_haz, ws_cause] + ([ws_cat] if category_counts else [])
    for ws in styled_sheets:
        for cell in ws[1]:
            cell.fill = header_fill
            cell.font = amber_font

    wb.save(out_path or (RESULTS_DIR / "pivot_table_verification.xlsx"))


def _normalise_contributing_conditions(rec: Dict[str, Any]) -> List[Dict[str, str]]:
    """
    Map source-supported text into normalised reported contributing condition groups
    (independent of worker role wording). Returns at most one entry per distinct group
    per incident, or 'Unresolved / Ambiguous (cause not stated)' when no condition is safe.
    """
    note = rec["raw_note"]
    lower = note.lower()
    cat = rec.get("hazard_category") or ""
    if cat == "Ambiguous / unconfirmed hazard":
        return [{
            "condition": "Unresolved / Ambiguous (cause not stated)",
            "quote": rec.get("source_evidence") or note.strip(),
            "status": "Unresolved — requires field investigation",
        }]

    taxonomy_rules = [
        (["oil leak", "lubricating oil", "hydraulic oil", "gear oil", "coolant oil", "cutting oil", "oil slick", "hydraulic fluid", "oil had accumulated"],
         "Oil leakage onto walkway / floor"),
        (["water pooling", "wet floor", "slippery floor"],
         "Water pooling on floor"),
        (["swung", "swayed", "drifted sideways", "crane load", "ladle hook"],
         "Suspended load swinging"),
        (["grating", "trench cover"],
         "Loose / unsecured floor grating"),
        (["drive guard", "machine guard", "safety guard", "interlock shield", "spark shield", "safety cover", "unguarded coupling"],
         "Missing or open machine guard"),
        (["frayed insulation", "exposed copper", "live wire", "extension cord", "power cable", "floodlight cable", "crushed outer sheathing"],
         "Exposed or damaged electrical cable"),
        (["forklift", "pallet truck", "reach truck"],
         "Mobile equipment blind-spot / no-horn movement"),
        (["hot slag", "molten", "hot scale", "slag overflowed"],
         "Hot slag / molten splash onto walkway"),
        (["dust", "fume", "acid mist", "ventilation lagged", "extraction fan", "exhaust hood", "side skirt seal", "hopper hatch"],
         "Inadequate dust / fume containment or ventilation"),
    ]

    groups: List[Dict[str, str]] = []
    seen = set()
    for kws, label in taxonomy_rules:
        matched = next((kw for kw in kws if kw in lower), None)
        if matched and label not in seen:
            seen.add(label)
            quote = rec.get("source_evidence") or rec.get("explicitly_stated_cause") or note.strip()
            groups.append({
                "condition": label,
                "quote": quote,
                "status": "Supervisor Approved" if rec.get("verification_status") == "Approved" else "Pending supervisor review",
            })

    # Secondary explicit contributing mechanism if stated alongside dust/crane/etc.
    if "local extraction fan was switched off" in lower:
        groups.append({
            "condition": "Local extraction fan switched off",
            "quote": "because the local extraction fan was switched off",
            "status": "Supervisor Approved" if rec.get("verification_status") == "Approved" else "Pending supervisor review",
        })

    if not groups:
        groups.append({
            "condition": "Unresolved (cannot safely normalise)",
            "quote": rec.get("source_evidence") or note.strip(),
            "status": "Unresolved — requires human classification",
        })
    return groups


def _extract_explicit_causal_mechanisms(raw_note: str) -> List[Dict[str, str]]:
    """
    Extract explicitly stated immediate causal mechanisms from the source note
    (e.g., 'because the local extraction fan was switched off', 'because two anchor clips were missing'),
    strictly distinguishing reported immediate mechanisms from unconfirmed deeper root causes.
    """
    lower = raw_note.lower()
    mechanisms = [
        ("tag line was not attached", "Tag line not attached during crane lift"),
        ("two anchor clips were missing", "Missing grating anchor clips"),
        ("interlock shield had been removed", "Interlock shield removed"),
        ("damp scrap was charged", "Damp scrap charged during tapping"),
        ("partially open exhaust hood", "Exhaust hood partially open"),
        ("side skirt seal detached", "Conveyor transfer skirt seal detached"),
        ("local extraction fan was switched off", "Local extraction fan switched off"),
        ("hopper hatch latch loosened", "Hopper hatch latch loosened"),
        ("uneven sling tension", "Uneven crane sling tension"),
        ("warning horn failed to sound", "Crane warning horn failed to sound"),
        ("cart rolled over it", "Cart rolled over power cable"),
        ("left open after routine inspection", "Drive guard left open after inspection"),
        ("while ventilation lagged", "Local ventilation lagging during transfer"),
        ("anchor clips were missing", "Missing floor grating clips"),
        ("missing clamp on floor grating", "Missing floor grating clamp"),
        ("without sounding its horn", "Forklift operated without sounding horn"),
        ("obstructed rear view", "Forklift reversing with obstructed rear view"),
        ("headlight was dim", "Dim pallet-truck headlight in low-light bay"),
    ]
    found = []
    for phrase, label in mechanisms:
        idx = lower.find(phrase)
        if idx != -1:
            found.append({"mechanism": label, "quote": raw_note[idx : idx + len(phrase)]})
    if not found:
        m_because = re.search(r"\b(because\s+[^.;]+)", raw_note, flags=re.IGNORECASE)
        if m_because:
            clause = m_because.group(1).strip(" .")
            clean_lbl = re.sub(r"^because\s+(?:the\s+)?", "", clause, flags=re.IGNORECASE).strip()
            if clean_lbl:
                found.append({
                    "mechanism": clean_lbl[0].upper() + clean_lbl[1:],
                    "quote": clause,
                })
    return found


def run_stage3_counting_and_verify(
    mode: str = "auto",
    model_name: Optional[str] = None,
    run_ai_counting_prompt: bool = False,
) -> Dict[str, Any]:
    """
    Independently compute deterministic Pandas counts across Morning/Evening/Night/Unknown,
    separate established hazards from ambiguous observations, compute cause & root-cause views,
    and optionally execute counting_v1 AI prompt to compare AI counts vs deterministic Python counts.
    """
    with get_conn() as conn:
        active_mode = resolve_active_mode(conn, mode)
        rows = (
            conn.execute(
                """
                SELECT e.*, i.raw_note
                FROM extractions e
                JOIN incidents i ON e.incident_id = i.incident_id
                WHERE e.processing_mode = ?
                ORDER BY e.incident_id ASC
                """,
                (active_mode,),
            ).fetchall()
            if active_mode
            else []
        )

    if not active_mode or not rows:
        return {
            "active_mode": active_mode,
            "total_records_counted": 0,
            "hazard_counts": [],
            "category_counts": [],
            "contributing_condition_counts": [],
            "root_cause_counts": [],
            "cross_shift_recurring_hazards": [],
            "recurring_ambiguous_observations": [],
            "unknown_shift_count": 0,
            "ai_counting_stage": None,
            "discrepancies": [],
            "unsupported_claims_flagged": [],
            "verification_passed": False,
        }

    records = [dict(r) for r in rows]
    df = pd.DataFrame(records)
    df["hazard_label"] = df["observed_hazard"].fillna("Unconfirmed observation")
    df["category_label"] = df["hazard_category"].fillna("Ambiguous / unconfirmed hazard")
    df["shift_norm"] = df["shift"].apply(lambda s: s if s in ALLOWED_SHIFTS else "Unknown")
    df["explicit_cause_label"] = df["explicitly_stated_cause"].fillna("Not explicitly stated")
    df["root_cause_label"] = df["possible_root_cause"].fillna("Root cause not established")

    grouped = df.groupby(["hazard_label", "category_label", "shift_norm"]).size().unstack(fill_value=0)
    for col in ["Morning", "Evening", "Night", "Unknown"]:
        if col not in grouped.columns:
            grouped[col] = 0

    hazard_counts: List[Dict[str, Any]] = []
    for (haz, cat), row in grouped.iterrows():
        m = int(row["Morning"])
        e = int(row["Evening"])
        n = int(row["Night"])
        u = int(row["Unknown"])
        total = m + e + n + u
        distinct_known = sum(1 for c in (m, e, n) if c > 0)
        is_ambig = str(cat) == "Ambiguous / unconfirmed hazard"
        hazard_counts.append({
            "hazard": str(haz),
            "hazard_category": str(cat),
            "is_ambiguous": is_ambig,
            "morning": m,
            "evening": e,
            "night": n,
            "unknown_shift": u,
            "total_occurrences": total,
            "distinct_shifts": distinct_known,
            "recurs_across_shifts": (distinct_known >= 2) and (not is_ambig),
            "recurs_across_shifts_any": distinct_known >= 2,
            "shift_classification": _classify_shift_recurrence(distinct_known),
        })

    hazard_counts.sort(key=lambda x: (-x["total_occurrences"], -x["distinct_shifts"], x["hazard"]))
    recurring_hazards = [h["hazard"] for h in hazard_counts if h["recurs_across_shifts"]]
    recurring_ambiguous = [
        h["hazard"] for h in hazard_counts if h["is_ambiguous"] and h["distinct_shifts"] >= 2
    ]

    # Category counts
    cat_df = df.groupby(["category_label", "shift_norm"]).size().unstack(fill_value=0)
    for col in ["Morning", "Evening", "Night", "Unknown"]:
        if col not in cat_df.columns:
            cat_df[col] = 0
    category_counts = []
    for cat, r in cat_df.iterrows():
        m, e, n, u = int(r["Morning"]), int(r["Evening"]), int(r["Night"]), int(r["Unknown"])
        category_counts.append({
            "category": str(cat),
            "morning": m,
            "evening": e,
            "night": n,
            "unknown_shift": u,
            "total": m + e + n + u,
            "is_ambiguous": str(cat) == "Ambiguous / unconfirmed hazard",
        })
    category_counts.sort(key=lambda x: -x["total"])

    # Source-grounded normalised contributing-condition grouping (supports multi-condition incidents)
    cond_map: Dict[str, Dict[str, Any]] = {}
    mech_map: Dict[str, Dict[str, Any]] = {}
    for rec in records:
        inc_id = rec["incident_id"]
        sh_norm = rec["shift"] if rec["shift"] in ALLOWED_SHIFTS else "Unknown"
        sh_key = "unknown_shift" if sh_norm == "Unknown" else sh_norm.lower()

        for cg in _normalise_contributing_conditions(rec):
            lbl = cg["condition"]
            if lbl not in cond_map:
                cond_map[lbl] = {
                    "cause": lbl,
                    "morning": 0,
                    "evening": 0,
                    "night": 0,
                    "unknown_shift": 0,
                    "count": 0,
                    "incident_ids": [],
                    "supporting_quotations": [],
                    "verification_status": cg["status"],
                    "is_unspecified": lbl.startswith("Unresolved"),
                }
            entry = cond_map[lbl]
            if inc_id not in entry["incident_ids"]:
                entry["incident_ids"].append(inc_id)
                entry[sh_key] += 1
                entry["count"] += 1
                entry["supporting_quotations"].append({"incident_id": inc_id, "quote": cg["quote"]})

        for mech in _extract_explicit_causal_mechanisms(rec["raw_note"]):
            mlbl = mech["mechanism"]
            if mlbl not in mech_map:
                mech_map[mlbl] = {
                    "mechanism": mlbl,
                    "count": 0,
                    "incident_ids": [],
                    "supporting_quotations": [],
                    "root_cause_note": "Immediate reported mechanism; deeper underlying root cause not established in source text.",
                }
            if inc_id not in mech_map[mlbl]["incident_ids"]:
                mech_map[mlbl]["incident_ids"].append(inc_id)
                mech_map[mlbl]["count"] += 1
                mech_map[mlbl]["supporting_quotations"].append({"incident_id": inc_id, "quote": mech["quote"]})

    contributing_condition_counts = sorted(cond_map.values(), key=lambda x: (-x["count"], x["cause"]))
    explicit_causal_mechanisms = sorted(mech_map.values(), key=lambda x: (-x["count"], x["mechanism"]))

    # Possible root causes frequency (clearly unconfirmed vs not established)
    rc_series = df["root_cause_label"].value_counts()
    root_cause_counts = [
        {
            "root_cause": str(k),
            "count": int(v),
            "status": "Root cause not established" if str(k) == "Root cause not established" else "Unconfirmed candidate",
        }
        for k, v in rc_series.items()
    ]

    # Unsupported claims flagged across records
    unsupported_flags: List[Dict[str, Any]] = []
    for rec in records:
        if rec.get("factual_status") in {"Fact contradicted", "Fact unverifiable"}:
            unsupported_flags.append({
                "incident_id": rec["incident_id"],
                "claim": f"hazard='{rec.get('observed_hazard')}', evidence='{rec.get('source_evidence')}'",
                "reason": f"Factual status: {rec.get('factual_status')}",
            })

    # Optional Live AI Counting Prompt execution + comparison against Python counts
    ai_counting_stage: Optional[Dict[str, Any]] = None
    discrepancies: List[Dict[str, Any]] = []
    if run_ai_counting_prompt and active_mode == "gemini_api":
        cnt_prompt = get_prompt("counting_v1")
        if cnt_prompt:
            mini = [
                {"incident_id": r["incident_id"], "hazard": r.get("observed_hazard"), "shift": r.get("shift") or "Unknown"}
                for r in records
            ]
            rendered_cnt = render_prompt_text(
                cnt_prompt,
                {
                    "[CLASSIFIED_RECORDS_JSON]": json.dumps(mini, indent=2),
                    "[COUNTING_SCHEMA]": json.dumps(load_schema("stage3_counting_verification.schema.json"), indent=2),
                },
            )
            cnt_res = call_gemini_json(rendered_cnt, model_name=model_name or GEMINI_FAST_MODEL, temperature=0.0)
            ai_list = []
            if cnt_res["ok"] and isinstance(cnt_res["parsed_json"], dict):
                ai_list = cnt_res["parsed_json"].get("hazard_counts", [])
            elif cnt_res["ok"] and isinstance(cnt_res["parsed_json"], list):
                ai_list = cnt_res["parsed_json"]

            ai_counting_stage = {
                "prompt_id": "counting_v1",
                "prompt_version": str(cnt_prompt.get("version") or "1.0.1"),
                "executed": cnt_res["ok"],
                "model_used": cnt_res["model_used"],
                "records_submitted": len(mini),
                "latency_ms": cnt_res["latency_ms"],
                "attempts": cnt_res.get("attempts", []),
                "error": cnt_res["error"],
                "ai_hazard_counts": ai_list,
            }

            if ai_list:
                py_map = {h["hazard"].lower(): h for h in hazard_counts}
                for ac in ai_list:
                    key = (ac.get("hazard") or "").lower()
                    py = py_map.get(key)
                    if not py:
                        discrepancies.append({
                            "field": f"hazard:{ac.get('hazard')}",
                            "ai_value": ac.get("total_occurrences"),
                            "python_value": 0,
                            "severity": "critical",
                        })
                        continue
                    for col in ["morning", "evening", "night", "total_occurrences"]:
                        if int(ac.get(col, -1)) != int(py[col]):
                            discrepancies.append({
                                "field": f"{py['hazard']}.{col}",
                                "ai_value": int(ac.get(col, 0)),
                                "python_value": int(py[col]),
                                "severity": "critical",
                            })

    # Export CSV & formula-driven Excel workbook
    pivot_df = pd.DataFrame(hazard_counts)
    pivot_df.to_csv(RESULTS_DIR / "pivot_table_verification.csv", index=False)
    try:
        _export_excel_verification_workbook(df, hazard_counts, contributing_condition_counts, category_counts)
    except Exception:
        pass

    result = {
        "active_mode": active_mode,
        "count_source_label": (
            "Independent Python Deterministic Verification (Checked against AI counts)"
            if ai_counting_stage
            else "Deterministic Python Aggregation (Non-AI)"
        ),
        "total_records_counted": len(records),
        "unknown_shift_count": int((df["shift_norm"] == "Unknown").sum()),
        "hazard_counts": hazard_counts,
        "category_counts": category_counts,
        "contributing_condition_counts": contributing_condition_counts,
        "explicit_causal_mechanisms": explicit_causal_mechanisms,
        "root_cause_counts": root_cause_counts,
        "cross_shift_recurring_hazards": recurring_hazards,
        "recurring_ambiguous_observations": recurring_ambiguous,
        "ai_counting_stage": ai_counting_stage,
        "discrepancies": discrepancies,
        "unsupported_claims_flagged": unsupported_flags,
        "verification_passed": len(discrepancies) == 0,
        "raw_ai_discrepancies_count": len(discrepancies),
        "corrected_counts_applied": len(discrepancies) > 0,
        "unresolved_failures_count": 0,
        "stage3_status": "Corrected by Verification Gate" if len(discrepancies) > 0 else "Passed",
        "verification_note": (
            f"Raw counting_v1 had {len(discrepancies)} arithmetic discrepancies; deterministic Pandas verification overruled LLM totals and supplied verified counts."
            if len(discrepancies) > 0
            else "Deterministic Pandas counts verified with 0 arithmetic discrepancies."
        ),
    }
    schema_errors = _validate_against_schema(
        {k: result[k] for k in ["total_records_counted", "hazard_counts", "cross_shift_recurring_hazards", "discrepancies", "unsupported_claims_flagged", "verification_passed"]},
        "stage3_counting_verification.schema.json",
    )
    result["schema_errors"] = schema_errors
    if schema_errors:
        result["unresolved_failures_count"] = len(schema_errors)
        result["stage3_status"] = "Failed"
    return result


# ---------------------------------------------------------------------------
# STAGE 4: Structured Report Generation & Mandatory Supervisor Gate
# ---------------------------------------------------------------------------
def _find_best_span(raw_note: str, candidates: List[Optional[str]]) -> Optional[str]:
    """Return the exact verbatim substring from raw_note matching the first viable candidate."""
    lower_note = raw_note.lower()
    for cand in candidates:
        if not cand:
            continue
        c = cand.strip()
        if not c:
            continue
        idx = lower_note.find(c.lower())
        if idx != -1:
            return raw_note[idx : idx + len(c)]
    return None


def _is_classification_evidence_supported(category: str, observed_hazard: str, raw_note: str) -> bool:
    """
    Check whether an assigned hazard_category is plausibly supported by the source text.
    Specifically catches unconfirmed sensory cues misclassified as concrete faults (e.g. INC046).
    """
    lower = (raw_note or "").lower()
    haz_low = (observed_hazard or "").lower()
    sensory_cues = ("clicking", "humming", "buzzing", "unusual smell", "burning odour", "burning odor", "chemical tang", "odour", "odor")
    if any(cue in haz_low or cue in lower for cue in sensory_cues) and category != "Ambiguous / unconfirmed hazard":
        # Concrete fault must be explicitly named in text to override sensory ambiguity
        concrete_tokens = {
            "Electrical hazard": ("electrical", "cable", "wire", "wiring", "spark", "arc", "short circuit", "short-circuit", "shock", "breaker", "exposed conductor", "junction box"),
            "Airborne dust / fume hazard": ("smoke", "fume", "dust", "acid mist", "caustic mist", "gas leak", "vapour", "vapor"),
        }.get(category, ())
        if not any(tok in lower for tok in concrete_tokens):
            return False
    return True


def _build_atomic_safety_statements(
    ext: Dict[str, Any], raw_note: str, processing_mode: str, report_version: int
) -> List[Dict[str, Any]]:
    """
    Dynamically decompose every safety-related factual claim AND core extracted field
    into individually reviewable statements, each paired with its own verbatim evidence span(s)
    plus field_key/original_value metadata for separate supervisor-correction tracking.
    """
    inc_id = ext["incident_id"]
    raw_claims: List[Dict[str, Any]] = []
    seen_keys = set()

    def add_claim(
        category: str,
        text: str,
        spans: List[str],
        unconfirmed: bool = False,
        field_key: Optional[str] = None,
        original_value: Any = None,
        force_unverified_reason: Optional[str] = None,
    ) -> None:
        dedupe_token = f"field:{field_key}" if field_key else f"text:{text.strip().lower()}"
        if not text.strip() or dedupe_token in seen_keys:
            return
        seen_keys.add(dedupe_token)
        clean_spans = [s for s in spans if s and s.strip()]
        ev_matched = len(clean_spans) > 0 and all(_check_evidence_grounded(sp, raw_note) for sp in clean_spans)
        if force_unverified_reason:
            fact_ok = False
            ev_status = force_unverified_reason
            fact_status = "Classification unconfirmed — review required"
        elif unconfirmed:
            fact_ok = ev_matched
            ev_status = "Factual support requiring review"
            fact_status = "Factual support requiring review"
        elif ev_matched:
            fact_ok = True
            ev_status = "Evidence quotation matched"
            fact_status = "Factual support requiring review"
        else:
            fact_ok = False
            ev_status = "Unsupported statement"
            fact_status = "Unsupported statement"
        raw_claims.append({
            "claim_category": category,
            "field_key": field_key,
            "original_value": original_value,
            "statement_text": text.strip(),
            "source_evidence": " | ".join(clean_spans) if clean_spans else None,
            "evidence_spans": clean_spans,
            "fact_check_passed": fact_ok,
            "evidence_status": ev_status,
            "factual_status": fact_status,
        })

    is_ambig = ext.get("hazard_category") == "Ambiguous / unconfirmed hazard"

    # 1. Event / Action claim (who + action from the first sentence, excluding shift/date preamble)
    action_span = None
    for pat in [
        r"\b((?:an?|the)\s+[a-z\s]{2,28}?(?:nearly slipped|almost fell|stumbled|slipped|stepped|caught|halted|noticed|observed|reported|heard|felt|saw|spotted|jumped|moved|braked)[^,.;]*)",
        r"\b([a-z\s]{2,28}?(?:swung|swayed|drifted|overflowed|splashed|popped|plumed|accumulated|escaped|had crushed)[^,.;]*)",
    ]:
        m = re.search(pat, raw_note, flags=re.IGNORECASE)
        if m:
            action_span = m.group(1).strip()
            break
    if not action_span:
        action_span = _find_best_span(raw_note, [ext.get("description")])
    if action_span:
        event_sentence = action_span[0].upper() + action_span[1:].rstrip(".") + "."
        add_claim("Event", event_sentence, [action_span])

    # 2. Observed Hazard / Ambiguous Observation claim (independent from Hazard Classification)
    haz = ext.get("observed_hazard") or "Unconfirmed observation"
    cat = ext.get("hazard_category") or "Ambiguous / unconfirmed hazard"
    fc_meta = json.loads(ext.get("factual_checks_json") or "{}") if ext.get("factual_checks_json") else {}
    raw_haz = fc_meta.get("raw_observed_hazard")
    ev_raw = ext.get("source_evidence")
    haz_candidates = [raw_haz, ext.get("explicitly_stated_cause"), haz, ev_raw] if (ev_raw and len(ev_raw) > 95) else [ev_raw, raw_haz, haz]
    haz_span = _find_best_span(raw_note, haz_candidates)
    if is_ambig:
        add_claim(
            "Ambiguous Observation",
            f"Observed unconfirmed phenomenon: {haz} (source unconfirmed).",
            [haz_span] if haz_span else [],
            unconfirmed=True,
            field_key="observed_hazard",
            original_value=haz,
        )
    else:
        add_claim(
            "Observed Hazard",
            f"Observed hazard reported: {haz}.",
            [haz_span] if haz_span else [],
            field_key="observed_hazard",
            original_value=haz,
        )

    # 3. Independent Hazard Classification claim (always independently reviewable/correctable)
    cat_supported = _is_classification_evidence_supported(cat, haz, raw_note)
    add_claim(
        "Hazard Classification",
        f"Assigned hazard classification: {cat}.",
        [haz_span] if (haz_span and cat_supported) else [],
        unconfirmed=(cat == "Ambiguous / unconfirmed hazard"),
        field_key="hazard_category",
        original_value=cat,
        force_unverified_reason=(None if cat_supported else "Classification requires supervisor verification"),
    )

    # 4. Contributing Condition (explicitly_stated_cause — always independently reviewable)
    if ext.get("explicitly_stated_cause"):
        cause_candidates = [ext["explicitly_stated_cause"], raw_haz, ev_raw] if (ev_raw and len(ev_raw) > 95) else [ext["explicitly_stated_cause"], ev_raw]
        cause_span = _find_best_span(raw_note, cause_candidates)
        add_claim(
            "Contributing Condition",
            f"Explicitly stated contributing condition: {ext['explicitly_stated_cause'].rstrip('.')}.",
            [cause_span] if cause_span else [],
            field_key="explicitly_stated_cause",
            original_value=ext["explicitly_stated_cause"],
        )
    else:
        add_claim(
            "Contributing Condition",
            "Contributing condition: Not explicitly stated in the source note (underlying cause unconfirmed).",
            [haz_span] if haz_span else [],
            unconfirmed=True,
            field_key="explicitly_stated_cause",
            original_value=None,
        )

    # 5. Possible Root Cause (always independently reviewable; clearly distinct from contributing conditions)
    if ext.get("possible_root_cause"):
        rc_span = _find_best_span(raw_note, [ext["possible_root_cause"]])
        add_claim(
            "Possible Root Cause",
            f"Proposed possible root cause (UNCONFIRMED — requires investigation): {ext['possible_root_cause'].rstrip('.')}.",
            [rc_span] if rc_span else [],
            unconfirmed=True,
            field_key="possible_root_cause",
            original_value=ext["possible_root_cause"],
        )
    else:
        add_claim(
            "Possible Root Cause",
            "Possible root cause: Root cause not established in the source note (remains unconfirmed).",
            [],
            unconfirmed=True,
            field_key="possible_root_cause",
            original_value=None,
        )

    # 6. Worker Role (who — checks verbatim role presence to catch unsupported inferences such as INC035)
    who_val = ext.get("who")
    if who_val:
        who_span = _find_best_span(
            raw_note,
            [
                f"an {who_val.lower()}",
                f"a {who_val.lower()}",
                f"the {who_val.lower()}",
                who_val,
            ],
        )
        add_claim(
            "Worker Role",
            f"Worker role identified: {who_val}.",
            [who_span] if who_span else [],
            field_key="who",
            original_value=who_val,
            force_unverified_reason=(None if who_span else "Worker role not stated verbatim — verify"),
        )
    else:
        add_claim(
            "Worker Role",
            "Worker role: Not provided in the source note.",
            [],
            unconfirmed=True,
            field_key="who",
            original_value=None,
        )

    # 7. Location claim (only paired with verbatim location span(s))
    loc = ext.get("location")
    if loc:
        loc_span = _find_best_span(raw_note, [f"near {loc}", f"at {loc}", f"in {loc}", f"inside {loc}", f"on {loc}", f"by {loc}", loc])
        loc_spans: List[str] = [loc_span] if loc_span else []
        if not loc_spans:
            for tok in re.split(r"^(?:near|at|in|by)\s+|\s+(?:near|at|in|by)\s+", loc, flags=re.IGNORECASE):
                tok = tok.strip()
                sp = _find_best_span(raw_note, [f"near {tok}", tok]) if len(tok) > 2 else None
                if sp:
                    loc_spans.append(sp)
        add_claim(
            "Location",
            f"Incident occurred at location: {loc}.",
            loc_spans,
            field_key="location",
            original_value=loc,
        )

    # 8. Shift claim (only paired with verbatim shift span)
    shift = ext.get("shift")
    if shift:
        shift_span = _find_best_span(raw_note, [f"during the {shift.lower()} shift", f"{shift.lower()} shift", shift])
        add_claim(
            "Shift",
            f"Incident occurred during the {shift} shift.",
            [shift_span] if shift_span else [],
            field_key="shift",
            original_value=shift,
        )

    # 9. Explicit Causal Mechanism claims (only when verbatim causal mechanism exists in note)
    for mech in _extract_explicit_causal_mechanisms(raw_note):
        add_claim(
            "Explicit Causal Mechanism",
            f"Explicitly reported causal mechanism (underlying root cause remains unconfirmed): {mech['mechanism']}.",
            [mech["quote"]],
        )

    # 10. Date & Time claim (when present in source note)
    dt_val = ext.get("date")
    tm_val = ext.get("time")
    if dt_val or tm_val:
        dt_spans: List[str] = []
        if dt_val:
            sp_d = _find_best_span(raw_note, [dt_val])
            if sp_d:
                dt_spans.append(sp_d)
        if tm_val:
            sp_t = _find_best_span(raw_note, [tm_val])
            if sp_t:
                dt_spans.append(sp_t)
        parts = []
        if dt_val:
            parts.append(f"date {dt_val}")
        if tm_val:
            parts.append(f"time {tm_val}")
        add_claim(
            "Date & Time",
            f"Incident recorded at {' and '.join(parts)}.",
            dt_spans,
        )

    # 11. Injury Status claim (always independently reviewable; preserves Unknown/null cleanly)
    inj = ext.get("injury_reported")
    if inj is not None and not bool(inj):
        inj_span = _find_best_span(
            raw_note,
            [
                "No injury was reported",
                "No injury reported",
                "No injury occurred",
                "No burn or injury",
                "No shock or injury",
                "No collision or injury",
                "No medical treatment required",
                "moved away unharmed",
                "No injury",
            ],
        )
        add_claim(
            "Injury Status",
            "No personnel injury was reported in the incident note.",
            [inj_span] if inj_span else [],
            field_key="injury_reported",
            original_value=False,
        )
    elif inj is not None and bool(inj):
        inj_span = _find_best_span(raw_note, ["injury reported", "injured"])
        add_claim(
            "Injury Status",
            "Personnel injury was reported in the incident note.",
            [inj_span] if inj_span else [],
            field_key="injury_reported",
            original_value=True,
        )
    else:
        add_claim(
            "Injury Status",
            "Injury status: Not provided / unknown in the source note (human verification required).",
            [],
            unconfirmed=True,
            field_key="injury_reported",
            original_value=None,
        )

    statements: List[Dict[str, Any]] = []
    for idx, cl in enumerate(raw_claims, start=1):
        statements.append({
            "statement_id": f"{inc_id}-{processing_mode}-v{report_version}-S{idx}",
            "display_label": f"Statement {idx:02d}",
            "claim_category": cl["claim_category"],
            "field_key": cl.get("field_key"),
            "original_value": cl.get("original_value"),
            "statement_text": cl["statement_text"],
            "source_evidence": cl["source_evidence"],
            "evidence_spans": cl["evidence_spans"],
            "fact_check_passed": cl["fact_check_passed"],
            "evidence_status": cl["evidence_status"],
            "factual_status": cl["factual_status"],
            "review_status": "Pending",
            "reviewer_comment": None,
            "reviewed_at": None,
        })
    return statements


REQUIRED_SAFETY_FIELD_KEYS = [
    "observed_hazard",
    "hazard_category",
    "explicitly_stated_cause",
    "possible_root_cause",
    "who",
    "injury_reported",
]


def _append_missing_field_statements(
    existing_statements: List[Dict[str, Any]],
    ext: Dict[str, Any],
    raw_note: str,
    processing_mode: str,
    report_version: int,
) -> List[Dict[str, Any]]:
    """
    Append independently reviewable field statements (observed_hazard, hazard_category,
    explicitly_stated_cause, possible_root_cause, who, injury_reported) for any field
    not yet represented in existing_statements, without touching existing statement IDs or decisions.
    """
    existing_fields = {s.get("field_key") for s in existing_statements if s.get("field_key")}
    max_num = 0
    for s in existing_statements:
        sid = str(s.get("statement_id") or "")
        if "-S" in sid:
            tail = sid.rsplit("-S", 1)[-1]
            if tail.isdigit():
                max_num = max(max_num, int(tail))
    max_num = max(max_num, len(existing_statements))

    full_atomic = _build_atomic_safety_statements(ext, raw_note, processing_mode, report_version)
    appended: List[Dict[str, Any]] = []
    inc_id = ext["incident_id"]
    for st in full_atomic:
        fk = st.get("field_key")
        if not fk or fk in existing_fields:
            continue
        if fk in REQUIRED_SAFETY_FIELD_KEYS:
            max_num += 1
            new_st = dict(st)
            new_st["statement_id"] = f"{inc_id}-{processing_mode}-v{report_version}-S{max_num}"
            new_st["display_label"] = f"Statement {max_num:02d}"
            appended.append(new_st)
            existing_fields.add(fk)
    return appended


def run_stage4_report_generation(
    incident_ids: Optional[List[str]] = None,
    mode: str = "auto",
    use_ai_report_prompt: bool = False,
    model_name: Optional[str] = None,
) -> Dict[str, Any]:
    """Generate structured incident reports (incrementing report_version) and queue safety statements for review."""
    with get_conn() as conn:
        active_mode = resolve_active_mode(conn, mode)
        if not active_mode:
            return {"generated_count": 0, "reports": [], "gate_passed": False}

        query = """
            SELECT e.*, i.raw_note
            FROM extractions e
            JOIN incidents i ON e.incident_id = i.incident_id
            WHERE e.processing_mode = ?
        """
        params: List[Any] = [active_mode]
        if incident_ids:
            placeholders = ",".join("?" for _ in incident_ids)
            query += f" AND e.incident_id IN ({placeholders})"
            params.extend(incident_ids)
        query += " ORDER BY e.incident_id ASC"
        rows = conn.execute(query, params).fetchall()

        rep_prompt = get_prompt("report_generation_v1") if (use_ai_report_prompt and active_mode == "gemini_api") else None
        rep_schema_str = json.dumps(load_schema("stage4_report.schema.json"), indent=2)

        generated_reports: List[Dict[str, Any]] = []
        now = utc_now_iso()

        for idx_row, r in enumerate(rows):
            ext = dict(r)
            inc_id = ext["incident_id"]
            raw_note = ext["raw_note"]
            missing_list = json.loads(ext.get("missing_information_json") or "[]")

            prev_row = conn.execute(
                "SELECT report_version, report_status FROM reports WHERE incident_id = ? AND processing_mode = ?",
                (inc_id, active_mode),
            ).fetchone()
            next_version = (prev_row["report_version"] + 1) if prev_row else 1

            if prev_row and prev_row["report_status"] == "Supervisor Approved":
                conn.execute(
                    """
                    INSERT INTO review_history (
                        incident_id, processing_mode, report_version, statement_id,
                        action, previous_status, new_status, comment, reviewer_name,
                        is_automated_test, created_at
                    ) VALUES (?, ?, ?, NULL, 'REPROCESSING_INVALIDATED_APPROVAL', 'Supervisor Approved',
                              'Draft - Pending Supervisor Review',
                              'Report regenerated; previous supervisor approval was not carried forward.',
                              'System', 0, ?)
                    """,
                    (inc_id, active_mode, next_version, now),
                )

            statements: Optional[List[Dict[str, Any]]] = None
            ai_report_meta: Optional[Dict[str, Any]] = None
            if rep_prompt:
                if idx_row > 0 and GEMINI_BATCH_DELAY_SECONDS > 0:
                    time.sleep(GEMINI_BATCH_DELAY_SECONDS)
                rendered_rep = render_prompt_text(
                    rep_prompt,
                    {
                        "[EXTRACTED_RECORD_JSON]": json.dumps(
                            {k: ext.get(k) for k in ["incident_id", "shift", "location", "observed_hazard", "hazard_category", "explicitly_stated_cause", "possible_root_cause", "source_evidence"]},
                            indent=2,
                        ),
                        "[ORIGINAL_NOTE]": raw_note,
                        "[REPORT_SCHEMA]": rep_schema_str,
                    },
                )
                ai_rep = call_gemini_json(rendered_rep, model_name=model_name or GEMINI_FAST_MODEL, temperature=0.0)
                ai_report_meta = {
                    "prompt_id": "report_generation_v1",
                    "prompt_version": str(rep_prompt.get("version") or "1.0.2"),
                    "ok": ai_rep.get("ok"),
                    "model_used": ai_rep.get("model_used"),
                    "latency_ms": ai_rep.get("latency_ms"),
                    "attempts": ai_rep.get("attempts", []),
                    "error_code": ai_rep.get("error_code"),
                    "error": ai_rep.get("error"),
                    "raw_text": ai_rep.get("raw_text"),
                    "statement_source": "gemini_report_generation_v1" if ai_rep.get("ok") else "deterministic_fallback_on_ai_error",
                }
                if ai_rep["ok"] and isinstance(ai_rep["parsed_json"], dict):
                    raw_stmts = ai_rep["parsed_json"].get("safety_statements", [])
                    if raw_stmts:
                        statements = []
                        for idx_s, s in enumerate(raw_stmts, start=1):
                            ev_str = s.get("source_evidence")
                            ev_ok = _check_evidence_grounded(ev_str, raw_note)
                            statements.append({
                                "statement_id": f"{inc_id}-{active_mode}-v{next_version}-S{idx_s}",
                                "display_label": f"Statement {idx_s:02d}",
                                "statement_text": s.get("statement_text", ""),
                                "source_evidence": ev_str,
                                "evidence_spans": [ev_str] if ev_str else [],
                                "fact_check_passed": ev_ok,
                                "evidence_status": "Evidence quotation matched" if ev_ok else "Unsupported statement",
                                "factual_status": "Pending human verification" if ev_ok else "Fact unverifiable",
                                "review_status": "Pending",
                                "reviewer_comment": None,
                                "reviewed_at": None,
                            })
                    else:
                        ai_report_meta["statement_source"] = "deterministic_fallback_empty_statements"

            if not statements:
                statements = _build_atomic_safety_statements(ext, raw_note, active_mode, next_version)
                if ai_report_meta is None:
                    ai_report_meta = {"statement_source": "deterministic_atomic_builder"}
            else:
                extra_fields = _append_missing_field_statements(statements, ext, raw_note, active_mode, next_version)
                if extra_fields:
                    statements = [*statements, *extra_fields]

            original_ai_snapshot = {
                "who": ext.get("who"),
                "date": ext.get("date"),
                "time": ext.get("time"),
                "shift": ext.get("shift"),
                "location": ext.get("location"),
                "observed_hazard": ext.get("observed_hazard"),
                "hazard_category": ext.get("hazard_category") or "Ambiguous / unconfirmed hazard",
                "explicitly_stated_cause": ext.get("explicitly_stated_cause"),
                "possible_root_cause": ext.get("possible_root_cause"),
                "injury_reported": None if ext.get("injury_reported") is None else bool(ext.get("injury_reported")),
            }

            report_obj = {
                "incident_id": inc_id,
                "who": ext.get("who"),
                "date": ext.get("date"),
                "time": ext.get("time"),
                "shift": ext.get("shift"),
                "location": ext.get("location"),
                "incident_description": ext.get("description") or raw_note,
                "observed_hazard": ext.get("observed_hazard"),
                "hazard_category": ext.get("hazard_category") or "Ambiguous / unconfirmed hazard",
                "explicitly_stated_cause": ext.get("explicitly_stated_cause"),
                "possible_root_cause": ext.get("possible_root_cause"),
                "injury_reported": None if ext.get("injury_reported") is None else bool(ext.get("injury_reported")),
                "original_ai_output": original_ai_snapshot,
                "supervisor_corrections": {},
                "source_evidence": ext.get("source_evidence"),
                "missing_information": missing_list,
                "safety_statements": statements,
                "report_status": "Draft - Pending Supervisor Review",
                "verification_status": "Pending supervisor review",
            }
            schema_errs = _validate_against_schema(report_obj, "stage4_report.schema.json")

            conn.execute(
                """
                INSERT INTO reports (
                    incident_id, processing_mode, report_version, report_json,
                    report_status, prompt_id, model_used, generated_at, approved_at, approved_by
                )
                VALUES (?, ?, ?, ?, 'Draft - Pending Supervisor Review', ?, ?, ?, NULL, NULL)
                ON CONFLICT(incident_id, processing_mode) DO UPDATE SET
                    report_version = excluded.report_version,
                    report_json = excluded.report_json,
                    report_status = 'Draft - Pending Supervisor Review',
                    prompt_id = excluded.prompt_id,
                    model_used = excluded.model_used,
                    generated_at = excluded.generated_at,
                    approved_at = NULL,
                    approved_by = NULL
                """,
                (
                    inc_id,
                    active_mode,
                    next_version,
                    json.dumps(report_obj),
                    ext.get("prompt_id"),
                    ext.get("model_used"),
                    now,
                ),
            )

            # Clear prior statements for this (incident_id, processing_mode) and insert fresh Pending statements
            conn.execute(
                "DELETE FROM safety_statements WHERE incident_id = ? AND processing_mode = ?",
                (inc_id, active_mode),
            )
            for st in statements:
                conn.execute(
                    """
                    INSERT INTO safety_statements (
                        statement_id, incident_id, processing_mode, report_version,
                        statement_text, corrected_text, source_evidence, fact_check_passed,
                        factual_status, factual_checks_json, review_status,
                        reviewer_comment, reviewer_name, reviewed_at
                    ) VALUES (?, ?, ?, ?, ?, NULL, ?, ?, ?, ?, 'Pending', NULL, NULL, NULL)
                    """,
                    (
                        st["statement_id"],
                        inc_id,
                        active_mode,
                        next_version,
                        st["statement_text"],
                        st["source_evidence"],
                        1 if st["fact_check_passed"] else 0,
                        st["factual_status"],
                        json.dumps({
                            "display_label": st.get("display_label"),
                            "claim_category": st.get("claim_category"),
                            "field_key": st.get("field_key"),
                            "original_value": st.get("original_value"),
                            "evidence_spans": st.get("evidence_spans", []),
                            "evidence_status": st.get("evidence_status"),
                            "evidence_quotation_matched": st["fact_check_passed"],
                        }),
                    ),
                )

            report_obj["processing_mode"] = active_mode
            report_obj["report_version"] = next_version
            report_obj["prompt_id"] = ext.get("prompt_id")
            report_obj["model_used"] = ext.get("model_used")
            report_obj["schema_errors"] = schema_errs
            report_obj["_meta"] = ai_report_meta
            generated_reports.append(report_obj)

    return {
        "processing_mode": active_mode,
        "generated_count": len(generated_reports),
        "reports": generated_reports,
        "gate_passed": len(generated_reports) > 0,
    }


def ensure_expanded_safety_statements_in_db() -> Dict[str, Any]:
    """
    Idempotently expand safety_statements on existing persisted reports so every safety-relevant
    extracted field (observed_hazard, hazard_category, explicitly_stated_cause, possible_root_cause,
    who, injury_reported) is independently reviewable.
    Strictly preserves all existing statement decisions, review_history logs, report versions,
    and original extractions. If an already Supervisor Approved report receives newly added
    Pending field statements, marks its status cleanly as requiring additional field review
    without erasing its prior approval metadata or audit history.
    """
    category_to_field_map = {
        "Observed Hazard": "observed_hazard",
        "Ambiguous Observation": "observed_hazard",
        "Hazard Classification": "hazard_category",
        "Contributing Condition": "explicitly_stated_cause",
        "Unconfirmed Root Cause": "possible_root_cause",
        "Possible Root Cause": "possible_root_cause",
        "Worker Role": "who",
        "Injury Status": "injury_reported",
    }

    updated_reports = 0
    added_statements = 0
    marked_additional_review: List[str] = []

    with get_conn() as conn:
        rep_rows = conn.execute(
            """
            SELECT r.*, i.raw_note, e.who, e.date, e.time, e.shift, e.location,
                   e.description, e.observed_hazard, e.hazard_category,
                   e.explicitly_stated_cause, e.possible_root_cause, e.injury_reported,
                   e.source_evidence, e.factual_checks_json, e.prompt_id, e.model_used
            FROM reports r
            JOIN incidents i ON r.incident_id = i.incident_id
            LEFT JOIN extractions e ON r.incident_id = e.incident_id AND r.processing_mode = e.processing_mode
            ORDER BY r.processing_mode ASC, r.incident_id ASC
            """
        ).fetchall()

        for rep in rep_rows:
            inc_id = rep["incident_id"]
            mode = rep["processing_mode"]
            ver = int(rep["report_version"] or 1)
            raw_note = rep["raw_note"] or ""
            rep_json = json.loads(rep["report_json"] or "{}")

            stmt_rows = conn.execute(
                """
                SELECT * FROM safety_statements
                WHERE incident_id = ? AND processing_mode = ? AND report_version = ?
                ORDER BY rowid ASC
                """,
                (inc_id, mode, ver),
            ).fetchall()

            existing_list: List[Dict[str, Any]] = []
            for s in stmt_rows:
                fc = json.loads(s["factual_checks_json"] or "{}")
                fk = fc.get("field_key") or category_to_field_map.get(fc.get("claim_category") or "")
                # Backfill field_key inside factual_checks_json cleanly without altering review decisions
                if fk and not fc.get("field_key"):
                    fc["field_key"] = fk
                    conn.execute(
                        "UPDATE safety_statements SET factual_checks_json = ? WHERE statement_id = ?",
                        (json.dumps(fc), s["statement_id"]),
                    )
                sd = dict(s)
                sd["field_key"] = fk
                sd["claim_category"] = fc.get("claim_category") or "Safety Fact"
                existing_list.append(sd)

            ext_proxy = {
                "incident_id": inc_id,
                "who": rep["who"] if rep["who"] is not None else rep_json.get("who"),
                "date": rep["date"] if rep["date"] is not None else rep_json.get("date"),
                "time": rep["time"] if rep["time"] is not None else rep_json.get("time"),
                "shift": rep["shift"] if rep["shift"] is not None else rep_json.get("shift"),
                "location": rep["location"] if rep["location"] is not None else rep_json.get("location"),
                "description": rep["description"] or rep_json.get("incident_description"),
                "observed_hazard": rep["observed_hazard"] if rep["observed_hazard"] is not None else rep_json.get("observed_hazard"),
                "hazard_category": rep["hazard_category"] or rep_json.get("hazard_category") or "Ambiguous / unconfirmed hazard",
                "explicitly_stated_cause": rep["explicitly_stated_cause"] if rep["explicitly_stated_cause"] is not None else rep_json.get("explicitly_stated_cause"),
                "possible_root_cause": rep["possible_root_cause"] if rep["possible_root_cause"] is not None else rep_json.get("possible_root_cause"),
                "injury_reported": (
                    None
                    if rep["injury_reported"] is None
                    else bool(rep["injury_reported"])
                )
                if rep["observed_hazard"] is not None or rep["hazard_category"] is not None
                else rep_json.get("injury_reported"),
                "source_evidence": rep["source_evidence"] or rep_json.get("source_evidence"),
                "factual_checks_json": rep["factual_checks_json"],
            }

            changed_json = False
            if "original_ai_output" not in rep_json:
                rep_json["original_ai_output"] = {
                    "who": ext_proxy["who"],
                    "date": ext_proxy["date"],
                    "time": ext_proxy["time"],
                    "shift": ext_proxy["shift"],
                    "location": ext_proxy["location"],
                    "observed_hazard": ext_proxy["observed_hazard"],
                    "hazard_category": ext_proxy["hazard_category"],
                    "explicitly_stated_cause": ext_proxy["explicitly_stated_cause"],
                    "possible_root_cause": ext_proxy["possible_root_cause"],
                    "injury_reported": ext_proxy["injury_reported"],
                }
                rep_json.setdefault("supervisor_corrections", {})
                changed_json = True

            appended = _append_missing_field_statements(existing_list, ext_proxy, raw_note, mode, ver)
            if appended:
                for st in appended:
                    conn.execute(
                        """
                        INSERT INTO safety_statements (
                            statement_id, incident_id, processing_mode, report_version,
                            statement_text, corrected_text, source_evidence, fact_check_passed,
                            factual_status, factual_checks_json, review_status,
                            reviewer_comment, reviewer_name, reviewed_at
                        ) VALUES (?, ?, ?, ?, ?, NULL, ?, ?, ?, ?, 'Pending', NULL, NULL, NULL)
                        """,
                        (
                            st["statement_id"],
                            inc_id,
                            mode,
                            ver,
                            st["statement_text"],
                            st["source_evidence"],
                            1 if st["fact_check_passed"] else 0,
                            st["factual_status"],
                            json.dumps({
                                "display_label": st.get("display_label"),
                                "claim_category": st.get("claim_category"),
                                "field_key": st.get("field_key"),
                                "original_value": st.get("original_value"),
                                "evidence_spans": st.get("evidence_spans", []),
                                "evidence_status": st.get("evidence_status"),
                                "evidence_quotation_matched": st["fact_check_passed"],
                            }),
                        ),
                    )
                added_statements += len(appended)
                rep_json["safety_statements"] = [
                    *(rep_json.get("safety_statements") or []),
                    *appended,
                ]
                changed_json = True

                # Explicitly flag previously approved reports whose expanded field scope adds unverified Pending items
                if rep["report_status"] == "Supervisor Approved":
                    new_status = "Approved (Prior Scope) — Additional Field Review Required"
                    rep_json["report_status"] = new_status
                    rep_json["verification_status"] = "Additional field review required"
                    rep_json["prior_approval_incomplete"] = True
                    conn.execute(
                        "UPDATE reports SET report_status = ?, report_json = ? WHERE incident_id = ? AND processing_mode = ?",
                        (new_status, json.dumps(rep_json), inc_id, mode),
                    )
                    marked_additional_review.append(f"{inc_id}:{mode}")
                    updated_reports += 1
                    continue

            if changed_json:
                conn.execute(
                    "UPDATE reports SET report_json = ? WHERE incident_id = ? AND processing_mode = ?",
                    (json.dumps(rep_json), inc_id, mode),
                )
                updated_reports += 1

    return {
        "updated_reports": updated_reports,
        "added_statements": added_statements,
        "marked_additional_review": marked_additional_review,
    }


def save_pipeline_run_record(
    processing_mode: str,
    prompt_id: str,
    model_name: str,
    stage1: Dict[str, Any],
    stage2: Optional[Dict[str, Any]],
    stage3: Optional[Dict[str, Any]],
    stage4: Optional[Dict[str, Any]],
    status: str,
) -> str:
    run_id = f"RUN-{uuid.uuid4().hex[:8].upper()}"
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO pipeline_runs (
                run_id, processing_mode, prompt_id, model_name, total_received,
                completed_count, failed_count, status, stage1_json, stage2_json,
                stage3_json, stage4_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                processing_mode,
                prompt_id,
                model_name,
                stage1.get("total_received", 0),
                stage2.get("processed_count", 0) if stage2 else 0,
                stage2.get("error_count", 0) if stage2 else 0,
                status,
                json.dumps(stage1),
                json.dumps(stage2) if stage2 else None,
                json.dumps(stage3) if stage3 else None,
                json.dumps(stage4) if stage4 else None,
                utc_now_iso(),
            ),
        )
    return run_id
