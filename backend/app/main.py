"""FastAPI application entrypoint for SteelSync."""

import csv
import io
import json
import re
from contextlib import asynccontextmanager
from typing import Any, Dict, List, Optional

import pandas as pd
from fastapi import FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .config import (
    BASE_DIR,
    DATA_DIR,
    FRONTEND_ORIGINS,
    GEMINI_FAST_MODEL,
    GEMINI_REASONING_MODEL,
    RESULTS_DIR,
    is_gemini_configured,
    is_public_demo_mode,
)
from .db import (
    delete_incident,
    get_conn,
    get_incident,
    init_db,
    list_incidents,
    resolve_active_mode,
    seed_synthetic_incidents,
    upsert_incident,
    utc_now_iso,
)
from .evaluation import (
    get_baseline_classification_audit,
    get_ground_truth_audit,
    list_eval_runs,
    load_ground_truth,
    run_controlled_improvement_experiment,
    run_model_comparison,
    run_reliability_10x,
    run_validation_audit,
    select_official_validation_run,
)
from .llm_client import call_gemini_json, get_model_specs, verify_gemini_models_live
from .pipeline import (
    ALLOWED_CATEGORIES,
    REQUIRED_SAFETY_FIELD_KEYS,
    ensure_expanded_safety_statements_in_db,
    run_factual_verification,
    run_stage1_validation,
    run_stage2_extraction,
    run_stage3_counting_and_verify,
    run_stage4_report_generation,
    save_pipeline_run_record,
)
from .prompts_store import get_prompt, list_prompts, load_schema, render_prompt_text, reset_prompt_override, save_prompt_override


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="SteelSync API",
    description="Industrial Incident & Complaint Root-Cause Summariser with Mandatory Supervisor Review",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(
        dict.fromkeys(
            FRONTEND_ORIGINS
            + [
                "http://127.0.0.1:5173",
                "http://localhost:5173",
                "http://127.0.0.1:8001",
                "http://localhost:8001",
            ]
        )
    ),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def enforce_public_demo_readonly(request: Request, call_next):
    """Strictly block API mutations and live AI model checks when PUBLIC_DEMO_MODE is enabled."""
    if is_public_demo_mode() and request.url.path.startswith("/api/"):
        is_mutation = request.method in {"POST", "PUT", "PATCH", "DELETE"}
        is_live_probe = request.url.path == "/api/config/models/verify"
        if is_mutation or is_live_probe:
            return JSONResponse(
                status_code=403,
                content={
                    "detail": (
                        "Public Demo Mode is strictly read-only. Incident mutations, live Gemini execution, "
                        "supervisor approvals/corrections, and benchmark reruns are disabled."
                    ),
                    "error": "PUBLIC_DEMO_READONLY",
                    "public_demo_mode": True,
                },
            )
    return await call_next(request)


# ---------------------------------------------------------------------------
# Pydantic Models
# ---------------------------------------------------------------------------
class IncidentIn(BaseModel):
    incident_id: str
    date: Optional[str] = None
    time: Optional[str] = None
    shift: Optional[str] = None
    location: Optional[str] = None
    raw_note: str


class PipelineRunRequest(BaseModel):
    incident_ids: Optional[List[str]] = None
    prompt_id: str = "extraction_v3"
    model_name: Optional[str] = None
    mode: str = "gemini"  # 'gemini' or 'deterministic_non_ai'
    limit: Optional[int] = None
    skip_existing: bool = False


class StatementReviewIn(BaseModel):
    review_status: str  # Approved | Rejected | Corrected
    corrected_text: Optional[str] = None
    reviewer_comment: Optional[str] = None
    reviewer_name: str = "Shift Supervisor (Simulation)"
    is_automated_test: bool = False


class FinalReportApprovalIn(BaseModel):
    reviewer_name: str = "Shift Supervisor (Simulation)"
    comment: Optional[str] = None
    is_automated_test: bool = False


class PromptUpdateIn(BaseModel):
    name: Optional[str] = None
    blocks: Dict[str, Any]


class PromptTestIn(BaseModel):
    prompt_id: str
    incident_id: str = "INC001"
    incident_note: str
    model_name: Optional[str] = None


class EvalValidationIn(BaseModel):
    prompt_id: str = "extraction_v3"
    model_name: Optional[str] = None
    limit: int = 35
    mode: str = "gemini"


class EvalReliabilityIn(BaseModel):
    incident_id: str = "INC001"
    prompt_id: str = "extraction_v3"
    model_name: Optional[str] = None
    runs: int = 10


class EvalComparisonIn(BaseModel):
    prompt_id: str = "extraction_v3"
    limit: int = 35
    comparison_model: Optional[str] = None
    is_alternative: bool = False


class EvalImprovementIn(BaseModel):
    model_name: Optional[str] = None
    limit: int = 35


class HallucinationLogIn(BaseModel):
    incident_id: Optional[str] = None
    processing_mode: str = "gemini_api"
    prompt_id: Optional[str] = None
    model_name: Optional[str] = None
    error_type: str
    original_input: Optional[str] = None
    problematic_output: Optional[str] = None
    detection_method: Optional[str] = None
    description: str
    mitigation: str
    status: str = "Open"
    resolved: bool = False


class ProductivityLogIn(BaseModel):
    task_label: str
    processing_mode: str = "gemini_api"
    record_count: int
    manual_minutes: float
    ai_processing_seconds: float
    human_review_minutes: float
    manual_quality_score: Optional[float] = None
    ai_assisted_quality_score: Optional[float] = None
    rubric_notes: Optional[str] = None
    notes: Optional[str] = None


# ---------------------------------------------------------------------------
# Health & Config
# ---------------------------------------------------------------------------
@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "gemini_configured": is_gemini_configured(),
        "public_demo_mode": is_public_demo_mode(),
    }


@app.get("/api/config/status")
def config_status():
    specs = get_model_specs()
    specs["env_path"] = ".env"
    specs["env_exists"] = False if is_public_demo_mode() else (BASE_DIR / ".env").exists()
    return specs


@app.get("/api/config/models/verify")
def config_verify_models():
    return verify_gemini_models_live()


