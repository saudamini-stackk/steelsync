"""
Gemini API client and explicit deterministic rule-based baseline.

IMPORTANT RESPONSIBLE-AI CONTRACT:
- Gemini API outputs are only returned when a real GEMINI_API_KEY is configured and the API succeeds.
- Deterministic baseline outputs are NEVER presented as AI responses; they are explicitly tagged
  with `processing_mode="deterministic_non_ai"` and `is_ai=False`.
"""

import json
import random
import re
import time
from typing import Any, Dict, List, Optional, Tuple

from .config import (
    BASE_DIR,
    GEMINI_API_KEY,
    GEMINI_FAST_MODEL,
    GEMINI_FAST_TIMEOUT_SECONDS,
    GEMINI_REASONING_MODEL,
    GEMINI_REASONING_TIMEOUT_SECONDS,
    is_gemini_configured,
    is_public_demo_mode,
)


def _strip_json_fences(raw_text: str) -> str:
    text = raw_text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _parse_retry_after_seconds(exc: Exception, default_wait: float) -> float:
    """Extract Retry-After / retryDelay seconds cleanly, clamped safely between 1s and 40s."""
    headers = getattr(getattr(exc, "response", None), "headers", None) or {}
    ra = headers.get("retry-after") or headers.get("Retry-After")
    if ra:
        try:
            return max(1.0, min(40.0, float(ra)))
        except ValueError:
            pass
    msg = str(exc)
    for pat in [r"retry(?:\s+in)?\s+(\d+(?:\.\d+)?)\s*s", r"retryDelay['\"]?\s*:\s*['\"]?(\d+(?:\.\d+)?)s?"]:
        m = re.search(pat, msg, flags=re.IGNORECASE)
        if m:
            try:
                return max(1.0, min(40.0, float(m.group(1))))
            except ValueError:
                pass
    return max(1.0, min(40.0, default_wait))