# ---------------------------------------------------------------------------
# Overview Dashboard (100% Dynamically Calculated from SQLite)
# ---------------------------------------------------------------------------
@app.get("/api/dashboard/overview")
def dashboard_overview(mode: str = "auto"):
    with get_conn() as conn:
        active_mode = resolve_active_mode(conn, mode)
        mode_key = active_mode or ""

        total_incidents = conn.execute("SELECT COUNT(*) FROM incidents").fetchone()[0]
        needs_reprocessing = conn.execute(
            "SELECT COUNT(*) FROM incidents WHERE needs_reprocessing = 1"
        ).fetchone()[0]
        processed_incidents = conn.execute(
            "SELECT COUNT(*) FROM extractions WHERE processing_mode = ?", (mode_key,)
        ).fetchone()[0]
        pending_reviews = conn.execute(
            "SELECT COUNT(*) FROM reports WHERE processing_mode = ? AND report_status != 'Supervisor Approved'",
            (mode_key,),
        ).fetchone()[0]
        verified_reports = conn.execute(
            "SELECT COUNT(*) FROM reports WHERE processing_mode = ? AND report_status = 'Supervisor Approved'",
            (mode_key,),
        ).fetchone()[0]
        total_reports = conn.execute(
            "SELECT COUNT(*) FROM reports WHERE processing_mode = ?", (mode_key,)
        ).fetchone()[0]
        pending_statements = conn.execute(
            "SELECT COUNT(*) FROM safety_statements WHERE processing_mode = ? AND review_status = 'Pending'",
            (mode_key,),
        ).fetchone()[0]
        approved_statements = conn.execute(
            "SELECT COUNT(*) FROM safety_statements WHERE processing_mode = ? AND review_status IN ('Approved', 'Corrected')",
            (mode_key,),
        ).fetchone()[0]

        grounded_count = conn.execute(
            "SELECT COUNT(*) FROM extractions WHERE processing_mode = ? AND evidence_grounded = 1",
            (mode_key,),
        ).fetchone()[0]
        schema_valid_count = conn.execute(
            "SELECT COUNT(*) FROM extractions WHERE processing_mode = ? AND schema_valid = 1",
            (mode_key,),
        ).fetchone()[0]
        fact_flagged_count = conn.execute(
            "SELECT COUNT(*) FROM extractions WHERE processing_mode = ? AND factual_status IN ('Fact contradicted', 'Fact unverifiable')",
            (mode_key,),
        ).fetchone()[0]

        last_ext = conn.execute(
            "SELECT prompt_id, model_used, processed_at FROM extractions WHERE processing_mode = ? ORDER BY processed_at DESC LIMIT 1",
            (mode_key,),
        ).fetchone()

        recent = conn.execute(
            """
            SELECT i.incident_id, i.shift, i.location, i.raw_note, i.needs_reprocessing,
                   e.observed_hazard, e.hazard_category, e.processing_mode, e.factual_status,
                   r.report_status, r.report_version
            FROM incidents i
            LEFT JOIN extractions e ON i.incident_id = e.incident_id AND e.processing_mode = ?
            LEFT JOIN reports r ON i.incident_id = r.incident_id AND r.processing_mode = ?
            ORDER BY i.incident_id ASC
            LIMIT 8
            """,
            (mode_key, mode_key),
        ).fetchall()

        latest_ai_val = select_official_validation_run(
            conn, "gemini", prompt_id="extraction_v3", model_name=GEMINI_FAST_MODEL
        )
        latest_base_val = select_official_validation_run(conn, "deterministic_non_ai")

        shift_rows = conn.execute(
            "SELECT COALESCE(NULLIF(shift, ''), 'Unknown') as shift_name, COUNT(*) as cnt FROM incidents GROUP BY shift_name"
        ).fetchall()

        has_ai_mode = bool(
            conn.execute("SELECT 1 FROM extractions WHERE processing_mode = 'gemini_api' LIMIT 1").fetchone()
        )
        has_base_mode = bool(
            conn.execute("SELECT 1 FROM extractions WHERE processing_mode = 'deterministic_non_ai' LIMIT 1").fetchone()
        )

    stage3 = (
        run_stage3_counting_and_verify(mode=active_mode)
        if processed_incidents > 0 and active_mode
        else {
            "hazard_counts": [],
            "cross_shift_recurring_hazards": [],
            "recurring_ambiguous_observations": [],
            "unknown_shift_count": 0,
            "discrepancies": [],
            "unsupported_claims_flagged": [],
        }
    )

    shift_distribution = {r["shift_name"]: r["cnt"] for r in shift_rows}

    engine_label = (
        "Live Gemini AI"
        if active_mode == "gemini_api"
        else ("Deterministic Non-AI Baseline" if active_mode == "deterministic_non_ai" else "Not Processed")
    )

    return {
        "active_mode": active_mode,
        "engine_label": engine_label,
        "available_modes": {"gemini_api": has_ai_mode, "deterministic_non_ai": has_base_mode},
        "last_run": dict(last_ext) if last_ext else None,
        "metrics": {
            "total_incidents": total_incidents,
            "needs_reprocessing": needs_reprocessing,
            "processed_incidents": processed_incidents,
            "recurring_hazards_count": len(stage3["cross_shift_recurring_hazards"]),
            "recurring_ambiguous_count": len(stage3.get("recurring_ambiguous_observations", [])),
            "pending_reviews": pending_reviews,
            "verified_reports": verified_reports,
            "total_reports": total_reports,
            "pending_statements": pending_statements,
            "approved_statements": approved_statements,
            "evidence_quotation_match_pct": round((grounded_count / processed_incidents) * 100.0, 1) if processed_incidents else None,
            "schema_compliance_pct": round((schema_valid_count / processed_incidents) * 100.0, 1) if processed_incidents else None,
            "fact_flagged_count": fact_flagged_count,
            "supervisor_verified_pct": round((verified_reports / total_reports) * 100.0, 1) if total_reports else None,
        },
        "latest_ai_validation": latest_ai_val["summary"] if latest_ai_val else None,
        "latest_baseline_validation": latest_base_val["summary"] if latest_base_val else None,
        "hazard_counts": stage3["hazard_counts"],
        "cross_shift_recurring_hazards": stage3["cross_shift_recurring_hazards"],
        "recurring_ambiguous_observations": stage3.get("recurring_ambiguous_observations", []),
        "shift_distribution": shift_distribution,
        "recent_incidents": [dict(r) for r in recent],
    }


# ---------------------------------------------------------------------------
# Incident Management (CRUD + CSV/XLSX Upload)
# ---------------------------------------------------------------------------
@app.get("/api/incidents")
def api_list_incidents(shift: Optional[str] = None, search: Optional[str] = None, mode: str = "auto"):
    return {"incidents": list_incidents(shift=shift, search=search, mode=mode)}


@app.post("/api/incidents/seed")
def api_seed_incidents():
    added = seed_synthetic_incidents()
    total = len(list_incidents())
    return {"added_count": added, "total_count": total}


@app.post("/api/incidents")
def api_create_or_update_incident(inc: IncidentIn):
    saved = upsert_incident(inc.model_dump())
    return {"incident": saved}


@app.put("/api/incidents/{incident_id}")
def api_update_incident(incident_id: str, inc: IncidentIn):
    if inc.incident_id != incident_id:
        raise HTTPException(status_code=400, detail="incident_id mismatch")
    if not get_incident(incident_id):
        raise HTTPException(status_code=404, detail="Incident not found")
    return {"incident": upsert_incident(inc.model_dump())}


@app.delete("/api/incidents/{incident_id}")
def api_delete_incident(incident_id: str):
    if not delete_incident(incident_id):
        raise HTTPException(status_code=404, detail="Incident not found")
    return {"deleted": incident_id}


@app.post("/api/incidents/upload")
async def api_upload_incidents(file: UploadFile = File(...)):
    content = await file.read()
    filename = (file.filename or "").lower()
    try:
        if filename.endswith(".csv"):
            df = pd.read_csv(io.BytesIO(content), keep_default_na=False)
        elif filename.endswith(".xlsx") or filename.endswith(".xls"):
            df = pd.read_excel(io.BytesIO(content), keep_default_na=False)
        else:
            raise HTTPException(status_code=400, detail="Unsupported file type. Upload .csv or .xlsx.")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to parse file: {exc}")

    required_cols = {"incident_id", "raw_note"}
    if not required_cols.issubset(set(df.columns)):
        raise HTTPException(status_code=400, detail="File must contain at least 'incident_id' and 'raw_note' columns.")

    imported = 0
    skipped_duplicates = 0
    seen = set()
    for _, row in df.iterrows():
        inc_id = str(row.get("incident_id", "")).strip()
        note = str(row.get("raw_note", "")).strip()
        if not inc_id or not note:
            continue
        if inc_id in seen or get_incident(inc_id):
            skipped_duplicates += 1
            continue
        seen.add(inc_id)
        upsert_incident({
            "incident_id": inc_id,
            "date": str(row.get("date", "")).strip() or None,
            "time": str(row.get("time", "")).strip() or None,
            "shift": str(row.get("shift", "")).strip() or None,
            "location": str(row.get("location", "")).strip() or None,
            "raw_note": note,
        })
        imported += 1

    return {"imported_count": imported, "skipped_duplicates": skipped_duplicates}


# ---------------------------------------------------------------------------
# Four-Stage AI Prompt Pipeline
# ---------------------------------------------------------------------------
@app.post("/api/pipeline/run")
def api_run_pipeline(req: PipelineRunRequest):
    with get_conn() as conn:
        if req.incident_ids:
            placeholders = ",".join("?" for _ in req.incident_ids)
            rows = conn.execute(
                f"SELECT * FROM incidents WHERE incident_id IN ({placeholders}) ORDER BY incident_id ASC",
                req.incident_ids,
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM incidents ORDER BY incident_id ASC").fetchall()

    incidents = [dict(r) for r in rows]
    if req.limit and req.limit > 0:
        incidents = incidents[: req.limit]

    actual_mode = "deterministic_non_ai" if req.mode == "deterministic_non_ai" else "gemini_api"
    used_prompt = "deterministic_non_ai_rules" if actual_mode == "deterministic_non_ai" else req.prompt_id
    used_model = "deterministic-rule-baseline" if actual_mode == "deterministic_non_ai" else (req.model_name or GEMINI_FAST_MODEL)

    stage1 = run_stage1_validation(incidents)
    if not stage1["gate_passed"]:
        run_id = save_pipeline_run_record(
            actual_mode, used_prompt, used_model, stage1, None, None, None, "Halted at Stage 1 Gate"
        )
        return {
            "run_id": run_id,
            "stage1": stage1,
            "stage2": None,
            "stage3": None,
            "stage4": None,
            "pipeline_status": "Halted at Stage 1 Gate",
        }

    stage2 = run_stage2_extraction(
        stage1["validated_records"],
        prompt_id=req.prompt_id,
        model_name=req.model_name,
        mode=req.mode,
        skip_existing=req.skip_existing,
    )

    if not stage2["gate_passed"] and stage2["processed_count"] == 0 and stage2.get("skipped_existing_count", 0) == 0:
        run_id = save_pipeline_run_record(
            actual_mode, used_prompt, used_model, stage1, stage2, None, None, "Halted at Stage 2 Gate"
        )
        return {
            "run_id": run_id,
            "stage1": stage1,
            "stage2": stage2,
            "stage3": None,
            "stage4": None,
            "pipeline_status": "Halted at Stage 2 Gate",
        }

    processed_ids = [r["incident_id"] for r in stage2["extracted_records"]]
    requested_ids = [r["incident_id"] for r in stage1["validated_records"]]
    missing_report_ids: List[str] = []
    if requested_ids:
        with get_conn() as conn:
            ph = ",".join("?" for _ in requested_ids)
            missing_rows = conn.execute(
                f"""
                SELECT e.incident_id
                FROM extractions e
                LEFT JOIN reports r
                  ON e.incident_id = r.incident_id
                 AND e.processing_mode = r.processing_mode
                WHERE e.processing_mode = ?
                  AND e.incident_id IN ({ph})
                  AND (r.incident_id IS NULL OR e.processed_at > r.generated_at)
                ORDER BY e.incident_id ASC
                """,
                [actual_mode, *requested_ids],
            ).fetchall()
            missing_report_ids = [row["incident_id"] for row in missing_rows]

    target_stage4_ids = sorted(set(processed_ids) | set(missing_report_ids))
    stage3 = run_stage3_counting_and_verify(
        mode=actual_mode,
        model_name=req.model_name,
        run_ai_counting_prompt=(actual_mode == "gemini_api"),
    )
    unresolved_stage3 = bool(stage3.get("unresolved_failures_count", 0) > 0 or stage3.get("schema_errors"))
    stage4 = (
        run_stage4_report_generation(
            target_stage4_ids,
            mode=actual_mode,
            use_ai_report_prompt=(actual_mode == "gemini_api"),
            model_name=req.model_name,
        )
        if (target_stage4_ids and not unresolved_stage3)
        else {
            "processing_mode": actual_mode,
            "generated_count": 0,
            "resumed_downstream_ids": [],
            "reports": [],
            "gate_passed": False,
            "blocked_by_stage3": unresolved_stage3,
        }
    )
    stage4["resumed_downstream_ids"] = [iid for iid in missing_report_ids if iid not in set(processed_ids)]

    status = "Completed — Queued for Mandatory Supervisor Review"
    if stage2["error_count"] > 0 and (stage2["processed_count"] > 0 or stage2.get("skipped_existing_count", 0) > 0):
        status = f"Partial Success ({stage2['processed_count']} completed, {stage2['error_count']} failed)"
    elif stage2["error_count"] > 0:
        status = "Failed — API errors prevented completion"

    run_id = save_pipeline_run_record(
        actual_mode, used_prompt, used_model, stage1, stage2, stage3, stage4, status
    )

    return {
        "run_id": run_id,
        "processing_mode": actual_mode,
        "stage1": stage1,
        "stage2": stage2,
        "stage3": stage3,
        "stage4": stage4,
        "pipeline_status": status,
    }


@app.get("/api/pipeline/state")
def api_pipeline_state(mode: str = "auto"):
    with get_conn() as conn:
        active_mode = resolve_active_mode(conn, mode)
        ext_rows = (
            conn.execute(
                "SELECT * FROM extractions WHERE processing_mode = ? ORDER BY incident_id ASC",
                (active_mode,),
            ).fetchall()
            if active_mode
            else []
        )
        run_rows = conn.execute(
            "SELECT run_id, processing_mode, prompt_id, model_name, total_received, completed_count, failed_count, status, created_at FROM pipeline_runs ORDER BY created_at DESC LIMIT 10"
        ).fetchall()

    extractions = []
    for r in ext_rows:
        d = dict(r)
        d["missing_information"] = json.loads(d.pop("missing_information_json") or "[]")
        d["factual_checks"] = json.loads(d.pop("factual_checks_json") or "{}")
        extractions.append(d)
    stage3 = run_stage3_counting_and_verify(mode=active_mode) if (extractions and active_mode) else None
    return {
        "active_mode": active_mode,
        "processed_count": len(extractions),
        "extractions": extractions[:30],
        "stage3": stage3,
        "recent_runs": [dict(r) for r in run_rows],
    }


@app.get("/api/pipeline/runs/{run_id}")
def api_pipeline_run_detail(run_id: str):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM pipeline_runs WHERE run_id = ?", (run_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Pipeline run not found.")
    d = dict(row)
    stage3_obj = json.loads(d["stage3_json"]) if d["stage3_json"] else None
    if isinstance(stage3_obj, dict):
        disc_cnt = len(stage3_obj.get("discrepancies") or [])
        schema_errs = stage3_obj.get("schema_errors") or []
        stage3_obj.setdefault("raw_ai_discrepancies_count", disc_cnt)
        stage3_obj.setdefault("corrected_counts_applied", disc_cnt > 0 and len(schema_errs) == 0)
        stage3_obj.setdefault("unresolved_failures_count", len(schema_errs))
        stage3_obj.setdefault(
            "stage3_status",
            "Failed"
            if schema_errs
            else ("Corrected by Verification Gate" if disc_cnt > 0 else "Passed"),
        )
        stage3_obj.setdefault(
            "run_scope_note",
            f"Batch processed {d['total_received']} submitted incident(s) in Stages 1/2/4; Stage 3 verified cumulative aggregate of {stage3_obj.get('total_records_counted', d['total_received'])} stored records.",
        )
    return {
        "run_id": d["run_id"],
        "processing_mode": d["processing_mode"],
        "prompt_id": d["prompt_id"],
        "model_name": d["model_name"],
        "total_received": d["total_received"],
        "completed_count": d["completed_count"],
        "failed_count": d["failed_count"],
        "status": d["status"],
        "created_at": d["created_at"],
        "stage1": json.loads(d["stage1_json"]) if d["stage1_json"] else None,
        "stage2": json.loads(d["stage2_json"]) if d["stage2_json"] else None,
        "stage3": stage3_obj,
        "stage4": json.loads(d["stage4_json"]) if d["stage4_json"] else None,
    }