def call_gemini_json(
    prompt_text: str,
    model_name: Optional[str] = None,
    temperature: float = 0.0,
    max_retries: int = 2,
    timeout_seconds: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Execute a structured JSON call against the Google Gemini API using google-genai.
    Applies model-appropriate HTTP timeouts (milliseconds in types.HttpOptions), bounded
    exponential backoff with jitter + Retry-After support (max 2 retries) for transient
    429/503/timeout/invalid-JSON errors, explicit auth/404 handling, and per-attempt logging
    without silent model substitution or fallback to deterministic output.
    """
    target_model = model_name or GEMINI_FAST_MODEL
    if timeout_seconds is not None:
        effective_timeout = float(timeout_seconds)
    elif target_model != GEMINI_FAST_MODEL:
        effective_timeout = GEMINI_REASONING_TIMEOUT_SECONDS
    else:
        effective_timeout = GEMINI_FAST_TIMEOUT_SECONDS

    attempts: List[Dict[str, Any]] = []

    if is_public_demo_mode():
        return {
            "ok": False,
            "is_ai": True,
            "error_code": "PUBLIC_DEMO_READONLY",
            "error": "Live Gemini API calls are disabled in read-only Public Demo mode.",
            "model_used": target_model,
            "latency_ms": 0.0,
            "timeout_seconds": effective_timeout,
            "raw_text": None,
            "parsed_json": None,
            "usage": None,
            "attempt_count": 0,
            "attempts": attempts,
        }

    if not is_gemini_configured():
        return {
            "ok": False,
            "is_ai": True,
            "error_code": "API_KEY_NOT_CONFIGURED",
            "error": (
                "GEMINI_API_KEY is not configured in the root .env file. "
                "Copy .env.example to .env and add your Google AI Studio API key to run live Gemini calls."
            ),
            "model_used": target_model,
            "latency_ms": 0.0,
            "timeout_seconds": effective_timeout,
            "raw_text": None,
            "parsed_json": None,
            "usage": None,
            "attempt_count": 0,
            "attempts": attempts,
        }

    from google import genai
    from google.genai import types

    client = genai.Client(
        api_key=GEMINI_API_KEY,
        http_options=types.HttpOptions(timeout=int(effective_timeout * 1000)),
    )
    last_error: Dict[str, Any] = {}
    bounded_max_retries = max(0, min(2, int(max_retries)))

    for attempt in range(bounded_max_retries + 1):
        started = time.perf_counter()
        try:
            response = client.models.generate_content(
                model=target_model,
                contents=prompt_text,
                config=types.GenerateContentConfig(
                    temperature=temperature,
                    response_mime_type="application/json",
                ),
            )
            latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
            raw_text = response.text or ""
            um = getattr(response, "usage_metadata", None)
            usage = (
                {
                    "prompt_token_count": getattr(um, "prompt_token_count", None),
                    "candidates_token_count": getattr(um, "candidates_token_count", None),
                    "total_token_count": getattr(um, "total_token_count", None),
                }
                if um is not None
                else None
            )
            cleaned = _strip_json_fences(raw_text)
            try:
                parsed = json.loads(cleaned)
                attempts.append({
                    "attempt": attempt + 1,
                    "ok": True,
                    "error_code": None,
                    "http_status": 200,
                    "latency_ms": latency_ms,
                    "retry_delay_s": None,
                    "error": None,
                })
                return {
                    "ok": True,
                    "is_ai": True,
                    "error_code": None,
                    "error": None,
                    "model_used": target_model,
                    "latency_ms": latency_ms,
                    "timeout_seconds": effective_timeout,
                    "raw_text": raw_text,
                    "parsed_json": parsed,
                    "usage": usage,
                    "attempt_count": len(attempts),
                    "attempts": attempts,
                }
            except json.JSONDecodeError as je:
                delay_s = round(min(15.0, (0.6 * (2 ** attempt)) + random.uniform(0.05, 0.3)), 2) if attempt < bounded_max_retries else None
                attempts.append({
                    "attempt": attempt + 1,
                    "ok": False,
                    "error_code": "INVALID_JSON",
                    "http_status": 200,
                    "latency_ms": latency_ms,
                    "retry_delay_s": delay_s,
                    "error": f"Model returned invalid JSON: {je}",
                })
                last_error = {
                    "ok": False,
                    "is_ai": True,
                    "error_code": "INVALID_JSON",
                    "error": f"Model returned invalid JSON: {je}",
                    "model_used": target_model,
                    "latency_ms": latency_ms,
                    "timeout_seconds": effective_timeout,
                    "raw_text": raw_text,
                    "parsed_json": None,
                    "usage": usage,
                    "attempt_count": len(attempts),
                    "attempts": list(attempts),
                }
                if attempt < bounded_max_retries and delay_s is not None:
                    time.sleep(delay_s)
                    continue
                return last_error
        except Exception as exc:
            latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
            msg = str(exc)
            lower_msg = msg.lower()
            if "api_key" in lower_msg or "api key" in lower_msg or "401" in msg:
                attempts.append({
                    "attempt": attempt + 1,
                    "ok": False,
                    "error_code": "INVALID_API_KEY",
                    "http_status": 401,
                    "latency_ms": latency_ms,
                    "retry_delay_s": None,
                    "error": msg,
                })
                return {
                    "ok": False,
                    "is_ai": True,
                    "error_code": "INVALID_API_KEY",
                    "error": f"Gemini API authentication failed: {msg}",
                    "model_used": target_model,
                    "latency_ms": latency_ms,
                    "timeout_seconds": effective_timeout,
                    "raw_text": None,
                    "parsed_json": None,
                    "usage": None,
                    "attempt_count": len(attempts),
                    "attempts": attempts,
                }
            if "403" in msg or "permission_denied" in lower_msg or "permission denied" in lower_msg:
                attempts.append({
                    "attempt": attempt + 1,
                    "ok": False,
                    "error_code": "PERMISSION_DENIED",
                    "http_status": 403,
                    "latency_ms": latency_ms,
                    "retry_delay_s": None,
                    "error": msg,
                })
                return {
                    "ok": False,
                    "is_ai": True,
                    "error_code": "PERMISSION_DENIED",
                    "error": f"Gemini API permission denied (403): {msg}",
                    "model_used": target_model,
                    "latency_ms": latency_ms,
                    "timeout_seconds": effective_timeout,
                    "raw_text": None,
                    "parsed_json": None,
                    "usage": None,
                    "attempt_count": len(attempts),
                    "attempts": attempts,
                }
            if "404" in msg or "not found" in lower_msg or "not supported" in lower_msg:
                attempts.append({
                    "attempt": attempt + 1,
                    "ok": False,
                    "error_code": "MODEL_UNAVAILABLE",
                    "http_status": 404,
                    "latency_ms": latency_ms,
                    "retry_delay_s": None,
                    "error": msg,
                })
                return {
                    "ok": False,
                    "is_ai": True,
                    "error_code": "MODEL_UNAVAILABLE",
                    "error": f"Model '{target_model}' unavailable on configured tier: {msg}",
                    "model_used": target_model,
                    "latency_ms": latency_ms,
                    "timeout_seconds": effective_timeout,
                    "raw_text": None,
                    "parsed_json": None,
                    "usage": None,
                    "attempt_count": len(attempts),
                    "attempts": attempts,
                }
            is_timeout = isinstance(exc, TimeoutError) or "timed out" in lower_msg or "timeout" in lower_msg or "deadline_exceeded" in lower_msg
            if is_timeout:
                delay_s = round(min(15.0, (1.5 * (2 ** attempt)) + random.uniform(0.1, 0.5)), 2) if attempt < bounded_max_retries else None
                attempts.append({
                    "attempt": attempt + 1,
                    "ok": False,
                    "error_code": "API_TIMEOUT",
                    "http_status": 504,
                    "latency_ms": latency_ms,
                    "retry_delay_s": delay_s,
                    "error": msg,
                })
                last_error = {
                    "ok": False,
                    "is_ai": True,
                    "error_code": "API_TIMEOUT",
                    "error": f"Gemini API request timed out after {effective_timeout}s: {msg}",
                    "model_used": target_model,
                    "latency_ms": latency_ms,
                    "timeout_seconds": effective_timeout,
                    "raw_text": None,
                    "parsed_json": None,
                    "usage": None,
                    "attempt_count": len(attempts),
                    "attempts": list(attempts),
                }
                if attempt < bounded_max_retries and delay_s is not None:
                    time.sleep(delay_s)
                    continue
                return last_error

            is_rate = "429" in msg or "quota" in lower_msg or "rate" in lower_msg or "resource_exhausted" in lower_msg
            is_503 = "503" in msg or "unavailable" in lower_msg or "high demand" in lower_msg or "overloaded" in lower_msg
            is_conn_reset = any(k in lower_msg for k in ("connection reset", "broken pipe", "remoteprotocolerror", "unexpected eof", "connection aborted"))
            err_code = "RATE_LIMIT" if is_rate else ("SERVICE_UNAVAILABLE" if is_503 else ("TRANSIENT_NETWORK_ERROR" if is_conn_reset else "API_ERROR"))
            http_status = 429 if is_rate else (503 if is_503 else None)
            is_daily_quota = is_rate and any(k in lower_msg for k in ("perday", "per_day", "requests per day", "daily limit"))
            delay_s = None
            if (is_rate or is_503 or is_conn_reset) and not is_daily_quota and attempt < bounded_max_retries:
                backoff = min(15.0, (2.0 * (2 ** attempt)) + random.uniform(0.15, 0.75))
                delay_s = round(_parse_retry_after_seconds(exc, default_wait=backoff), 2)

            attempts.append({
                "attempt": attempt + 1,
                "ok": False,
                "error_code": err_code,
                "http_status": http_status,
                "latency_ms": latency_ms,
                "retry_delay_s": delay_s,
                "error": msg,
            })
            last_error = {
                "ok": False,
                "is_ai": True,
                "error_code": err_code,
                "daily_quota_exhausted": is_daily_quota,
                "error": msg,
                "model_used": target_model,
                "latency_ms": latency_ms,
                "timeout_seconds": effective_timeout,
                "raw_text": None,
                "parsed_json": None,
                "usage": None,
                "attempt_count": len(attempts),
                "attempts": list(attempts),
            }
            if delay_s is not None:
                time.sleep(delay_s)
                continue
            return last_error

    return last_error


def _extract_contributing_clause(note: str, matched_kw: str) -> str:
    """
    Extract only the causal/contributing condition substring rather than repeating
    the entire incident sentence (e.g., for INC001 return 'oil leaking onto the walkway').
    """
    # Look for explicit causal connectors first
    causal_patterns = [
        r"\b(?:after noticing|due to|because of|because|when|after)\s+([^.;]+)",
    ]
    for pat in causal_patterns:
        for m in re.finditer(pat, note, flags=re.IGNORECASE):
            seg = m.group(1).strip(" .,")
            if matched_kw in seg.lower():
                return seg

    # Fallback: extract clause containing matched keyword up to comma/period
    for clause in re.split(r"[.;]", note):
        if matched_kw in clause.lower():
            # Trim leading subject/shift preamble if comma exists
            if "," in clause:
                parts = [p.strip() for p in clause.split(",")]
                for p in parts:
                    if matched_kw in p.lower():
                        return p.strip(" .")
            return clause.strip(" .")
    return matched_kw


def deterministic_rule_extract(incident: Dict[str, Any]) -> Tuple[Dict[str, Any], float]:
    """
    Non-AI deterministic rule-based extractor used ONLY for offline baseline testing.
    Strictly preserves missing fields as null and never invents root causes.
    """
    started = time.perf_counter()
    note = incident["raw_note"].strip()
    lower = note.lower()

    # Shift detection
    shift = incident.get("shift") or None
    if not shift:
        if "morning shift" in lower:
            shift = "Morning"
        elif "evening shift" in lower:
            shift = "Evening"
        elif "night shift" in lower:
            shift = "Night"

    # Date / time extraction
    date_val = incident.get("date") or None
    if not date_val:
        m = re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", note)
        if m:
            date_val = m.group(1)

    time_val = incident.get("time") or None
    if not time_val:
        m = re.search(r"\b([01]?\d|2[0-3]):[0-5]\d\b", note)
        if m:
            time_val = m.group(0)

    # Role extraction (word-boundary safe)
    who = None
    for role in [
        "lubrication attendant", "dust collector attendant", "maintenance tech",
        "utility operator", "press operator", "machine operator", "line operator",
        "strand operator", "teeming operator", "forklift driver", "crane spotter",
        "material handler", "furnace helper", "floor helper", "line helper",
        "shift chemist", "patrol guard", "gas cutter", "operator", "technician",
        "millwright", "rigger", "slinger", "loader", "fitter", "welder",
        "machinist", "grinder", "trainee", "fabricator", "electrician",
        "apprentice", "storekeeper", "supervisor", "checker", "melter",
        "chemist", "attendant", "inspector", "helper", "guard", "worker",
    ]:
        if re.search(rf"\b{re.escape(role)}\b", lower):
            who = role.title()
            break

    # Location extraction
    location = incident.get("location") or None
    if not location:
        m = re.search(r"\b(?:near|at|in|inside|on|by)\s+([A-Z][A-Za-z0-9\s&\-]{2,40})", note)
        if m:
            location = m.group(1).strip(" .,")

    # Specific hazard rules ordered cleanly to prevent substring collisions
    # (e.g., 'heat shield' -> Thermal, 'unshielded extension cord' -> Electrical, 'a guard heard' -> Ambiguous)
    rules = [
        (["unusual smell", "strange vibration", "abnormal clicking", "burning odour", "puddle of clear liquid", "draft of warm air"],
         None, "Ambiguous / unconfirmed hazard"),
        (["frayed insulation", "exposed copper", "live wire", "unshielded temporary extension cord", "power cable", "damaged power cable", "electrical cable", "sparking lightly"],
         "Exposed electrical cable", "Electrical hazard"),
        (["hot slag", "molten", "hot scale", "slag overflowed"],
         "Hot slag splash", "Thermal / molten splash hazard"),
        (["oil leak", "lubricating oil", "hydraulic oil", "gear oil", "coolant oil", "cutting oil", "oil slick", "hydraulic fluid", "oil had accumulated", "oil onto the walkway"],
         "Oil leakage", "Slip and trip hazard"),
        (["water pooling", "wet floor", "slippery floor"],
         "Wet / slippery floor", "Slip and trip hazard"),
        (["swung", "swayed", "drifted sideways", "crane load", "ladle hook"],
         "Overhead crane load swing", "Crane & rigging hazard"),
        (["grating", "trench cover"],
         "Unsecured floor grating", "Structural / housekeeping hazard"),
        (["drive guard", "machine guard", "safety guard", "interlock shield", "spark shield", "safety cover", "unguarded coupling"],
         "Missing machine guard", "Mechanical / machine guarding"),
        (["forklift", "pallet truck", "reach truck"],
         "Forklift blind-spot near miss", "Mobile equipment / forklift hazard"),
        (["dust", "fume", "acid mist"],
         "Dust and fume accumulation", "Airborne dust / fume hazard"),
    ]

    observed_hazard = None
    hazard_category = "Ambiguous / unconfirmed hazard"
    explicitly_stated_cause = None
    source_evidence = None

    for kws, haz, cat in rules:
        matched = next((kw for kw in kws if kw in lower), None)
        if matched:
            hazard_category = cat
            if cat == "Ambiguous / unconfirmed hazard":
                observed_hazard = matched.capitalize()
                if "draft of warm air" in matched:
                    observed_hazard = "Warm air draft"
                source_evidence = _extract_contributing_clause(note, matched)
                explicitly_stated_cause = None
            else:
                observed_hazard = haz
                ev = _extract_contributing_clause(note, matched)
                source_evidence = ev
                explicitly_stated_cause = ev[0].upper() + ev[1:] if ev else None
            break

    if observed_hazard is None:
        observed_hazard = "Unconfirmed observation"
        source_evidence = note.strip().rstrip(".")
        explicitly_stated_cause = None

    injury_reported: Optional[bool] = None
    if any(p in lower for p in ["no injury", "no burn or injury", "no shock or injury", "no collision or injury", "unharmed", "no medical treatment"]):
        injury_reported = False
    elif "injured" in lower or "injury reported" in lower:
        injury_reported = True

    missing = []
    if not date_val:
        missing.append("Date")
    if not time_val:
        missing.append("Exact time")
    if not shift:
        missing.append("Shift")
    if not location:
        missing.append("Location")
    if injury_reported is None:
        missing.append("Injury status")
    if hazard_category == "Ambiguous / unconfirmed hazard":
        missing.append("Confirmed cause / hazard source")

    # Complete description (first full sentence without artificial truncation)
    desc = note.split(".")[0].strip()

    result = {
        "incident_id": incident["incident_id"],
        "who": who,
        "shift": shift,
        "date": date_val,
        "time": time_val,
        "location": location,
        "incident_type": "Safety observation" if hazard_category == "Ambiguous / unconfirmed hazard" else "Near miss",
        "description": desc,
        "observed_hazard": observed_hazard,
        "hazard_category": hazard_category,
        "explicitly_stated_cause": explicitly_stated_cause,
        "possible_root_cause": None,
        "injury_reported": injury_reported,
        "source_evidence": source_evidence,
        "missing_information": missing,
        "verification_status": "Pending supervisor review",
    }
    latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
    return result, latency_ms


def verify_gemini_models_live() -> Dict[str, Any]:
    """Check which configured models are actually reachable if API key is configured."""
    if is_public_demo_mode():
        return {"checked": False, "reason": "Live model checks are disabled in read-only Public Demo mode.", "available_models": []}
    if not is_gemini_configured():
        return {"checked": False, "reason": "GEMINI_API_KEY not configured", "available_models": []}
    try:
        from google import genai
        client = genai.Client(api_key=GEMINI_API_KEY)
        models = [m.name.replace("models/", "") for m in client.models.list() if "gemini" in (m.name or "").lower()]
        return {
            "checked": True,
            "fast_model_available": GEMINI_FAST_MODEL in models,
            "reasoning_model_available": GEMINI_REASONING_MODEL in models,
            "available_models": models[:25],
        }
    except Exception as exc:
        return {"checked": False, "reason": str(exc), "available_models": []}


def get_model_specs() -> Dict[str, Any]:
    """Return Gemini configuration and clearly distinguish static provider reference info from measured results."""
    return {
        "configured": is_gemini_configured(),
        "public_demo_mode": is_public_demo_mode(),
        "fast_model": GEMINI_FAST_MODEL,
        "reasoning_model": GEMINI_REASONING_MODEL,
        "alternative_model": "gemini-3.5-flash",
        "specs_note": "Model token limits come from Google Gemini models metadata; exact free-tier RPM/RPD quotas vary by project and are verified via live testing.",
        "reasoning_gap_note": (
            "gemini-2.5-pro (thinking=True, Pro tier) returned 404 NOT_FOUND for new API keys. Provider models.list() metadata shows "
            "thinking=True on gemini-3.8-flash and gemini-3.5-flash (and live probes confirm gemini-3.8-flash emits default dynamic thinking tokens, "
            "driving ~47.79 s mean latency across all 35/35 matched cases after multi-day checkpointed 20 RPD quota resumes), while alternative "
            "gemini-3.5-flash also completed 35/35 cases cleanly (~9.19 s mean latency). However, neither Flash model is documented by Google as a "
            "dedicated Pro or standalone reasoning SKU; this scope boundary is explicitly disclosed."
        ),
        "reference_specs": {
            GEMINI_FAST_MODEL: {
                "role": "Fast / High-Volume Extraction Model (thinking=True metadata; Flash-Lite tier)",
                "context_window": "1,048,576 input / 65,536 output tokens (models.list metadata)",
                "speed_notes": "~1.70 s mean latency (~1.47 s median) across all 35 matched cases.",
                "tier_notes": "Free tier (~500 RPD, 15 RPM observed); selected for primary 110-record, V1–V3, and 10-incident productivity experiments.",
                "cost_notes": "Free tier ($0 within project quota; no billing enabled).",
                "privacy_notes": "Only anonymised synthetic plant notes sent; API key stays server-side in .env.",
                "integration": "google-genai Python SDK with response_mime_type='application/json'",
            },
            GEMINI_REASONING_MODEL: {
                "role": "Higher-Capability Thinking-Enabled Flash Comparison Tier (Replacement for 404 gemini-2.5-pro; not a Pro SKU)",
                "context_window": "1,048,576 input / 65,536 output tokens (models.list metadata; thinking=True)",
                "speed_notes": "~47.79 s mean latency (~46.37 s median) across all 35 completed cases (~28.17x slower than Flash-Lite).",
                "tier_notes": "Strict 20 RPD free-tier quota; completed all 35/35 matched cases (INC001–INC100) via multi-day checkpoint resume after prior 503/429 stops.",
                "cost_notes": "Free tier ($0 within project quota; billing disabled).",
                "privacy_notes": "Only anonymised synthetic plant notes sent; ground-truth answers never transmitted.",
                "integration": "google-genai Python SDK with response_mime_type='application/json'",
            },
            "gemini-3.5-flash": {
                "role": "Alternative Comparison Flash Tier (thinking=True metadata; Not a Pro / Dedicated Reasoning SKU)",
                "context_window": "1,048,576 input / 65,536 output tokens (models.list metadata; thinking=True)",
                "speed_notes": "~9.19 s mean latency (~7.21 s median) across all 35 completed cases (~5.4x slower than Flash-Lite).",
                "tier_notes": "20 RPD free-tier quota bucket (gemini-3.6-flash alias); all 35/35 cases completed cleanly.",
                "cost_notes": "Free tier ($0 within project quota; billing disabled).",
                "privacy_notes": "Only anonymised synthetic plant notes sent; ground-truth answers never transmitted.",
                "integration": "google-genai Python SDK with response_mime_type='application/json'",
            },
        },
    }