# ---------------------------------------------------------------------------
# Hazard Analytics & Exports
# ---------------------------------------------------------------------------
@app.get("/api/analytics/hazards")
def api_hazard_analytics(shift: Optional[str] = None, category: Optional[str] = None, mode: str = "auto"):
    stage3 = run_stage3_counting_and_verify(mode=mode)
    active_mode = stage3.get("active_mode")
    counts = stage3["hazard_counts"]
    if category and category != "All":
        counts = [h for h in counts if h["hazard_category"] == category]
    if shift and shift != "All":
        shift_key = "unknown_shift" if shift == "Unknown" else shift.lower()
        counts = [h for h in counts if h.get(shift_key, 0) > 0]

    # Top 15 Locations strictly sorted by total incident count descending!
    heatmap_cells: List[Dict[str, Any]] = []
    top_locations: List[str] = []
    if active_mode:
        with get_conn() as conn:
            top_loc_rows = conn.execute(
                """
                SELECT COALESCE(NULLIF(location, ''), 'Unspecified') as location,
                       COUNT(*) as total_cnt
                FROM extractions
                WHERE processing_mode = ?
                GROUP BY location
                ORDER BY total_cnt DESC, location ASC
                LIMIT 15
                """,
                (active_mode,),
            ).fetchall()
            top_locations = [r["location"] for r in top_loc_rows]

            if top_locations:
                ph = ",".join("?" for _ in top_locations)
                rows = conn.execute(
                    f"""
                    SELECT COALESCE(NULLIF(location, ''), 'Unspecified') as location,
                           COALESCE(NULLIF(shift, ''), 'Unknown') as shift,
                           COUNT(*) as count
                    FROM extractions
                    WHERE processing_mode = ?
                      AND COALESCE(NULLIF(location, ''), 'Unspecified') IN ({ph})
                    GROUP BY location, shift
                    """,
                    [active_mode, *top_locations],
                ).fetchall()
                heatmap_cells = [dict(r) for r in rows]

    classification_warnings: List[Dict[str, Any]] = []
    reconciliation_totals: Dict[str, Any] = {}
    with get_conn() as conn:
        for m_key in ["deterministic_non_ai", "gemini_api"]:
            m_rows = conn.execute(
                "SELECT hazard_category, COUNT(*) as cnt FROM extractions WHERE processing_mode = ? GROUP BY hazard_category",
                (m_key,),
            ).fetchall()
            if m_rows:
                amb = sum(r["cnt"] for r in m_rows if r["hazard_category"] == "Ambiguous / unconfirmed hazard")
                rep = sum(r["cnt"] for r in m_rows if r["hazard_category"] != "Ambiguous / unconfirmed hazard")
                reconciliation_totals[m_key] = {
                    "reported_hazards_count": rep,
                    "ambiguous_observations_count": amb,
                    "total_processed": rep + amb,
                }
        if active_mode == "gemini_api":
            inc46 = conn.execute(
                """
                SELECT e.incident_id, e.observed_hazard, e.hazard_category, r.report_status, r.report_json
                FROM extractions e
                LEFT JOIN reports r ON e.incident_id = r.incident_id AND e.processing_mode = r.processing_mode
                WHERE e.incident_id = 'INC046' AND e.processing_mode = 'gemini_api'
                """
            ).fetchone()
            if inc46 and inc46["hazard_category"] == "Electrical hazard":
                inc46_rj = json.loads(inc46["report_json"] or "{}") if inc46["report_json"] else {}
                sup_cat = (inc46_rj.get("supervisor_corrections") or {}).get("hazard_category", {}).get("corrected_value")
                classification_warnings.append({
                    "incident_id": "INC046",
                    "observed_hazard": inc46["observed_hazard"],
                    "raw_ai_category": inc46["hazard_category"],
                    "expected_category": "Ambiguous / unconfirmed hazard",
                    "supervisor_corrected_category": sup_cat,
                    "report_status": inc46["report_status"] or "Draft - Pending Supervisor Review",
                    "note": (
                        f"Frozen Live AI output classified an unconfirmed 'abnormal clicking sound' as 'Electrical hazard' "
                        f"(preserved verbatim in Stage 3; supervisor corrected the reviewed report to '{sup_cat}')."
                        if sup_cat
                        else "Frozen Live AI output classified an unconfirmed 'abnormal clicking sound' as 'Electrical hazard'. Preserved verbatim without silent overwrite; flagged as a known classification error pending supervisor correction."
                    ),
                })

        supervisor_verified_count = (
            conn.execute(
                "SELECT COUNT(*) FROM reports WHERE processing_mode = ? AND report_status = 'Supervisor Approved'",
                (active_mode,),
            ).fetchone()[0]
            if active_mode
            else 0
        )
        total_reports_count = (
            conn.execute(
                "SELECT COUNT(*) FROM reports WHERE processing_mode = ?",
                (active_mode,),
            ).fetchone()[0]
            if active_mode
            else 0
        )

    return {
        "active_mode": active_mode,
        "engine_label": (
            "Live Gemini AI"
            if active_mode == "gemini_api"
            else ("Deterministic Non-AI Baseline" if active_mode == "deterministic_non_ai" else "Not Processed")
        ),
        "total_processed": stage3["total_records_counted"],
        "supervisor_verified_count": supervisor_verified_count,
        "total_reports_count": total_reports_count,
        "unknown_shift_count": stage3.get("unknown_shift_count", 0),
        "hazard_counts": counts,
        "category_counts": stage3.get("category_counts", []),
        "contributing_condition_counts": stage3.get("contributing_condition_counts", []),
        "explicit_causal_mechanisms": stage3.get("explicit_causal_mechanisms", []),
        "root_cause_counts": stage3.get("root_cause_counts", []),
        "cross_shift_recurring_hazards": stage3["cross_shift_recurring_hazards"],
        "recurring_ambiguous_observations": stage3.get("recurring_ambiguous_observations", []),
        "discrepancies": stage3["discrepancies"],
        "unsupported_claims_flagged": stage3["unsupported_claims_flagged"],
        "classification_warnings": classification_warnings,
        "reconciliation_totals": reconciliation_totals,
        "top_locations_order": top_locations,
        "heatmap_cells": heatmap_cells,
    }


@app.get("/api/analytics/export/{fmt}")
def api_export_analytics(fmt: str, mode: str = "auto"):
    stage3 = run_stage3_counting_and_verify(mode=mode)
    if fmt == "csv":
        path = RESULTS_DIR / "pivot_table_verification.csv"
        return FileResponse(path, media_type="text/csv", filename="steelsync_hazard_pivot.csv")
    if fmt == "xlsx":
        import shutil
        import zipfile

        active_mode = stage3.get("active_mode")
        native_candidate = (
            RESULTS_DIR / "live_ai" / "steelsync_live_pivot_verification.xlsx"
            if active_mode == "gemini_api"
            else RESULTS_DIR / "baseline" / "steelsync_baseline_pivot_verification.xlsx"
        )
        path = RESULTS_DIR / "pivot_table_verification.xlsx"
        if native_candidate.exists() and stage3.get("total_records_counted") == 110:
            try:
                with zipfile.ZipFile(native_candidate) as zf:
                    if any(n.startswith("xl/pivotTables/pivotTable") for n in zf.namelist()):
                        shutil.copy2(native_candidate, path)
            except Exception:
                pass
        if not path.exists():
            raise HTTPException(status_code=404, detail="Excel verification workbook not generated yet. Run pipeline first.")
        return FileResponse(
            path,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            filename="steelsync_pivot_verification.xlsx",
        )
    raise HTTPException(status_code=400, detail="Unsupported export format; choose csv or xlsx.")


# ---------------------------------------------------------------------------
# Incident Reports & Mandatory Supervisor Review
# ---------------------------------------------------------------------------
@app.get("/api/reports")
def api_list_reports(status: Optional[str] = None, shift: Optional[str] = None, mode: str = "auto"):
    with get_conn() as conn:
        active_mode = resolve_active_mode(conn, mode)
        if not active_mode:
            return {"active_mode": None, "reports": []}

        rows = conn.execute(
            """
            SELECT r.incident_id, r.processing_mode, r.report_version, r.report_json,
                   r.report_status, r.prompt_id, r.model_used, r.generated_at,
                   r.approved_at, r.approved_by, i.raw_note,
                   e.factual_status, e.factual_checks_json
            FROM reports r
            JOIN incidents i ON r.incident_id = i.incident_id
            LEFT JOIN extractions e ON r.incident_id = e.incident_id AND r.processing_mode = e.processing_mode
            WHERE r.processing_mode = ?
            ORDER BY r.incident_id ASC
            """,
            (active_mode,),
        ).fetchall()

        stmt_rows = conn.execute(
            "SELECT * FROM safety_statements WHERE processing_mode = ? ORDER BY rowid ASC",
            (active_mode,),
        ).fetchall()

        hist_rows = conn.execute(
            "SELECT * FROM review_history WHERE is_automated_test = 0 ORDER BY id DESC LIMIT 300"
        ).fetchall()

    stmt_by_inc: Dict[str, List[Dict[str, Any]]] = {}
    for s in stmt_rows:
        sd = dict(s)
        fc = json.loads(sd.pop("factual_checks_json") or "{}")
        sd["display_label"] = fc.get("display_label") or sd["statement_id"]
        sd["claim_category"] = fc.get("claim_category") or "Safety Fact"
        sd["field_key"] = fc.get("field_key")
        sd["original_value"] = fc.get("original_value")
        sd["evidence_spans"] = fc.get("evidence_spans") or ([sd["source_evidence"]] if sd.get("source_evidence") else [])
        if sd["review_status"] in {"Approved", "Corrected"}:
            sd["evidence_status"] = "Human verified"
        else:
            sd["evidence_status"] = fc.get("evidence_status") or ("Evidence quotation matched" if sd["fact_check_passed"] else "Unsupported statement")
        stmt_by_inc.setdefault(sd["incident_id"], []).append(sd)

    def _format_hist(row_dict: Dict[str, Any]) -> Dict[str, Any]:
        sid = row_dict.get("statement_id")
        stmt_label = "Final report approval"
        if sid and "-S" in sid:
            num = sid.rsplit("-S", 1)[-1]
            stmt_label = f"Statement {int(num):02d}" if num.isdigit() else sid
        elif row_dict.get("action") == "INCIDENT_EDITED_INVALIDATION":
            stmt_label = "Source edit invalidation"
        elif row_dict.get("action") == "REPROCESSING_INVALIDATED_APPROVAL":
            stmt_label = "Reprocessing invalidation"
        action_labels = {
            "STATEMENT_REVIEW": "Statement-level review",
            "FINAL_REPORT_APPROVAL": "Final report-level approval",
            "INCIDENT_EDITED_INVALIDATION": "Approval invalidated (edit)",
            "REPROCESSING_INVALIDATED_APPROVAL": "Approval invalidated (reprocess)",
            "INCIDENT_DELETED": "Incident deleted",
        }
        row_dict["statement_label"] = stmt_label
        row_dict["action_label"] = action_labels.get(row_dict.get("action", ""), row_dict.get("action", ""))
        return row_dict

    hist_by_inc: Dict[str, List[Dict[str, Any]]] = {}
    for h in hist_rows:
        hd = _format_hist(dict(h))
        hist_by_inc.setdefault(hd["incident_id"], []).append(hd)

    reports = []
    for r in rows:
        rep = json.loads(r["report_json"])
        rep["raw_note"] = r["raw_note"]
        rep["processing_mode"] = r["processing_mode"]
        rep["report_version"] = r["report_version"]
        rep["prompt_id"] = r["prompt_id"]
        rep["model_used"] = r["model_used"]
        rep["report_status"] = r["report_status"]
        rep["generated_at"] = r["generated_at"]
        rep["approved_at"] = r["approved_at"]
        rep["approved_by"] = r["approved_by"]
        rep["factual_status"] = r["factual_status"]
        rep["factual_checks"] = json.loads(r["factual_checks_json"] or "{}")
        rep.setdefault("supervisor_corrections", {})
        rep.setdefault(
            "original_ai_output",
            {
                "who": rep.get("who"),
                "date": rep.get("date"),
                "time": rep.get("time"),
                "shift": rep.get("shift"),
                "location": rep.get("location"),
                "observed_hazard": rep.get("observed_hazard"),
                "hazard_category": rep.get("hazard_category"),
                "explicitly_stated_cause": rep.get("explicitly_stated_cause"),
                "possible_root_cause": rep.get("possible_root_cause"),
                "injury_reported": rep.get("injury_reported"),
            },
        )
        rep["safety_statements"] = stmt_by_inc.get(r["incident_id"], rep.get("safety_statements", []))
        rep["review_history"] = hist_by_inc.get(r["incident_id"], [])
        if status and status != "All" and rep["report_status"] != status:
            continue
        if shift and shift != "All" and (rep.get("shift") or "Unknown") != shift:
            continue
        reports.append(rep)

    return {"active_mode": active_mode, "allowed_categories": ALLOWED_CATEGORIES, "reports": reports}


@app.get("/api/reports/export/{fmt}")
def api_export_reports(fmt: str, mode: str = "auto"):
    data = api_list_reports(mode=mode)
    reports = data["reports"]
    if fmt == "json":
        buf = io.BytesIO(json.dumps(reports, indent=2).encode("utf-8"))
        return StreamingResponse(
            buf,
            media_type="application/json",
            headers={"Content-Disposition": "attachment; filename=steelsync_incident_reports.json"},
        )
    if fmt == "csv":
        flat = [
            {
                "incident_id": r["incident_id"],
                "processing_mode": r.get("processing_mode"),
                "report_version": r.get("report_version"),
                "date": r.get("date") or "Not provided",
                "time": r.get("time") or "Not provided",
                "shift": r.get("shift") or "Not provided",
                "location": r.get("location") or "Not provided",
                "observed_hazard": r.get("observed_hazard"),
                "hazard_category": r.get("hazard_category"),
                "explicitly_stated_cause": r.get("explicitly_stated_cause") or "Not explicitly stated",
                "possible_root_cause": r.get("possible_root_cause") or "Root cause not established",
                "report_status": r.get("report_status"),
                "generated_at": r.get("generated_at"),
            }
            for r in reports
        ]
        buf = io.StringIO()
        pd.DataFrame(flat).to_csv(buf, index=False)
        return StreamingResponse(
            io.BytesIO(buf.getvalue().encode("utf-8")),
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=steelsync_incident_reports.csv"},
        )
    raise HTTPException(status_code=400, detail="Unsupported format; use json or csv.")


def _extract_field_override_value(field_key: str, raw_corrected_text: str) -> Any:
    """Normalise supervisor-corrected statement text into a clean structured field value."""
    txt = (raw_corrected_text or "").strip()
    if field_key == "hazard_category":
        cleaned = re.sub(r"^(?:assigned\s+hazard\s+classification|hazard\s+category|category)\s*:\s*", "", txt, flags=re.IGNORECASE).strip().rstrip(".")
        for cat in ALLOWED_CATEGORIES:
            if cleaned.lower() == cat.lower() or cat.lower() in cleaned.lower():
                return cat
        return cleaned
    if field_key == "observed_hazard":
        cleaned = re.sub(
            r"^(?:observed\s+hazard\s+reported|observed\s+safety\s+hazard|observed\s+unconfirmed\s+phenomenon|observed\s+hazard)\s*:\s*",
            "",
            txt,
            flags=re.IGNORECASE,
        ).strip()
        cleaned = re.sub(r"\s*\(source unconfirmed\)\.?$", "", cleaned, flags=re.IGNORECASE).strip().rstrip(".")
        return cleaned
    if field_key == "explicitly_stated_cause":
        cleaned = re.sub(
            r"^(?:explicitly\s+stated\s+contributing\s+condition|contributing\s+condition)\s*:\s*",
            "",
            txt,
            flags=re.IGNORECASE,
        ).strip().rstrip(".")
        if cleaned.lower().startswith("not explicitly stated") or cleaned.lower().startswith("not stated"):
            return None
        return cleaned
    if field_key == "possible_root_cause":
        cleaned = re.sub(
            r"^(?:proposed\s+possible\s+root\s+cause(?:\s*\([^)]*\))?|possible\s+root\s+cause)\s*:\s*",
            "",
            txt,
            flags=re.IGNORECASE,
        ).strip().rstrip(".")
        if cleaned.lower().startswith("root cause not established") or cleaned.lower().startswith("not established"):
            return None
        return cleaned
    if field_key == "who":
        cleaned = re.sub(r"^(?:worker\s+role\s+identified|worker\s+role)\s*:\s*", "", txt, flags=re.IGNORECASE).strip().rstrip(".")
        if cleaned.lower().startswith("not provided") or cleaned.lower().startswith("not stated"):
            return None
        return cleaned
    if field_key == "injury_reported":
        low = txt.lower()
        if "no personnel injury" in low or "no injury" in low or low == "false":
            return False
        if "not provided" in low or "unknown" in low or low == "null":
            return None
        if "injury was reported" in low or "injury reported" in low or "injured" in low or low == "true":
            return True
        return txt.rstrip(".")
    if field_key == "location":
        return re.sub(r"^incident\s+occurred\s+at\s+location\s*:\s*", "", txt, flags=re.IGNORECASE).strip().rstrip(".")
    if field_key == "shift":
        m_sh = re.search(r"\b(Morning|Evening|Night|Unknown)\b", txt, flags=re.IGNORECASE)
        return m_sh.group(1).title() if m_sh else txt.rstrip(".")
    return txt


@app.post("/api/review/statement/{statement_id}")
def api_review_statement(statement_id: str, body: StatementReviewIn):
    if body.review_status not in {"Approved", "Rejected", "Corrected"}:
        raise HTTPException(status_code=400, detail="review_status must be Approved, Rejected, or Corrected.")
    if body.review_status == "Corrected" and not (body.corrected_text or "").strip():
        raise HTTPException(status_code=400, detail="corrected_text is required when status is Corrected.")

    now = utc_now_iso()
    with get_conn() as conn:
        stmt = conn.execute("SELECT * FROM safety_statements WHERE statement_id = ?", (statement_id,)).fetchone()
        if not stmt:
            raise HTTPException(status_code=404, detail="Safety statement not found.")

        if body.review_status == "Corrected" and body.corrected_text.strip() == stmt["statement_text"].strip():
            raise HTTPException(
                status_code=400,
                detail="Correction text must meaningfully modify the statement rather than submitting identical text.",
            )

        prev = stmt["review_status"]
        prev_corr = (stmt["corrected_text"] or "").strip()
        new_corr = (body.corrected_text or "").strip()
        if body.review_status == prev:
            if body.review_status in {"Approved", "Rejected"}:
                raise HTTPException(
                    status_code=409,
                    detail=f"Duplicate review submission blocked: statement is already '{prev}'. Choose a different decision to revise.",
                )
            if body.review_status == "Corrected" and new_corr == prev_corr:
                raise HTTPException(
                    status_code=409,
                    detail="Duplicate correction blocked: submitted corrected text matches the existing correction.",
                )

        new_factual = (
            "Human verified"
            if body.review_status in {"Approved", "Corrected"}
            else "Fact contradicted"
        )
        saved_corrected_text = new_corr if body.review_status == "Corrected" else None
        conn.execute(
            """
            UPDATE safety_statements
            SET review_status = ?,
                corrected_text = ?,
                factual_status = ?,
                reviewer_comment = ?,
                reviewer_name = ?,
                reviewed_at = ?
            WHERE statement_id = ?
            """,
            (
                body.review_status,
                saved_corrected_text,
                new_factual,
                body.reviewer_comment,
                body.reviewer_name,
                now,
                statement_id,
            ),
        )
        conn.execute(
            """
            INSERT INTO review_history (
                incident_id, processing_mode, report_version, statement_id,
                action, previous_status, new_status, comment, reviewer_name,
                is_automated_test, created_at
            ) VALUES (?, ?, ?, ?, 'STATEMENT_REVIEW', ?, ?, ?, ?, ?, ?)
            """,
            (
                stmt["incident_id"],
                stmt["processing_mode"],
                stmt["report_version"],
                statement_id,
                prev,
                body.review_status,
                body.reviewer_comment,
                body.reviewer_name,
                1 if body.is_automated_test else 0,
                now,
            ),
        )

        # Synchronise reviewed field corrections separately from original AI outputs in report_json
        fc = json.loads(stmt["factual_checks_json"] or "{}")
        field_key = fc.get("field_key")
        rep_row = conn.execute(
            "SELECT * FROM reports WHERE incident_id = ? AND processing_mode = ?",
            (stmt["incident_id"], stmt["processing_mode"]),
        ).fetchone()
        if rep_row:
            rep_json = json.loads(rep_row["report_json"] or "{}")
            rep_json.setdefault(
                "original_ai_output",
                {
                    "who": rep_json.get("who"),
                    "date": rep_json.get("date"),
                    "time": rep_json.get("time"),
                    "shift": rep_json.get("shift"),
                    "location": rep_json.get("location"),
                    "observed_hazard": rep_json.get("observed_hazard"),
                    "hazard_category": rep_json.get("hazard_category"),
                    "explicitly_stated_cause": rep_json.get("explicitly_stated_cause"),
                    "possible_root_cause": rep_json.get("possible_root_cause"),
                    "injury_reported": rep_json.get("injury_reported"),
                },
            )
            sup_corr = rep_json.setdefault("supervisor_corrections", {})

            if field_key:
                if body.review_status == "Corrected":
                    clean_val = _extract_field_override_value(field_key, new_corr)
                    sup_corr[field_key] = {
                        "statement_id": statement_id,
                        "field_key": field_key,
                        "original_value": rep_json["original_ai_output"].get(field_key),
                        "corrected_value": clean_val,
                        "corrected_statement_text": new_corr,
                        "reviewer_name": body.reviewer_name,
                        "reviewer_comment": body.reviewer_comment,
                        "reviewed_at": now,
                    }
                    rep_json[field_key] = clean_val
                elif body.review_status == "Approved" and field_key in sup_corr:
                    sup_corr.pop(field_key, None)
                    rep_json[field_key] = rep_json["original_ai_output"].get(field_key)

            # Sync inline statement snapshot cleanly
            for st_item in rep_json.get("safety_statements") or []:
                if st_item.get("statement_id") == statement_id:
                    st_item["review_status"] = body.review_status
                    st_item["corrected_text"] = saved_corrected_text
                    st_item["reviewer_comment"] = body.reviewer_comment
                    st_item["reviewed_at"] = now

            new_rep_status = rep_row["report_status"]
            if body.review_status == "Rejected":
                new_rep_status = "Supervisor Rejected / Needs Correction"
                rep_json["report_status"] = new_rep_status
                rep_json["verification_status"] = "Rejected — revision required"
                conn.execute(
                    "UPDATE reports SET report_status = ?, report_json = ?, approved_at = NULL, approved_by = NULL WHERE incident_id = ? AND processing_mode = ?",
                    (new_rep_status, json.dumps(rep_json), stmt["incident_id"], stmt["processing_mode"]),
                )
            elif body.review_status == "Corrected" and rep_row["report_status"] == "Supervisor Approved":
                new_rep_status = "Draft - Pending Supervisor Review"
                rep_json["report_status"] = new_rep_status
                rep_json["verification_status"] = "Pending supervisor re-approval"
                conn.execute(
                    "UPDATE reports SET report_status = ?, report_json = ?, approved_at = NULL, approved_by = NULL WHERE incident_id = ? AND processing_mode = ?",
                    (new_rep_status, json.dumps(rep_json), stmt["incident_id"], stmt["processing_mode"]),
                )
            else:
                conn.execute(
                    "UPDATE reports SET report_json = ? WHERE incident_id = ? AND processing_mode = ?",
                    (json.dumps(rep_json), stmt["incident_id"], stmt["processing_mode"]),
                )

    return {"statement_id": statement_id, "review_status": body.review_status, "reviewed_at": now}


@app.post("/api/review/report/{incident_id}/approve")
def api_approve_report(incident_id: str, body: FinalReportApprovalIn, mode: str = "auto"):
    """
    Mandatory Human-in-the-Loop Gate:
    Blocks final approval if ANY safety statement for the current report_version is Pending or Rejected,
    or if the incident was edited and requires reprocessing.
    """
    now = utc_now_iso()
    with get_conn() as conn:
        active_mode = resolve_active_mode(conn, mode)
        if not active_mode:
            raise HTTPException(status_code=404, detail="No processed report found.")

        inc = conn.execute("SELECT needs_reprocessing FROM incidents WHERE incident_id = ?", (incident_id,)).fetchone()
        if inc and inc["needs_reprocessing"] == 1:
            raise HTTPException(
                status_code=409,
                detail={"message": "Incident was edited; reprocess through the pipeline before approval."},
            )

        rep = conn.execute(
            "SELECT * FROM reports WHERE incident_id = ? AND processing_mode = ?",
            (incident_id, active_mode),
        ).fetchone()
        if not rep:
            raise HTTPException(status_code=404, detail="Report not found.")
        if rep["report_status"] == "Supervisor Approved":
            raise HTTPException(
                status_code=409,
                detail={
                    "message": f"Duplicate approval blocked: Report {incident_id} (v{rep['report_version']}) is already Supervisor Approved."
                },
            )

        stmts = conn.execute(
            "SELECT * FROM safety_statements WHERE incident_id = ? AND processing_mode = ? AND report_version = ?",
            (incident_id, active_mode, rep["report_version"]),
        ).fetchall()
        if not stmts:
            raise HTTPException(status_code=400, detail="No safety statements found for current report version.")

        pending = [s["statement_id"] for s in stmts if s["review_status"] == "Pending"]
        rejected = [s["statement_id"] for s in stmts if s["review_status"] == "Rejected"]
        covered_fields = set()
        for s in stmts:
            fc = json.loads(s["factual_checks_json"] or "{}")
            if fc.get("field_key"):
                covered_fields.add(fc["field_key"])
        missing_required_fields = [fk for fk in REQUIRED_SAFETY_FIELD_KEYS if fk not in covered_fields]

        if pending or rejected or missing_required_fields:
            raise HTTPException(
                status_code=409,
                detail={
                    "message": "Final approval blocked: every safety-relevant field and statement must be Approved or Corrected by a human supervisor first.",
                    "pending_statements": pending,
                    "rejected_statements": rejected,
                    "missing_required_fields": missing_required_fields,
                },
            )

        rep_json = json.loads(rep["report_json"])
        rep_json["report_status"] = "Supervisor Approved"
        rep_json["verification_status"] = "Approved"
        rep_json.pop("prior_approval_incomplete", None)

        conn.execute(
            """
            UPDATE reports
            SET report_status = 'Supervisor Approved',
                report_json = ?,
                approved_at = ?,
                approved_by = ?
            WHERE incident_id = ? AND processing_mode = ?
            """,
            (json.dumps(rep_json), now, body.reviewer_name, incident_id, active_mode),
        )
        conn.execute(
            "UPDATE extractions SET verification_status = 'Approved' WHERE incident_id = ? AND processing_mode = ?",
            (incident_id, active_mode),
        )
        conn.execute(
            """
            INSERT INTO review_history (
                incident_id, processing_mode, report_version, statement_id,
                action, previous_status, new_status, comment, reviewer_name,
                is_automated_test, created_at
            ) VALUES (?, ?, ?, NULL, 'FINAL_REPORT_APPROVAL', ?, 'Supervisor Approved', ?, ?, ?, ?)
            """,
            (
                incident_id,
                active_mode,
                rep["report_version"],
                rep["report_status"],
                body.comment,
                body.reviewer_name,
                1 if body.is_automated_test else 0,
                now,
            ),
        )

    return {
        "incident_id": incident_id,
        "processing_mode": active_mode,
        "report_version": rep["report_version"],
        "report_status": "Supervisor Approved",
        "approved_at": now,
    }


@app.get("/api/review/history")
def api_review_history(incident_id: Optional[str] = None, include_automated: bool = False):
    with get_conn() as conn:
        cond = "" if include_automated else "AND is_automated_test = 0"
        if incident_id:
            rows = conn.execute(
                f"SELECT * FROM review_history WHERE incident_id = ? {cond} ORDER BY id DESC LIMIT 100",
                (incident_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                f"SELECT * FROM review_history WHERE 1=1 {cond} ORDER BY id DESC LIMIT 100"
            ).fetchall()
    out = []
    for r in rows:
        hd = dict(r)
        sid = hd.get("statement_id")
        stmt_label = "Final report approval"
        if sid and "-S" in sid:
            num = sid.rsplit("-S", 1)[-1]
            stmt_label = f"Statement {int(num):02d}" if num.isdigit() else sid
        elif hd.get("action") == "INCIDENT_EDITED_INVALIDATION":
            stmt_label = "Source edit invalidation"
        elif hd.get("action") == "REPROCESSING_INVALIDATED_APPROVAL":
            stmt_label = "Reprocessing invalidation"
        action_labels = {
            "STATEMENT_REVIEW": "Statement-level review",
            "FINAL_REPORT_APPROVAL": "Final report-level approval",
            "INCIDENT_EDITED_INVALIDATION": "Approval invalidated (edit)",
            "REPROCESSING_INVALIDATED_APPROVAL": "Approval invalidated (reprocess)",
            "INCIDENT_DELETED": "Incident deleted",
        }
        hd["statement_label"] = stmt_label
        hd["action_label"] = action_labels.get(hd.get("action", ""), hd.get("action", ""))
        out.append(hd)
    return {"history": out}


# ---------------------------------------------------------------------------
# Prompt Library
# ---------------------------------------------------------------------------
@app.get("/api/prompts")
def api_list_prompts():
    prompts = list_prompts()
    schemas_map = {
        "extraction": load_schema("stage2_extraction.schema.json"),
        "classification": load_schema("stage2_extraction.schema.json"),
        "counting": load_schema("stage3_counting_verification.schema.json"),
        "report_generation": load_schema("stage4_report.schema.json"),
    }
    for p in prompts:
        p["associated_schema"] = schemas_map.get(p["category"], {})
    return {"prompts": prompts}


@app.put("/api/prompts/{prompt_id}")
def api_update_prompt(prompt_id: str, body: PromptUpdateIn):
    try:
        saved = save_prompt_override(prompt_id, body.model_dump(exclude_none=True))
        return {"prompt": saved}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.post("/api/prompts/{prompt_id}/reset")
def api_reset_prompt(prompt_id: str):
    p = reset_prompt_override(prompt_id)
    if not p:
        raise HTTPException(status_code=404, detail="Prompt not found.")
    return {"prompt": p}


@app.post("/api/prompts/test")
def api_test_prompt(body: PromptTestIn):
    import re
    if not re.match(r"^(INC[0-9]{3,}|(?:DEV|PILOT)_[A-Z0-9_]{2,})$", (body.incident_id or "").strip()):
        raise HTTPException(
            status_code=400,
            detail="Invalid sandbox incident_id format (expected INC### or DEV_*/PILOT_*).",
        )
    prompt_obj = get_prompt(body.prompt_id)
    if not prompt_obj:
        raise HTTPException(status_code=404, detail="Prompt not found.")

    schema_str = json.dumps(load_schema("stage2_extraction.schema.json"), indent=2)
    rendered = render_prompt_text(
        prompt_obj,
        {
            "[INCIDENT_ID]": body.incident_id,
            "[INCIDENT_NOTE]": body.incident_note,
            "[EXTRACTION_SCHEMA]": schema_str,
            "[EXTRACTED_RECORDS_JSON]": body.incident_note,
            "[CLASSIFIED_RECORDS_JSON]": body.incident_note,
            "[EXTRACTED_RECORD_JSON]": body.incident_note,
            "[ORIGINAL_NOTE]": body.incident_note,
            "[ALLOWED_CATEGORIES]": "Slip and trip hazard, Mechanical / machine guarding, Crane & rigging hazard, Electrical hazard, Thermal / molten splash hazard, Airborne dust / fume hazard, Mobile equipment / forklift hazard, Structural / housekeeping hazard, Ambiguous / unconfirmed hazard",
            "[COUNTING_SCHEMA]": json.dumps(load_schema("stage3_counting_verification.schema.json"), indent=2),
            "[REPORT_SCHEMA]": json.dumps(load_schema("stage4_report.schema.json"), indent=2),
        },
    )
    res = call_gemini_json(rendered, model_name=body.model_name or GEMINI_FAST_MODEL, temperature=0.0)
    identity_check = None
    factual_verification = None
    if res.get("ok") and isinstance(res.get("parsed_json"), dict) and prompt_obj.get("category") == "extraction":
        parsed = res["parsed_json"]
        returned_id = parsed.get("incident_id")
        id_matched = isinstance(returned_id, str) and returned_id.strip() == body.incident_id.strip()
        identity_check = {
            "expected_id": body.incident_id,
            "returned_id": returned_id,
            "matched": id_matched,
        }
        if not id_matched:
            res = {
                **res,
                "ok": False,
                "error_code": "INCIDENT_ID_MISMATCH",
                "error": f"Model returned incident_id={returned_id!r}, expected {body.incident_id!r}. Output rejected.",
            }
        else:
            factual_verification = run_factual_verification(parsed, body.incident_note)
    return {
        "rendered_prompt": rendered,
        "gemini_result": res,
        "identity_check": identity_check,
        "factual_verification": factual_verification,
        "sandbox_isolated": True,
    }


# ---------------------------------------------------------------------------
# Testing & Evaluation Endpoints
# ---------------------------------------------------------------------------
@app.get("/api/evaluation/ground-truth")
def api_ground_truth_preview():
    cases = load_ground_truth()
    return {"total_cases": len(cases), "cases": cases}


def _unconfigured_gemini_eval_response() -> Dict[str, Any]:
    return {
        "executed": False,
        "status": "Not Run",
        "reason": "API_KEY_NOT_CONFIGURED: GEMINI_API_KEY is not configured in .env.",
        "specs": get_model_specs(),
    }


@app.post("/api/evaluation/validation")
def api_run_validation(body: EvalValidationIn):
    if body.mode != "deterministic_non_ai" and not is_gemini_configured():
        return _unconfigured_gemini_eval_response()
    return run_validation_audit(
        prompt_id=body.prompt_id,
        model_name=body.model_name,
        limit=body.limit,
        mode=body.mode,
    )


@app.get("/api/evaluation/validation/export/{fmt}")
def api_export_validation(
    fmt: str,
    prompt_id: str = "extraction_v3",
    mode: str = "deterministic_non_ai",
    model_name: Optional[str] = None,
):
    actual_mode = "deterministic_non_ai" if mode == "deterministic_non_ai" else "gemini"
    slug = f"{'deterministic_non_ai_rules' if actual_mode == 'deterministic_non_ai' else prompt_id}_{actual_mode}"
    ext_map = {"json": "json", "csv": "csv", "xlsx": "xlsx"}
    if fmt not in ext_map:
        raise HTTPException(status_code=400, detail="Format must be json, csv, or xlsx.")
    target_model = model_name or ("deterministic-rule-baseline" if actual_mode == "deterministic_non_ai" else GEMINI_FAST_MODEL)
    model_slug = f"{slug}_{target_model.replace('/', '_')}"
    eval_specific = RESULTS_DIR / "evaluation" / f"validation_audit_{model_slug}.{ext_map[fmt]}"
    legacy_path = RESULTS_DIR / f"validation_audit_{slug}.{ext_map[fmt]}"
    path = eval_specific if eval_specific.exists() else legacy_path
    if not path.exists():
        raise HTTPException(status_code=404, detail="Run this validation audit first to generate the export file.")
    return FileResponse(path, filename=path.name)


@app.get("/api/evaluation/export/{experiment}/{fmt}")
def api_export_experiment_artifact(experiment: str, fmt: str):
    ext_map = {"json": "json", "csv": "csv", "xlsx": "xlsx"}
    if fmt not in ext_map:
        raise HTTPException(status_code=400, detail="Format must be json, csv, or xlsx.")
    file_map = {
        "reliability": f"reliability_10run.{ext_map[fmt]}",
        "comparison": f"model_comparison.{ext_map[fmt]}",
        "alternative_comparison": f"alternative_model_comparison.{ext_map[fmt]}",
        "reconciliation": f"evaluation_metrics_reconciliation.{ext_map[fmt]}",
        "automated_productivity": f"automated_productivity_comparison.{ext_map[fmt]}",
        "improvement": f"v1_v2_v3_experiment.{ext_map[fmt]}",
        "hallucinations": f"hallucination_ledger.{ext_map[fmt]}",
    }
    if experiment not in file_map:
        raise HTTPException(status_code=404, detail="Unknown evaluation artifact category.")
    path = RESULTS_DIR / "evaluation" / file_map[experiment]
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"{experiment} export file not generated yet.")
    return FileResponse(path, filename=path.name)


@app.post("/api/evaluation/reliability")
def api_run_reliability(body: EvalReliabilityIn):
    if not is_gemini_configured():
        return _unconfigured_gemini_eval_response()
    return run_reliability_10x(
        incident_id=body.incident_id,
        prompt_id=body.prompt_id,
        model_name=body.model_name,
        runs=body.runs,
    )


@app.post("/api/evaluation/comparison")
def api_run_comparison(body: EvalComparisonIn):
    if not is_gemini_configured():
        return _unconfigured_gemini_eval_response()
    return run_model_comparison(
        prompt_id=body.prompt_id,
        limit=body.limit,
        comparison_model=body.comparison_model,
        is_alternative=body.is_alternative,
    )


@app.post("/api/evaluation/improvement")
def api_run_improvement(body: EvalImprovementIn):
    if not is_gemini_configured():
        return _unconfigured_gemini_eval_response()
    return run_controlled_improvement_experiment(model_name=body.model_name, limit=body.limit)


@app.get("/api/evaluation/runs")
def api_list_eval_runs(run_type: Optional[str] = None):
    return {"runs": list_eval_runs(run_type=run_type)}


@app.get("/api/evaluation/baseline-audit")
def api_baseline_audit():
    return get_baseline_classification_audit()


@app.get("/api/evaluation/ground-truth-audit")
def api_ground_truth_audit():
    return get_ground_truth_audit()


@app.get("/api/evaluation/hallucinations")
def api_list_hallucinations():
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM hallucination_logs ORDER BY id DESC").fetchall()
    return {"logs": [dict(r) for r in rows]}


@app.post("/api/evaluation/hallucinations")
def api_create_hallucination(body: HallucinationLogIn):
    now = utc_now_iso()
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO hallucination_logs (
                incident_id, processing_mode, prompt_id, model_name, error_type,
                original_input, problematic_output, detection_method,
                description, mitigation, status, resolved, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                body.incident_id,
                body.processing_mode,
                body.prompt_id,
                body.model_name,
                body.error_type,
                body.original_input,
                body.problematic_output,
                body.detection_method,
                body.description,
                body.mitigation,
                body.status,
                1 if body.resolved else 0,
                now,
            ),
        )
        new_id = cur.lastrowid
    return {"id": new_id, "created_at": now}


@app.get("/api/evaluation/automated-productivity")
def api_automated_productivity():
    path = RESULTS_DIR / "evaluation" / "automated_productivity_comparison.json"
    if not path.exists():
        return {"available": False}
    data = json.loads(path.read_text(encoding="utf-8"))
    data["available"] = True
    return data


@app.get("/api/evaluation/productivity")
def api_list_productivity():
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM productivity_logs ORDER BY id DESC").fetchall()
    logs = []
    for r in rows:
        d = dict(r)
        ai_total_min = (d["ai_processing_seconds"] / 60.0) + d["human_review_minutes"]
        d["time_saved_minutes"] = round(d["manual_minutes"] - ai_total_min, 2)
        d["time_saved_pct"] = round(((d["manual_minutes"] - ai_total_min) / d["manual_minutes"]) * 100.0, 1) if d["manual_minutes"] > 0 else 0.0
        logs.append(d)
    return {"logs": logs}


@app.post("/api/evaluation/productivity")
def api_create_productivity(body: ProductivityLogIn):
    now = utc_now_iso()
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO productivity_logs (
                task_label, processing_mode, record_count, manual_minutes,
                ai_processing_seconds, human_review_minutes, manual_quality_score,
                ai_assisted_quality_score, rubric_notes, notes, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                body.task_label,
                body.processing_mode,
                body.record_count,
                body.manual_minutes,
                body.ai_processing_seconds,
                body.human_review_minutes,
                body.manual_quality_score,
                body.ai_assisted_quality_score,
                body.rubric_notes,
                body.notes,
                now,
            ),
        )
        new_id = cur.lastrowid
    return {"id": new_id, "created_at": now}


# ---------------------------------------------------------------------------
# Single-Service Production Frontend Serving + SPA Route Refresh Fallback
# ---------------------------------------------------------------------------
FRONTEND_DIST_DIR = BASE_DIR / "frontend" / "dist"
if (FRONTEND_DIST_DIR / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIST_DIR / "assets")), name="frontend-assets")


@app.get("/{full_path:path}", include_in_schema=False)
def serve_spa(full_path: str):
    if full_path.startswith("api/") or full_path == "api":
        raise HTTPException(status_code=404, detail="API endpoint not found.")
    if FRONTEND_DIST_DIR.is_dir():
        if full_path:
            candidate = (FRONTEND_DIST_DIR / full_path).resolve()
            if candidate.is_file() and candidate.is_relative_to(FRONTEND_DIST_DIR.resolve()):
                return FileResponse(candidate)
        index_html = FRONTEND_DIST_DIR / "index.html"
        if index_html.is_file():
            return FileResponse(index_html)
    return {"service": "SteelSync API", "status": "ok", "public_demo_mode": is_public_demo_mode()}
