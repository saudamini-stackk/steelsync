"""Validation, Factual Verification, Analytics & Gate Tests for SteelSync."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

import openpyxl  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
import app.config as cfg  # noqa: E402
import app.db as db_mod  # noqa: E402
import app.evaluation as eval_mod  # noqa: E402
import app.pipeline as pipe_mod  # noqa: E402
import app.main as main_mod  # noqa: E402
from app.main import app  # noqa: E402
from app.pipeline import run_stage1_validation  # noqa: E402
from app.prompts_store import list_prompts  # noqa: E402


@pytest.fixture(autouse=True)
def isolated_db_and_results(tmp_path, monkeypatch):
    """Ensure pytest uses an isolated temporary SQLite DB and results dir."""
    test_db = tmp_path / "test_steelsync.db"
    test_results = tmp_path / "results"
    test_results.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(cfg, "DB_PATH", test_db)
    monkeypatch.setattr(db_mod, "DB_PATH", test_db)
    monkeypatch.setattr(cfg, "RESULTS_DIR", test_results)
    monkeypatch.setattr(pipe_mod, "RESULTS_DIR", test_results)
    monkeypatch.setattr(eval_mod, "RESULTS_DIR", test_results)
    monkeypatch.setattr(main_mod, "RESULTS_DIR", test_results)
    db_mod.init_db()
    yield test_results


def test_prompts_have_six_blocks_and_single_variable_versions():
    prompts = list_prompts()
    assert len(prompts) >= 6
    by_id = {p["prompt_id"]: p for p in prompts}
    for p in prompts:
        blocks = p["blocks"]
        for req in ["role", "context", "task", "constraints", "examples", "format"]:
            assert req in blocks and blocks[req], f"{p['prompt_id']} missing {req}"
        assert any("negative constraint" in c.lower() for c in blocks["constraints"])
        assert len(p["placeholders"]) >= 1
        assert len(p["version_history"]) >= 1
        assert p["version"] == p["version_history"][-1]["version"], f"{p['prompt_id']} version out of sync"
        assert p.get("content_hash") and len(p["content_hash"]) == 12

    # Verify V1 -> V2 changed ONLY constraints, and V2 -> V3 changed ONLY examples
    v1, v2, v3 = by_id["extraction_v1"], by_id["extraction_v2"], by_id["extraction_v3"]
    assert v1["blocks"]["role"] == v2["blocks"]["role"] == v3["blocks"]["role"]
    assert v1["blocks"]["context"] == v2["blocks"]["context"] == v3["blocks"]["context"]
    assert v1["blocks"]["task"] == v2["blocks"]["task"] == v3["blocks"]["task"]
    assert v1["blocks"]["format"] == v2["blocks"]["format"] == v3["blocks"]["format"]
    assert v1["blocks"]["examples"] == v2["blocks"]["examples"]
    assert v1["blocks"]["constraints"] != v2["blocks"]["constraints"]
    assert v2["blocks"]["constraints"] == v3["blocks"]["constraints"]
    assert v2["blocks"]["examples"] != v3["blocks"]["examples"]


def test_zero_prompt_ground_truth_leakage():
    import json
    import re
    gt = json.loads((ROOT / "data" / "ground_truth.json").read_text(encoding="utf-8"))["cases"]
    gt_ids = {c["incident_id"] for c in gt}
    gt_notes = {c["raw_note"].strip().lower() for c in gt}
    gt_token_sets = [set(re.findall(r"[a-z0-9]+", n)) for n in gt_notes]
    for p in list_prompts():
        for ex in p["blocks"]["examples"]:
            inp = ex.get("input", {})
            assert inp.get("incident_id") not in gt_ids, f"Leakage ID in {p['prompt_id']}"
            note_txt = str(inp.get("incident_note") or inp.get("original_note") or "").strip().lower()
            assert note_txt not in gt_notes, f"Leakage note in {p['prompt_id']}"
            assert "afternoon shift" not in note_txt, f"Undocumented 'afternoon shift' example left in {p['prompt_id']}"
            ex_tokens = set(re.findall(r"[a-z0-9]+", note_txt))
            if ex_tokens:
                for gt_toks in gt_token_sets:
                    jaccard = len(ex_tokens & gt_toks) / max(len(ex_tokens | gt_toks), 1)
                    assert jaccard < 0.75, f"High token overlap ({jaccard:.2f}) in {p['prompt_id']}"
            for rec in inp.get("records", []):
                assert rec.get("incident_id") not in gt_ids, f"Leakage record ID in {p['prompt_id']}"


def test_shift_normalisation_policy_rejects_undocumented_synonyms():
    inc_m = db_mod.upsert_incident({"incident_id": "INC901", "shift": "morning", "raw_note": "Morning shift cable inspection test note."})
    inc_a = db_mod.upsert_incident({"incident_id": "INC902", "shift": "afternoon", "raw_note": "Afternoon shift valve inspection test note."})
    assert inc_m["shift"] == "Morning"
    assert inc_a["shift"] is None


def test_stage1_rejects_duplicates_and_invalid_ids():
    batch = [
        {"incident_id": "INC001", "shift": "Morning", "raw_note": "Valid near-miss incident note text here."},
        {"incident_id": "INC001", "shift": "Morning", "raw_note": "Duplicate ID incident note text here."},
        {"incident_id": "BADID", "shift": "Night", "raw_note": "Invalid ID incident note text here."},
    ]
    res = run_stage1_validation(batch)
    assert res["valid_count"] == 1
    assert res["invalid_count"] == 2
    assert res["duplicate_ids"] == ["INC001"]
    assert res["gate_passed"] is True


def test_full_pipeline_analytics_invalidation_and_supervisor_gate(isolated_db_and_results):
    with TestClient(app) as client:
        # 1. Verify 110 synthetic incidents & 35 ground-truth cases
        inc_res = client.get("/api/incidents").json()
        assert len(inc_res["incidents"]) == 110

        gt_res = client.get("/api/evaluation/ground-truth").json()
        assert gt_res["total_cases"] == 35

        # 2. Run 4-stage pipeline in deterministic Non-AI baseline mode
        pipe_res = client.post(
            "/api/pipeline/run",
            json={"prompt_id": "extraction_v3", "mode": "deterministic_non_ai", "limit": 110},
        )
        assert pipe_res.status_code == 200
        body = pipe_res.json()
        assert body["stage1"]["gate_passed"] is True
        assert body["stage2"]["processed_count"] == 110
        assert body["stage3"]["total_records_counted"] == 110
        assert body["stage4"]["generated_count"] == 110

        # 3. Verify Analytics separates Unknown shifts, Ambiguous observations, Normalised Conditions & Causal Mechanisms
        ana = client.get("/api/analytics/hazards").json()
        assert ana["unknown_shift_count"] >= 2
        by_haz = {h["hazard"]: h for h in ana["hazard_counts"]}
        for h in ana["hazard_counts"]:
            assert h["total_occurrences"] == h["morning"] + h["evening"] + h["night"] + h["unknown_shift"]
        assert "Burning odour" in by_haz
        assert by_haz["Burning odour"]["distinct_shifts"] == 0
        assert by_haz["Burning odour"]["shift_classification"] == "Unknown shift / Insufficient information"
        assert "Unusual smell" not in ana["cross_shift_recurring_hazards"]
        assert "Unusual smell" in ana["recurring_ambiguous_observations"]

        cond_rows = ana["contributing_condition_counts"]
        assert any(r["cause"] == "Suspended load swinging" and r["count"] >= 2 for r in cond_rows)
        for c_row in cond_rows:
            assert c_row["count"] == c_row["morning"] + c_row["evening"] + c_row["night"] + c_row["unknown_shift"]
            assert len(c_row["incident_ids"]) == c_row["count"]
        mech_rows = ana["explicit_causal_mechanisms"]
        assert any(m["mechanism"] == "Local extraction fan switched off" for m in mech_rows)

        # Verify ground-truth audit endpoint preserves v1.0-original and exposes v2.0-proposed
        gt_audit = client.get("/api/evaluation/ground-truth-audit").json()
        assert gt_audit["original_version"] == "v1.0-original"
        assert gt_audit["original_total_cases"] == 35
        assert gt_audit["proposed_revision"]["approval_status"] == "Pending Manual Confirmation"
        assert len(gt_audit["proposed_revision"]["annotation_change_log"]) == 8

        # 4. Verify Excel workbook has Processed_Records Table + live COUNTIFS formulas
        wb = openpyxl.load_workbook(isolated_db_and_results / "pivot_table_verification.xlsx", data_only=False)
        assert {"Processed_Records", "Hazard_Shift_Summary", "Cause_Frequency_Summary", "Pivot_Verification_Guide"}.issubset(
            set(wb.sheetnames)
        )
        assert str(wb["Hazard_Shift_Summary"]["D2"].value).startswith("=COUNTIFS(")

        # 5. Verify INC001 explicit cause & multi-fact safety statement coverage (not fixed at 2!)
        reports = client.get("/api/reports").json()["reports"]
        inc001 = next(r for r in reports if r["incident_id"] == "INC001")
        assert inc001["explicitly_stated_cause"].lower() == "oil leaking onto the walkway"
        assert inc001["possible_root_cause"] is None
        assert len(inc001["safety_statements"]) >= 5
        cats = {s["claim_category"] for s in inc001["safety_statements"]}
        assert {"Event", "Observed Hazard", "Location", "Shift", "Injury Status"}.issubset(cats)

        # 6. Verify Supervisor Gate blocks final approval while Pending
        blocked = client.post("/api/review/report/INC001/approve", json={"reviewer_name": "Supervisor", "is_automated_test": True})
        assert blocked.status_code == 409

        # Verify identical correction text is rejected
        s0 = inc001["safety_statements"][0]
        bad_corr = client.post(
            f"/api/review/statement/{s0['statement_id']}",
            json={"review_status": "Corrected", "corrected_text": s0["statement_text"], "reviewer_name": "Supervisor", "is_automated_test": True},
        )
        assert bad_corr.status_code == 400

        # Approve all statements of INC001, then approve report
        for st in inc001["safety_statements"]:
            rv = client.post(
                f"/api/review/statement/{st['statement_id']}",
                json={"review_status": "Approved", "reviewer_name": "Supervisor", "is_automated_test": True},
            )
            assert rv.status_code == 200
        approved = client.post(
            "/api/review/report/INC001/approve",
            json={"reviewer_name": "Supervisor", "is_automated_test": True},
        )
        assert approved.status_code == 200

        # 7. Editing INC001 invalidates previous approval & requires reprocessing
        edit_res = client.put(
            "/api/incidents/INC001",
            json={
                "incident_id": "INC001",
                "shift": "Morning",
                "location": "Walkway near Machine 4",
                "raw_note": "During the morning shift, an operator nearly slipped near Machine 4 after noticing oil leaking onto the walkway. Area barricaded; no injury.",
            },
        )
        assert edit_res.status_code == 200
        assert edit_res.json()["incident"]["needs_reprocessing"] == 1
        ov_after = client.get("/api/dashboard/overview").json()
        assert ov_after["metrics"]["verified_reports"] == 0
        assert ov_after["metrics"]["needs_reprocessing"] == 1

        # 8. Run 35-case deterministic baseline validation audit
        val_res = client.post(
            "/api/evaluation/validation",
            json={"prompt_id": "extraction_v3", "limit": 35, "mode": "deterministic_non_ai"},
        )
        assert val_res.status_code == 200
        assert val_res.json()["summary"]["total_cases"] == 35


def test_stage1_supports_dev_pilot_and_production_ids_without_weakening_validation():
    prod_records = [
        {"incident_id": "INC001", "shift": "Morning", "location": "Bay 1", "raw_note": "Oil leak spotted near Bay 1."},
        {"incident_id": "DEV_TEST_01", "shift": "Morning", "location": "Bay 2", "raw_note": "Cable fray observed near Bay 2."},
        {"incident_id": "BADID", "shift": "Morning", "location": "Bay 3", "raw_note": "Bad identifier record."},
    ]
    strict_res = run_stage1_validation(prod_records, allow_dev_ids=False)
    assert [r["incident_id"] for r in strict_res["validated_records"]] == ["INC001"]
    assert {r["incident_id"] for r in strict_res["rejected_records"]} == {"DEV_TEST_01", "BADID"}

    pilot_records = [
        {"incident_id": "DEV_LIVE_01", "shift": "Evening", "location": "Bay 4", "raw_note": "Steam valve hiss heard near Bay 4."},
        {"incident_id": "PILOT_03", "shift": "Evening", "location": "Panel 2", "raw_note": "Exposed copper behind plastic splash guard."},
        {"incident_id": "BAD_ID", "shift": "Night", "location": "Bay 5", "raw_note": "Unacceptable prefix should fail."},
    ]
    dev_res = run_stage1_validation(pilot_records, allow_dev_ids=True)
    assert dev_res["gate_passed"] is True
    assert [r["incident_id"] for r in dev_res["validated_records"]] == ["DEV_LIVE_01", "PILOT_03"]
    assert [r["incident_id"] for r in dev_res["rejected_records"]] == ["BAD_ID"]


def test_gemini_identity_mismatch_and_sandbox_isolation(monkeypatch):
    with db_mod.get_conn() as conn:
        # init_db() already seeds INC001..INC110; verify INC001 exists and insert isolated DEV_LIVE_01
        assert conn.execute("SELECT COUNT(*) FROM incidents WHERE incident_id = 'INC001'").fetchone()[0] == 1
        conn.execute(
            "INSERT INTO incidents (incident_id, shift, location, raw_note, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
            ("DEV_LIVE_01", "Evening", "Panel 2", "Pilot sandbox test note for identity mismatch.", "2026-12-01T09:00:00Z", "2026-12-01T09:00:00Z"),
        )

    def fake_mismatch_gemini(prompt, model_name=None, temperature=0.0):
        # Model hallucinates INC001 instead of DEV_LIVE_01
        import json
        payload = {
            "incident_id": "INC001",
            "who": "electrician",
            "shift": "Evening",
            "date": None,
            "time": None,
            "location": "Panel 2",
            "incident_type": "near_miss",
            "description": "Test description",
            "observed_hazard": "Exposed electrical cable",
            "hazard_category": "Electrical hazard",
            "explicitly_stated_cause": None,
            "possible_root_cause": None,
            "injury_reported": None,
            "source_evidence": "Pilot sandbox test note for identity mismatch.",
            "missing_information": ["date", "time"],
        }
        return {
            "ok": True,
            "model_used": model_name or "gemini-3.5-flash-lite",
            "latency_ms": 123.4,
            "raw_text": json.dumps(payload),
            "parsed_json": payload,
            "error": None,
            "error_code": None,
        }

    monkeypatch.setattr(pipe_mod, "call_gemini_json", fake_mismatch_gemini)
    import app.main as app_main
    monkeypatch.setattr(app_main, "call_gemini_json", fake_mismatch_gemini)

    stage1 = run_stage1_validation(
        [{"incident_id": "DEV_LIVE_01", "shift": "Evening", "location": "Panel 2", "raw_note": "Pilot sandbox test note for identity mismatch."}],
        allow_dev_ids=True,
    )
    stage2 = pipe_mod.run_stage2_extraction(stage1["validated_records"], prompt_id="extraction_v3", mode="gemini")
    assert stage2["processed_count"] == 0
    assert stage2["error_count"] == 1
    assert stage2["errors"][0]["error_code"] == "INCIDENT_ID_MISMATCH"
    assert stage2["errors"][0]["returned_incident_id"] == "INC001"
    assert '"incident_id": "INC001"' in stage2["errors"][0]["raw_text"]

    # Ensure neither INC001 nor DEV_LIVE_01 got a persisted gemini_api extraction row
    with db_mod.get_conn() as conn:
        cnt = conn.execute("SELECT COUNT(*) FROM extractions WHERE processing_mode = 'gemini_api'").fetchone()[0]
        assert cnt == 0

    with TestClient(app) as client:
        # Invalid sandbox ID rejected with 400
        bad_id_res = client.post(
            "/api/prompts/test",
            json={"prompt_id": "extraction_v3", "incident_id": "BAD_PREFIX_01", "incident_note": "Some note"},
        )
        assert bad_id_res.status_code == 400

        # Mismatched model ID rejected in /api/prompts/test without DB mutation
        mismatch_sandbox = client.post(
            "/api/prompts/test",
            json={"prompt_id": "extraction_v3", "incident_id": "DEV_LIVE_01", "incident_note": "Pilot sandbox test note for identity mismatch."},
        )
        assert mismatch_sandbox.status_code == 200
        body = mismatch_sandbox.json()
        assert body["sandbox_isolated"] is True
        assert body["identity_check"]["expected_id"] == "DEV_LIVE_01"
        assert body["identity_check"]["returned_id"] == "INC001"
        assert body["identity_check"]["matched"] is False
        assert body["gemini_result"]["ok"] is False
        assert body["gemini_result"]["error_code"] == "INCIDENT_ID_MISMATCH"


def test_hazard_taxonomy_normalisation_and_null_injury_preservation(monkeypatch):
    # Oil leakage stays distinct from Wet / slippery floor
    oil_norm = pipe_mod.normalise_gemini_hazard(
        "gear oil dripping onto walkway",
        "Slip and trip hazard",
        "Crane helper noticed gear oil dripping onto the pedestrian walkway.",
    )
    assert oil_norm["canonical_observed_hazard"] == "Oil leakage"
    assert oil_norm["normalization_applied"] is True

    wet_norm = pipe_mod.normalise_gemini_hazard(
        "water pooling on shop floor",
        "Slip and trip hazard",
        "Water pooling on floor beside quench tank.",
    )
    assert wet_norm["canonical_observed_hazard"] == "Wet / slippery floor"

    # Electrical hazard precedes guard/shield wording trap
    elec_norm = pipe_mod.normalise_gemini_hazard(
        "brittle cable insulation with exposed copper behind damaged plastic splash guard",
        "Electrical hazard",
        "Electrician spotted brittle cable insulation with exposed copper conductors tucked behind a damaged plastic splash guard.",
    )
    assert elec_norm["canonical_observed_hazard"] == "Exposed electrical cable"

    # Ambiguous observations and genuinely novel hazards stay separate
    ambig_norm = pipe_mod.normalise_gemini_hazard(
        "intermittent chemical tang",
        "Ambiguous / unconfirmed hazard",
        "A storekeeper noted an intermittent chemical tang lingering inside Tool Crib 4.",
    )
    assert ambig_norm["canonical_observed_hazard"] == "intermittent chemical tang"
    assert ambig_norm["method"] == "none"

    # Stage 2b / Stage 2a sensory guard routes unsupported sensory cues into Ambiguous / unconfirmed hazard
    tang_guarded = pipe_mod.normalise_gemini_hazard(
        "Intermittent chemical tang",
        "Airborne dust / fume hazard",
        "A storekeeper noted an intermittent chemical tang lingering inside Tool Crib 4.",
        ai_classified_label="Dust and fume accumulation",
    )
    assert tang_guarded["canonical_observed_hazard"] == "Intermittent chemical tang"
    assert tang_guarded["canonical_hazard_category"] == "Ambiguous / unconfirmed hazard"
    assert tang_guarded["category_adjusted"] is True
    assert tang_guarded["normalization_applied"] is True
    assert tang_guarded["method"] == "ambiguous_sensory_guard"

    novel_norm = pipe_mod.normalise_gemini_hazard(
        "Loose scaffold toe-board",
        "Structural / housekeeping hazard",
        "Rigger noticed a loose scaffold toe-board on the upper platform.",
    )
    assert novel_norm["canonical_observed_hazard"] == "Loose scaffold toe-board"
    assert novel_norm["method"] == "preserved_novel"

    # Verify unknown injury_reported stays NULL (None), not converted to False (0)
    with db_mod.get_conn() as conn:
        conn.execute(
            "INSERT INTO incidents (incident_id, shift, location, raw_note, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
            ("PILOT_04", "Night", "Billet Cooling Bed 5", "During the night shift along Billet Cooling Bed 5, an unsecured steel floor grate shifted underfoot.", "2026-12-01T10:00:00Z", "2026-12-01T10:00:00Z"),
        )

    def fake_ok_gemini(prompt, model_name=None, temperature=0.0):
        import json
        if "cause_group" in prompt:
            return {"ok": True, "model_used": model_name or "gemini-3.5-flash-lite", "latency_ms": 50.0, "raw_text": "[]", "parsed_json": [], "error": None, "error_code": None}
        payload = {
            "incident_id": "PILOT_04",
            "who": None,
            "shift": "Night",
            "date": None,
            "time": None,
            "location": "Billet Cooling Bed 5",
            "incident_type": "near_miss",
            "description": "An unsecured steel floor grate shifted underfoot along Billet Cooling Bed 5.",
            "observed_hazard": "unsecured steel floor grate",
            "hazard_category": "Structural / housekeeping hazard",
            "explicitly_stated_cause": None,
            "possible_root_cause": None,
            "injury_reported": None,
            "source_evidence": "an unsecured steel floor grate shifted underfoot",
            "missing_information": ["who", "date", "time", "injury_reported"],
        }
        return {"ok": True, "model_used": model_name or "gemini-3.5-flash-lite", "latency_ms": 110.0, "raw_text": json.dumps(payload), "parsed_json": payload, "error": None, "error_code": None}

    monkeypatch.setattr(pipe_mod, "call_gemini_json", fake_ok_gemini)
    monkeypatch.setattr(pipe_mod, "GEMINI_BATCH_DELAY_SECONDS", 0)
    s1 = run_stage1_validation(
        [{"incident_id": "PILOT_04", "shift": "Night", "location": "Billet Cooling Bed 5", "raw_note": "During the night shift along Billet Cooling Bed 5, an unsecured steel floor grate shifted underfoot."}],
        allow_dev_ids=True,
    )
    s2 = pipe_mod.run_stage2_extraction(s1["validated_records"], prompt_id="extraction_v3", model_name="gemini-3.5-flash-lite", mode="gemini")
    assert s2["processed_count"] == 1
    assert s2["extracted_records"][0]["observed_hazard"] == "Unsecured floor grating"
    assert s2["extracted_records"][0]["injury_reported"] is None
    with db_mod.get_conn() as conn:
        row = conn.execute("SELECT injury_reported FROM extractions WHERE incident_id = 'PILOT_04' AND processing_mode = 'gemini_api'").fetchone()
        assert row["injury_reported"] is None


def test_gemini_safe_batch_resume_respects_prompt_and_source_hashes(monkeypatch):
    with db_mod.get_conn() as conn:
        conn.execute(
            "INSERT INTO incidents (incident_id, shift, location, raw_note, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
            ("PILOT_01", "Morning", "Rack B", "Gear oil dripping onto walkway near Rack B.", "2026-12-01T10:00:00Z", "2026-12-01T10:00:00Z"),
        )

    call_count = {"extraction": 0}

    def fake_gemini(prompt, model_name=None, temperature=0.0):
        import json
        if "normalized_hazard" in prompt:
            return {"ok": True, "model_used": "gemini-3.5-flash-lite", "latency_ms": 20.0, "raw_text": "[]", "parsed_json": [], "error": None, "error_code": None}
        call_count["extraction"] += 1
        payload = {
            "incident_id": "PILOT_01",
            "who": None,
            "shift": "Morning",
            "date": None,
            "time": None,
            "location": "Rack B",
            "incident_type": "near_miss",
            "description": "Gear oil dripping onto walkway near Rack B.",
            "observed_hazard": "Oil leakage",
            "hazard_category": "Slip and trip hazard",
            "explicitly_stated_cause": None,
            "possible_root_cause": None,
            "injury_reported": None,
            "source_evidence": "Gear oil dripping onto walkway",
            "missing_information": ["who", "date", "time", "injury_reported"],
        }
        return {"ok": True, "model_used": "gemini-3.5-flash-lite", "latency_ms": 95.0, "raw_text": json.dumps(payload), "parsed_json": payload, "error": None, "error_code": None}

    monkeypatch.setattr(pipe_mod, "call_gemini_json", fake_gemini)
    monkeypatch.setattr(pipe_mod, "GEMINI_BATCH_DELAY_SECONDS", 0)

    rec_v1 = [{"incident_id": "PILOT_01", "shift": "Morning", "location": "Rack B", "raw_note": "Gear oil dripping onto walkway near Rack B."}]
    # Run 1: processes 1 record
    r1 = pipe_mod.run_stage2_extraction(rec_v1, prompt_id="extraction_v3", model_name="gemini-3.5-flash-lite", mode="gemini", skip_existing=True)
    assert r1["processed_count"] == 1
    assert call_count["extraction"] == 1

    # Run 2: identical note + prompt + model -> skips safely
    r2 = pipe_mod.run_stage2_extraction(rec_v1, prompt_id="extraction_v3", model_name="gemini-3.5-flash-lite", mode="gemini", skip_existing=True)
    assert r2["processed_count"] == 0
    assert r2["skipped_existing_count"] == 1
    assert call_count["extraction"] == 1

    # Run 3: changed source note -> invalidates resume key and re-extracts
    rec_edited = [{"incident_id": "PILOT_01", "shift": "Morning", "location": "Rack B", "raw_note": "Gear oil dripping heavily onto pedestrian walkway near Rack B."}]
    r3 = pipe_mod.run_stage2_extraction(rec_edited, prompt_id="extraction_v3", model_name="gemini-3.5-flash-lite", mode="gemini", skip_existing=True)
    assert r3["processed_count"] == 1
    assert call_count["extraction"] == 2

    # Run 4: different prompt_id (`extraction_v2`) -> different prompt_id & prompt_hash -> re-extracts
    r4 = pipe_mod.run_stage2_extraction(rec_edited, prompt_id="extraction_v2", model_name="gemini-3.5-flash-lite", mode="gemini", skip_existing=True)
    assert r4["processed_count"] == 1
    assert call_count["extraction"] == 3


def test_sensory_chemical_mist_and_floor_grate_normalisation():
    # 1. Unconfirmed sensory observations with wrong airborne/mechanical categories -> Ambiguous / unconfirmed hazard
    sound_obs = pipe_mod.normalise_gemini_hazard(
        "Strange humming sound",
        "Mechanical / machine guarding",
        "Operator heard a strange humming sound behind panel 9 during inspection.",
    )
    assert sound_obs["canonical_observed_hazard"] == "Strange humming sound"
    assert sound_obs["canonical_hazard_category"] == "Ambiguous / unconfirmed hazard"
    assert sound_obs["category_adjusted"] is True
    assert sound_obs["method"] == "ambiguous_sensory_guard"

    # 2. Genuine source-supported chemical hazards must NOT be suppressed by sensory guard
    chem_leak = pipe_mod.normalise_gemini_hazard(
        "Solvent leak near storage drum",
        "Slip and trip hazard",
        "Storekeeper smelled solvent and noticed solvent leaking from a cracked drum valve onto the tray.",
    )
    assert chem_leak["canonical_hazard_category"] != "Ambiguous / unconfirmed hazard"
    assert chem_leak["method"] != "ambiguous_sensory_guard"

    burnt_cable = pipe_mod.normalise_gemini_hazard(
        "Burnt odour from frayed power cable",
        "Electrical hazard",
        "Electrician smelled burning odour coming from a frayed power cable behind the shear motor.",
    )
    assert burnt_cable["canonical_observed_hazard"] == "Exposed electrical cable"
    assert burnt_cable["canonical_hazard_category"] == "Electrical hazard"

    # 3. Caustic mist & acid mist retain chemical specificity (not merged into Dust and fume accumulation)
    caustic_res = pipe_mod.normalise_gemini_hazard(
        "Caustic mist",
        "Airborne dust / fume hazard",
        "Caustic mist drifted into the aisle because the exhaust scrubber damper remained closed.",
        ai_classified_label="Dust and fume accumulation",
    )
    assert caustic_res["canonical_observed_hazard"] == "Caustic mist"
    assert caustic_res["canonical_hazard_category"] == "Airborne dust / fume hazard"
    assert caustic_res["normalization_applied"] is False
    assert caustic_res["method"] == "preserved_chemical_specificity"

    acid_res = pipe_mod.normalise_gemini_hazard(
        "Acid mist escaping exhaust hood",
        "Airborne dust / fume hazard",
        "Acid mist escaped past a partially open exhaust hood on Pickling Tank Line 2.",
    )
    assert acid_res["canonical_observed_hazard"] == "Acid mist escaping exhaust hood"
    assert acid_res["method"] == "preserved_chemical_specificity"

    # 4. Floor grate synonyms normalize to canonical Unsecured floor grating under Structural / housekeeping hazard
    grate_res = pipe_mod.normalise_gemini_hazard(
        "Unsecured steel floor grate",
        "Slip and trip hazard",
        "During the night shift along Billet Cooling Bed 5, an unsecured steel floor grate shifted underfoot.",
    )
    assert grate_res["canonical_observed_hazard"] == "Unsecured floor grating"
    assert grate_res["canonical_hazard_category"] == "Structural / housekeeping hazard"
    assert grate_res["raw_observed_hazard"] == "Unsecured steel floor grate"
    assert grate_res["raw_hazard_category"] == "Slip and trip hazard"
    assert grate_res["category_adjusted"] is True
    assert grate_res["normalization_applied"] is True


def test_llm_client_503_retry_and_persistent_failure(monkeypatch):
    import sys
    import types as pytypes
    import app.llm_client as llm_mod

    monkeypatch.setattr(llm_mod, "GEMINI_API_KEY", "dummy-test-key-not-real")
    monkeypatch.setattr(llm_mod, "is_gemini_configured", lambda: True)
    monkeypatch.setattr(llm_mod.time, "sleep", lambda _s: None)

    # Inject lightweight fake google.genai module so no network calls occur
    class _HttpOptions:
        def __init__(self, timeout=None):
            self.timeout = timeout

    class _GenerateContentConfig:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    # Scenario A: two temporary 503 errors followed by a clean 200 JSON success
    call_counter = {"n": 0}

    class _ModelsSuccessAfter503:
        def generate_content(self, model, contents, config):
            call_counter["n"] += 1
            if call_counter["n"] <= 2:
                raise RuntimeError("503 UNAVAILABLE. {'error': {'code': 503, 'message': 'High demand', 'status': 'UNAVAILABLE'}}")
            resp = pytypes.SimpleNamespace(
                text='{"ok_payload": true}',
                usage_metadata=pytypes.SimpleNamespace(prompt_token_count=10, candidates_token_count=5, total_token_count=15),
            )
            return resp

    class _ClientA:
        def __init__(self, api_key=None, http_options=None):
            assert http_options.timeout == int(llm_mod.GEMINI_FAST_TIMEOUT_SECONDS * 1000)
            self.models = _ModelsSuccessAfter503()

    fake_genai = pytypes.ModuleType("google.genai")
    fake_genai.Client = _ClientA
    fake_genai.types = pytypes.SimpleNamespace(HttpOptions=_HttpOptions, GenerateContentConfig=_GenerateContentConfig)
    fake_google = pytypes.ModuleType("google")
    fake_google.genai = fake_genai
    monkeypatch.setitem(sys.modules, "google", fake_google)
    monkeypatch.setitem(sys.modules, "google.genai", fake_genai)

    res_ok = llm_mod.call_gemini_json("test prompt", model_name="gemini-3.5-flash-lite", max_retries=2)
    assert res_ok["ok"] is True
    assert res_ok["model_used"] == "gemini-3.5-flash-lite"
    assert res_ok["parsed_json"] == {"ok_payload": True}
    assert res_ok["attempt_count"] == 3
    assert [a["error_code"] for a in res_ok["attempts"]] == ["SERVICE_UNAVAILABLE", "SERVICE_UNAVAILABLE", None]

    # Scenario B: persistent 503 beyond max 2 retries stops after 3 total attempts without model swap or baseline fallback
    persist_counter = {"n": 0}

    class _ModelsPersistent503:
        def generate_content(self, model, contents, config):
            persist_counter["n"] += 1
            raise RuntimeError("503 UNAVAILABLE: overloaded")

    class _ClientB:
        def __init__(self, api_key=None, http_options=None):
            self.models = _ModelsPersistent503()

    fake_genai.Client = _ClientB
    res_fail = llm_mod.call_gemini_json("test prompt", model_name="gemini-3.8-flash", max_retries=2)
    assert res_fail["ok"] is False
    assert res_fail["is_ai"] is True
    assert res_fail["error_code"] == "SERVICE_UNAVAILABLE"
    assert res_fail["model_used"] == "gemini-3.8-flash"
    assert res_fail["parsed_json"] is None
    assert res_fail["attempt_count"] == 3
    assert persist_counter["n"] == 3


def test_interrupted_batch_resume_completes_downstream_stages_and_prevents_duplicates(monkeypatch):
    import json

    with db_mod.get_conn() as conn:
        for iid, sh, loc, note in [
            ("DEV_R01", "Morning", "Bay 1", "Gear oil dripping onto walkway near Bay 1."),
            ("DEV_R02", "Evening", "Bay 2", "Loose steel floor grate shifted near Bay 2."),
        ]:
            conn.execute(
                "INSERT INTO incidents (incident_id, shift, location, raw_note, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                (iid, sh, loc, note, "2026-12-01T10:00:00Z", "2026-12-01T10:00:00Z"),
            )

    # First batch run: DEV_R01 succeeds extraction, DEV_R02 fails with SERVICE_UNAVAILABLE; Stage 4 report not yet created for DEV_R01
    def fake_partial_gemini(prompt, model_name=None, temperature=0.0):
        if "cause_group" in prompt or "COUNTING_SCHEMA" in prompt or "hazard_counts" in prompt:
            return {"ok": True, "model_used": "gemini-3.5-flash-lite", "latency_ms": 10.0, "raw_text": "[]", "parsed_json": [], "attempts": [], "error": None, "error_code": None}
        if "DEV_R02" in prompt:
            return {"ok": False, "model_used": "gemini-3.5-flash-lite", "latency_ms": 50.0, "raw_text": None, "parsed_json": None, "attempts": [{"attempt": 1, "error_code": "SERVICE_UNAVAILABLE"}], "error": "503 transient", "error_code": "SERVICE_UNAVAILABLE"}
        payload = {
            "incident_id": "DEV_R01",
            "who": None,
            "shift": "Morning",
            "date": None,
            "time": None,
            "location": "Bay 1",
            "incident_type": "Near miss",
            "description": "Gear oil dripping onto walkway near Bay 1.",
            "observed_hazard": "Oil leakage",
            "hazard_category": "Slip and trip hazard",
            "explicitly_stated_cause": None,
            "possible_root_cause": None,
            "injury_reported": None,
            "source_evidence": "Gear oil dripping onto walkway",
            "missing_information": ["who", "date", "time"],
        }
        return {"ok": True, "model_used": "gemini-3.5-flash-lite", "latency_ms": 80.0, "raw_text": json.dumps(payload), "parsed_json": payload, "attempts": [], "error": None, "error_code": None}

    monkeypatch.setattr(pipe_mod, "call_gemini_json", fake_partial_gemini)
    monkeypatch.setattr(pipe_mod, "GEMINI_BATCH_DELAY_SECONDS", 0)

    s1 = run_stage1_validation(
        [
            {"incident_id": "DEV_R01", "shift": "Morning", "location": "Bay 1", "raw_note": "Gear oil dripping onto walkway near Bay 1."},
            {"incident_id": "DEV_R02", "shift": "Evening", "location": "Bay 2", "raw_note": "Loose steel floor grate shifted near Bay 2."},
        ],
        allow_dev_ids=True,
    )
    s2_part = pipe_mod.run_stage2_extraction(s1["validated_records"], prompt_id="extraction_v3", model_name="gemini-3.5-flash-lite", mode="gemini", skip_existing=True)
    assert s2_part["processed_count"] == 1
    assert s2_part["halted_early"] is True

    # Simulate resuming when DEV_R01 already exists in `extractions` WITHOUT a report, and DEV_R02 succeeds extraction
    def fake_resume_gemini(prompt, model_name=None, temperature=0.0):
        if "cause_group" in prompt or "hazard_counts" in prompt or "safety_statements" in prompt:
            return {"ok": True, "model_used": "gemini-3.5-flash-lite", "latency_ms": 10.0, "raw_text": "[]", "parsed_json": [], "attempts": [], "error": None, "error_code": None}
        payload = {
            "incident_id": "DEV_R02",
            "who": None,
            "shift": "Evening",
            "date": None,
            "time": None,
            "location": "Bay 2",
            "incident_type": "Near miss",
            "description": "Loose steel floor grate shifted near Bay 2.",
            "observed_hazard": "Unsecured steel floor grate",
            "hazard_category": "Slip and trip hazard",
            "explicitly_stated_cause": None,
            "possible_root_cause": None,
            "injury_reported": None,
            "source_evidence": "Loose steel floor grate shifted",
            "missing_information": ["who", "date", "time"],
        }
        return {"ok": True, "model_used": "gemini-3.5-flash-lite", "latency_ms": 80.0, "raw_text": json.dumps(payload), "parsed_json": payload, "attempts": [], "error": None, "error_code": None}

    monkeypatch.setattr(pipe_mod, "call_gemini_json", fake_resume_gemini)
    # Test API endpoint downstream completion directly using INC001/INC002
    with db_mod.get_conn() as conn:
        conn.execute("UPDATE extractions SET incident_id = 'INC001' WHERE incident_id = 'DEV_R01'")
        # Put matching note hash for INC001 so skip_existing skips INC001 extraction
        inc001_note = conn.execute("SELECT raw_note FROM incidents WHERE incident_id = 'INC001'").fetchone()["raw_note"]
        import hashlib
        fc_inc = json.loads(conn.execute("SELECT factual_checks_json FROM extractions WHERE incident_id = 'INC001'").fetchone()["factual_checks_json"])
        fc_inc["source_note_hash"] = hashlib.sha256(inc001_note.encode("utf-8")).hexdigest()[:12]
        conn.execute("UPDATE extractions SET factual_checks_json = ? WHERE incident_id = 'INC001'", (json.dumps(fc_inc),))

    # Even when INC001 extraction is skipped, /api/pipeline/run must generate its missing Stage 4 report!
    with TestClient(app) as client:
        res_resume = client.post(
            "/api/pipeline/run",
            json={
                "incident_ids": ["INC001"],
                "prompt_id": "extraction_v3",
                "model_name": "gemini-3.5-flash-lite",
                "mode": "gemini",
                "skip_existing": True,
            },
        )
        assert res_resume.status_code == 200
        rj = res_resume.json()
        assert rj["stage2"]["skipped_existing_count"] == 1
        assert rj["stage2"]["processed_count"] == 0
        assert "INC001" in rj["stage4"]["resumed_downstream_ids"]
        assert rj["stage4"]["generated_count"] == 1

        # Verify duplicate CSV import prevention
        dup_csv = "incident_id,shift,location,raw_note\nINC001,Morning,Bay 1,Duplicate INC001 row.\n"
        up_res = client.post("/api/incidents/upload", files={"file": ("dup.csv", dup_csv.encode("utf-8"), "text/csv")})
        assert up_res.status_code == 200
        assert up_res.json()["imported_count"] == 0
        assert up_res.json()["skipped_duplicates"] == 1


def test_cross_shift_counting_fixture_and_ambiguous_separation():
    with db_mod.get_conn() as conn:
        fixture_rows = [
            # Morning + Evening + 2x Morning for Oil leakage, plus 1 Unknown shift Oil leakage
            ("DEV_C01", "Morning", "Bay 1", "Oil leakage", "Slip and trip hazard", "Oil leakage morning 1."),
            ("DEV_C02", "Morning", "Bay 2", "Oil leakage", "Slip and trip hazard", "Oil leakage morning 2."),
            ("DEV_C03", "Evening", "Bay 3", "Oil leakage", "Slip and trip hazard", "Oil leakage evening 1."),
            ("DEV_C04", None, "Bay 4", "Oil leakage", "Slip and trip hazard", "Oil leakage unknown shift."),
            # Ambiguous observation across 2 shifts -> separated into recurring_ambiguous_observations
            ("DEV_C05", "Morning", "Bay 5", "Unusual smell", "Ambiguous / unconfirmed hazard", "Unusual smell morning."),
            ("DEV_C06", "Night", "Bay 6", "Unusual smell", "Ambiguous / unconfirmed hazard", "Unusual smell night."),
            # Single-shift repeated hazard (2x Night) -> Single known shift
            ("DEV_C07", "Night", "Bay 7", "Hot slag splash", "Thermal / molten splash hazard", "Slag splash night 1."),
            ("DEV_C08", "Night", "Bay 8", "Hot slag splash", "Thermal / molten splash hazard", "Slag splash night 2."),
        ]
        for iid, sh, loc, haz, cat, note in fixture_rows:
            conn.execute(
                "INSERT INTO incidents (incident_id, shift, location, raw_note, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                (iid, sh, loc, note, "2026-12-01T10:00:00Z", "2026-12-01T10:00:00Z"),
            )
            conn.execute(
                """
                INSERT INTO extractions (
                    incident_id, processing_mode, shift, location, observed_hazard, hazard_category,
                    source_evidence, verification_status, prompt_id, model_used, evidence_grounded,
                    schema_valid, factual_status, processed_at
                ) VALUES (?, 'gemini_api', ?, ?, ?, ?, ?, 'Pending supervisor review', 'extraction_v3', 'gemini-3.5-flash-lite', 1, 1, 'Pending human verification', ?)
                """,
                (iid, sh, loc, haz, cat, note, "2026-12-01T10:00:00Z"),
            )

    s3 = pipe_mod.run_stage3_counting_and_verify(mode="gemini_api", run_ai_counting_prompt=False)
    assert s3["total_records_counted"] == 8
    assert s3["unknown_shift_count"] == 1
    assert s3["cross_shift_recurring_hazards"] == ["Oil leakage"]
    assert s3["recurring_ambiguous_observations"] == ["Unusual smell"]

    by_haz = {h["hazard"]: h for h in s3["hazard_counts"]}
    assert by_haz["Oil leakage"]["morning"] == 2
    assert by_haz["Oil leakage"]["evening"] == 1
    assert by_haz["Oil leakage"]["night"] == 0
    assert by_haz["Oil leakage"]["unknown_shift"] == 1
    assert by_haz["Oil leakage"]["total_occurrences"] == 4
    assert by_haz["Oil leakage"]["distinct_shifts"] == 2
    assert by_haz["Oil leakage"]["recurs_across_shifts"] is True
    assert by_haz["Oil leakage"]["shift_classification"] == "Recurring across shifts"

    assert by_haz["Unusual smell"]["is_ambiguous"] is True
    assert by_haz["Unusual smell"]["distinct_shifts"] == 2
    assert by_haz["Unusual smell"]["recurs_across_shifts"] is False

    assert by_haz["Hot slag splash"]["distinct_shifts"] == 1
    assert by_haz["Hot slag splash"]["shift_classification"] == "Single known shift"


def test_supervisor_gate_all_reviewed_one_rejected_blocks_and_reprocess_invalidates():
    pipe_mod.run_stage2_extraction(
        run_stage1_validation(
            [{"incident_id": "INC001", "shift": "Morning", "location": "Machine 4", "raw_note": "During the morning shift near Machine 4, an operator noticed oil leaking onto the walkway. No injury was reported."}]
        )["validated_records"],
        mode="deterministic_non_ai",
    )
    pipe_mod.run_stage4_report_generation(["INC001"], mode="deterministic_non_ai")

    with TestClient(app) as client:
        rep = next(r for r in client.get("/api/reports?mode=deterministic_non_ai").json()["reports"] if r["incident_id"] == "INC001")
        stmts = rep["safety_statements"]
        assert len(stmts) >= 3

        # Review EVERY statement: approve all except last, mark last Rejected (zero pending statements remain)
        for st in stmts[:-1]:
            r_ok = client.post(
                f"/api/review/statement/{st['statement_id']}",
                json={"review_status": "Approved", "reviewer_name": "Supervisor", "is_automated_test": True},
            )
            assert r_ok.status_code == 200

        rej_stmt = stmts[-1]
        r_rej = client.post(
            f"/api/review/statement/{rej_stmt['statement_id']}",
            json={"review_status": "Rejected", "reviewer_name": "Supervisor", "reviewer_comment": "Rejected claim", "is_automated_test": True},
        )
        assert r_rej.status_code == 200

        # Backend MUST still block approval (HTTP 409) when pending == [] but one statement is Rejected
        blocked = client.post("/api/review/report/INC001/approve?mode=deterministic_non_ai", json={"reviewer_name": "Supervisor", "is_automated_test": True})
        assert blocked.status_code == 409
        detail = blocked.json()["detail"]
        assert detail["pending_statements"] == []
        assert detail["rejected_statements"] == [rej_stmt["statement_id"]]

        # Resolve rejected statement via Corrected -> original statement_text preserved, then final approval succeeds
        corr_res = client.post(
            f"/api/review/statement/{rej_stmt['statement_id']}",
            json={
                "review_status": "Corrected",
                "corrected_text": rej_stmt["statement_text"].rstrip(".") + " (verified by supervisor).",
                "reviewer_name": "Supervisor",
                "reviewer_comment": "Resolved rejected statement with correction",
                "is_automated_test": True,
            },
        )
        assert corr_res.status_code == 200

        approved = client.post("/api/review/report/INC001/approve?mode=deterministic_non_ai", json={"reviewer_name": "Supervisor", "is_automated_test": True})
        assert approved.status_code == 200
        assert approved.json()["report_version"] == 1

        # Verify original wording preserved in SQLite alongside corrected_text
        with db_mod.get_conn() as conn:
            row = conn.execute("SELECT statement_text, corrected_text, review_status FROM safety_statements WHERE statement_id = ?", (rej_stmt["statement_id"],)).fetchone()
            assert row["statement_text"] == rej_stmt["statement_text"]
            assert "(verified by supervisor)" in row["corrected_text"]
            assert row["review_status"] == "Corrected"

        # Reprocessing Stage 4 increments report_version v1 -> v2 and invalidates prior supervisor approval
        pipe_mod.run_stage4_report_generation(["INC001"], mode="deterministic_non_ai")
        rep_v2 = next(r for r in client.get("/api/reports?mode=deterministic_non_ai").json()["reports"] if r["incident_id"] == "INC001")
        assert rep_v2["report_version"] == 2
        assert rep_v2["report_status"] == "Draft - Pending Supervisor Review"

        hist = client.get("/api/review/history?incident_id=INC001&include_automated=true").json()["history"]
        assert any(h["action"] == "REPROCESSING_INVALIDATED_APPROVAL" and h["report_version"] == 2 for h in hist)
        assert any(h["action"] == "FINAL_REPORT_APPROVAL" and h["report_version"] == 1 for h in hist)


def test_evaluation_raw_vs_guardrail_reliability_partial_comparison_and_v1_v3_persistence(monkeypatch):
    import json

    monkeypatch.setattr(eval_mod, "GEMINI_BATCH_DELAY_SECONDS", 0)
    gt_cases = {c["incident_id"]: c for c in eval_mod.load_ground_truth()}

    # Mock call_gemini_json to emit valid JSON with raw wording that normalise_gemini_hazard upgrades on INC001
    def fake_eval_gemini(prompt, model_name=None, temperature=0.0):
        # Match target case by finding its incident_id in prompt
        target_id = next((iid for iid in gt_cases if iid in prompt), "INC001")
        if model_name == cfg.GEMINI_REASONING_MODEL and target_id == "INC002":
            return {
                "ok": False,
                "is_ai": True,
                "error_code": "SERVICE_UNAVAILABLE",
                "error": "503 high demand",
                "model_used": model_name,
                "latency_ms": 200.0,
                "raw_text": None,
                "parsed_json": None,
                "attempts": [{"attempt": 1, "error_code": "SERVICE_UNAVAILABLE"}],
            }
        exp = dict(gt_cases[target_id]["expected"])
        raw_payload = dict(exp)
        if target_id == "INC001":
            raw_payload["observed_hazard"] = "Gear oil dripping onto pedestrian walkway"
        return {
            "ok": True,
            "is_ai": True,
            "error_code": None,
            "error": None,
            "model_used": model_name or cfg.GEMINI_FAST_MODEL,
            "latency_ms": 42.0,
            "raw_text": json.dumps(raw_payload),
            "parsed_json": raw_payload,
            "attempts": [{"attempt": 1, "ok": True, "error_code": None, "latency_ms": 42.0}],
        }

    monkeypatch.setattr(eval_mod, "call_gemini_json", fake_eval_gemini)

    # 1. Validation records raw AI + post-guardrail accuracy, missing-info, and field-level accuracy
    v_res = eval_mod.run_validation_audit(prompt_id="extraction_v3", model_name=cfg.GEMINI_FAST_MODEL, limit=2, mode="gemini")
    assert v_res["summary"]["status"] == "Completed"
    assert v_res["summary"]["raw_ai_strict_accuracy_pct"] == 100.0
    assert v_res["summary"]["strict_accuracy_pct"] == 100.0
    assert v_res["summary"]["missing_info_accuracy_pct"] == 100.0
    assert v_res["cases"][0]["raw_ai_output"]["observed_hazard"] == "Gear oil dripping onto pedestrian walkway"
    assert v_res["cases"][0]["normalized_output"]["observed_hazard"] == "Oil leakage"

    # 2. Ten-run reliability tracks canonical hashes, consistency formula, and correctness separately
    rel = eval_mod.run_reliability_10x(incident_id="INC001", prompt_id="extraction_v3", model_name=cfg.GEMINI_FAST_MODEL, runs=3)
    assert rel["summary"]["total_runs"] == 3
    assert rel["summary"]["consistency_pct"] == 100.0
    assert rel["summary"]["strict_identical_all_runs"] is True
    assert len(rel["runs"][0]["canonical_output_hash"]) == 12

    # 3. Model comparison reuses fast validation run and marks partial if reasoning model stops on 503
    cmp_res = eval_mod.run_model_comparison(prompt_id="extraction_v3", limit=2, reuse_fast_validation=True)
    assert cmp_res["fast_reused_from_validation_run_id"] is not None
    assert cmp_res["status"] == "Partial — Incomplete Comparison"
    assert cmp_res["matched_case_count"] == 1

    # 4. Controlled V1->V2->V3 persists a v1_v2_v3 run to eval_runs and reuses V3 cleanly
    imp_res = eval_mod.run_controlled_improvement_experiment(model_name=cfg.GEMINI_FAST_MODEL, limit=2, reuse_v3_validation=True)
    assert imp_res["status"] == "Completed"
    assert imp_res["v3_reused_from_validation_run_id"] is not None
    runs = eval_mod.list_eval_runs("v1_v2_v3")
    assert len(runs) == 1
    assert set(runs[0]["summary"]["results"].keys()) == {"extraction_v1", "extraction_v2", "extraction_v3"}

    # 5. Alternative model comparison persists under alternative_model_comparison without overwriting original model_comparison
    alt_res = eval_mod.run_model_comparison(
        prompt_id="extraction_v3",
        limit=2,
        reuse_fast_validation=True,
        comparison_model="gemini-3.5-flash",
        is_alternative=True,
    )
    assert alt_res["is_alternative"] is True
    assert alt_res["status"] == "Completed"
    assert alt_res["matched_case_count"] == 2
    assert "Not a Pro" in alt_res["comparison_disclaimer"] or "not a Pro" in alt_res["comparison_disclaimer"]
    assert len(eval_mod.list_eval_runs("model_comparison")) == 1
    assert len(eval_mod.list_eval_runs("alternative_model_comparison")) == 1

    # 6. Export endpoint serves alternative_comparison CSV & JSON without error
    client = TestClient(app)
    r_alt_csv = client.get("/api/evaluation/export/alternative_comparison/csv")
    assert r_alt_csv.status_code == 200
    assert "Alternative Flash Comparison" in r_alt_csv.text
    r_cmp_csv = client.get("/api/evaluation/export/comparison/csv")
    assert r_cmp_csv.status_code == 200
    assert "Higher-Capability Comparison" in r_cmp_csv.text


def test_automated_productivity_endpoints_serve_persisted_comparison(tmp_path):
    import json

    client = TestClient(app)
    # Missing file returns available: False cleanly
    r_empty = client.get("/api/evaluation/automated-productivity")
    assert r_empty.status_code == 200
    assert r_empty.json() == {"available": False}

    # Seed isolated evaluation export directory cleanly
    eval_dir = main_mod.RESULTS_DIR / "evaluation"
    eval_dir.mkdir(parents=True, exist_ok=True)
    sample_payload = {
        "matched_count": 8,
        "timing_tiers": {"1_automated_non_ai": {"total_seconds": 0.1535}},
    }
    (eval_dir / "automated_productivity_comparison.json").write_text(json.dumps(sample_payload), encoding="utf-8")
    (eval_dir / "automated_productivity_comparison.csv").write_text("incident_id,non_ai_total_10,ai_total_10\nINC001,10.0,10.0\n", encoding="utf-8")

    r_ok = client.get("/api/evaluation/automated-productivity")
    assert r_ok.status_code == 200
    assert r_ok.json()["available"] is True
    assert r_ok.json()["matched_count"] == 8

    r_csv = client.get("/api/evaluation/export/automated_productivity/csv")
    assert r_csv.status_code == 200
    assert "INC001" in r_csv.text


def test_official_validation_not_overwritten_by_newer_partial_comparison_run():
    """Newer partial comparison validation runs must never replace official 35-case Flash-Lite V3 validation."""
    import json

    with db_mod.get_conn() as conn:
        conn.execute(
            """
            INSERT INTO eval_runs (run_type, mode, prompt_id, model_name, summary_json, details_json, created_at)
            VALUES (?, 'gemini', 'extraction_v3', ?, ?, ?, ?)
            """,
            (
                "validation",
                cfg.GEMINI_FAST_MODEL,
                json.dumps(
                    {
                        "run_id": "EVAL-VAL-OFFICIAL",
                        "mode": "gemini",
                        "prompt_id": "extraction_v3",
                        "model_name": cfg.GEMINI_FAST_MODEL,
                        "status": "Completed",
                        "total_cases": 35,
                        "correct_count": 21,
                        "partly_correct_count": 14,
                        "strict_accuracy_pct": 60.0,
                        "raw_ai_strict_accuracy_pct": 57.14,
                        "acceptable_accuracy_pct": 100.0,
                    }
                ),
                json.dumps([]),
                "2026-12-10T10:00:00Z",
            ),
        )
        # Insert newer partial comparison validation run
        conn.execute(
            """
            INSERT INTO eval_runs (run_type, mode, prompt_id, model_name, summary_json, details_json, created_at)
            VALUES (?, 'gemini', 'extraction_v3', 'gemini-3.5-flash', ?, ?, ?)
            """,
            (
                "validation",
                json.dumps(
                    {
                        "run_id": "EVAL-VAL-PARTIAL-ALT",
                        "mode": "gemini",
                        "prompt_id": "extraction_v3",
                        "model_name": "gemini-3.5-flash",
                        "status": "Incomplete (Quota Exhausted)",
                        "total_cases": 21,
                        "correct_count": 13,
                        "partly_correct_count": 8,
                        "strict_accuracy_pct": 61.9,
                        "raw_ai_strict_accuracy_pct": 61.9,
                        "acceptable_accuracy_pct": 100.0,
                    }
                ),
                json.dumps([]),
                "2026-12-10T11:00:00Z",
            ),
        )
        selected = eval_mod.select_official_validation_run(
            conn, "gemini", prompt_id="extraction_v3", model_name=cfg.GEMINI_FAST_MODEL
        )
        assert selected is not None
        assert selected["summary"]["run_id"] == "EVAL-VAL-OFFICIAL"
        assert selected["summary"]["strict_accuracy_pct"] == 60.0

    client = TestClient(app)
    resp = client.get("/api/dashboard/overview?mode=gemini")
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["latest_ai_validation"]["run_id"] == "EVAL-VAL-OFFICIAL"
    assert payload["latest_ai_validation"]["strict_accuracy_pct"] == 60.0
    assert payload["latest_ai_validation"]["total_cases"] == 35


def test_comparison_validation_audit_does_not_clobber_legacy_export_and_serves_model_export(monkeypatch):
    """Comparison validation runs must keep un-suffixed legacy exports intact and export model-scoped CSV cleanly."""
    import json

    legacy_sentinel = {
        "summary": {"run_id": "EVAL-VAL-OFFICIAL", "model_name": cfg.GEMINI_FAST_MODEL, "total_cases": 35},
        "cases": [{"incident_id": f"INC{i:03d}", "score": "Correct"} for i in range(1, 36)],
    }
    legacy_json = main_mod.RESULTS_DIR / "validation_audit_extraction_v3_gemini.json"
    legacy_csv = main_mod.RESULTS_DIR / "validation_audit_extraction_v3_gemini.csv"
    legacy_json.write_text(json.dumps(legacy_sentinel), encoding="utf-8")
    legacy_csv.write_text("incident_id,model_name,score\nINC001,gemini-3.5-flash-lite,Correct\n", encoding="utf-8")

    # Seed fast-model checkpoint CSV in results/evaluation
    eval_dir = main_mod.RESULTS_DIR / "evaluation"
    eval_dir.mkdir(parents=True, exist_ok=True)
    (eval_dir / "validation_audit_extraction_v3_gemini_gemini-3.5-flash-lite.csv").write_text(
        "incident_id,model_name,score\nINC001,gemini-3.5-flash-lite,Correct\n",
        encoding="utf-8",
    )

    # Mock a 1-case gemini-3.5-flash validation execution
    monkeypatch.setattr(
        eval_mod,
        "load_ground_truth",
        lambda: [
            {
                "incident_id": "INC001",
                "raw_note": "Morning shift: Oil leaking near Rolling Mill stand 2.",
                "expected": {
                    "shift": "Morning",
                    "observed_hazard": "Oil leakage",
                    "hazard_category": "Slip / trip / housekeeping / chemical spill",
                    "explicitly_stated_cause": "Oil leaking",
                    "possible_root_cause": None,
                    "injury_reported": "Not provided",
                    "worker_role": "Not provided",
                },
            }
        ],
    )
    monkeypatch.setattr(
        eval_mod,
        "call_gemini_json",
        lambda prompt_text, model_name=None, temperature=0.0: {
            "ok": True,
            "model_used": model_name,
            "latency_ms": 120.0,
            "raw_text": "{}",
            "parsed_json": {
                "incident_id": "INC001",
                "shift": "Morning",
                "location": "Rolling Mill stand 2",
                "observed_hazard": "Oil leakage",
                "hazard_category": "Slip / trip / housekeeping / chemical spill",
                "explicitly_stated_cause": "Oil leaking",
                "possible_root_cause": None,
                "injury_reported": "Not provided",
                "worker_role": "Not provided",
                "who": "Not provided",
                "what": "Oil leakage",
                "when": "Morning shift",
                "where": "Rolling Mill stand 2",
                "source_evidence": "Oil leaking near Rolling Mill stand 2",
                "missing_information": ["worker_role", "injury_reported"],
            },
            "attempts": [{"attempt": 1, "status": "ok"}],
            "error": None,
            "error_code": None,
        },
    )

    res = eval_mod.run_validation_audit(
        prompt_id="extraction_v3",
        mode="gemini",
        limit=1,
        model_name="gemini-3.5-flash",
        use_checkpoint=False,
    )
    assert res["summary"]["model_name"] == "gemini-3.5-flash"

    # Legacy un-suffixed file must NOT be overwritten by non-fast comparison model
    preserved = json.loads(legacy_json.read_text(encoding="utf-8"))
    assert preserved["summary"]["model_name"] == cfg.GEMINI_FAST_MODEL
    assert len(preserved["cases"]) == 35

    client = TestClient(app)
    r_fast = client.get(f"/api/evaluation/validation/export/csv?prompt_id=extraction_v3&mode=gemini&model_name={cfg.GEMINI_FAST_MODEL}")
    assert r_fast.status_code == 200
    assert "gemini-3.5-flash-lite" in r_fast.text

    r_alt = client.get("/api/evaluation/validation/export/csv?prompt_id=extraction_v3&mode=gemini&model_name=gemini-3.5-flash")
    assert r_alt.status_code == 200
    assert "gemini-3.5-flash" in r_alt.text
    assert "gemini-3.5-flash-lite" not in r_alt.text


def test_stage3_corrected_by_verification_gate_and_unresolved_blocking(monkeypatch):
    """Stage 3 reports 'Corrected by Verification Gate' when Pandas overrides raw AI counts, and unresolved failures block Stage 4."""
    with db_mod.get_conn() as conn:
        conn.execute(
            "INSERT INTO incidents (incident_id, shift, location, raw_note, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
            ("INC999", "Morning", "SMS Bay 1", "Morning shift: Oil leak near SMS Bay 1 walkway.", "2026-12-10T00:00:00Z", "2026-12-10T00:00:00Z"),
        )
        conn.execute(
            """
            INSERT INTO extractions (
                incident_id, processing_mode, shift, location, observed_hazard, hazard_category,
                source_evidence, verification_status, prompt_id, model_used, evidence_grounded,
                schema_valid, factual_status, processed_at
            ) VALUES (?, 'gemini_api', 'Morning', 'SMS Bay 1', 'Oil leakage',
                      'Slip / trip / housekeeping / chemical spill', 'Oil leak near SMS Bay 1 walkway.',
                      'Unverified', 'extraction_v3', 'gemini-3.5-flash-lite', 1, 1, 'Fact grounded', ?)
            """,
            ("INC999", "2026-12-10T00:00:00Z"),
        )

    monkeypatch.setattr(
        pipe_mod,
        "call_gemini_json",
        lambda prompt_text, model_name=None, temperature=0.0: {
            "ok": True,
            "model_used": model_name or "gemini-3.5-flash-lite",
            "latency_ms": 50.0,
            "raw_text": "{}",
            "parsed_json": {
                "hazard_counts": [
                    {"hazard": "Oil leakage", "morning": 99, "evening": 0, "night": 0, "total_occurrences": 99}
                ]
            },
            "attempts": [{"attempt": 1, "status": "ok"}],
            "error": None,
            "error_code": None,
        },
    )
    stage3 = pipe_mod.run_stage3_counting_and_verify(
        mode="gemini_api",
        model_name="gemini-3.5-flash-lite",
        run_ai_counting_prompt=True,
    )
    assert stage3["raw_ai_discrepancies_count"] >= 1
    assert stage3["corrected_counts_applied"] is True
    assert stage3["unresolved_failures_count"] == 0
    assert stage3["stage3_status"] == "Corrected by Verification Gate"
    assert stage3["hazard_counts"][0]["total_occurrences"] == 1

    # Mock unresolved Stage 3 failure and confirm /api/pipeline/run blocks Stage 4 downstream
    monkeypatch.setattr(
        main_mod,
        "run_stage3_counting_and_verify",
        lambda mode="deterministic_non_ai", model_name=None, run_ai_counting_prompt=False: {
            "status": "Failed",
            "stage3_status": "Failed",
            "mode": mode,
            "total_processed": 1,
            "reported_hazard_records_count": 1,
            "ambiguous_records_count": 0,
            "hazard_counts": [],
            "category_counts": [],
            "cross_shift_recurring_hazards": [],
            "cross_shift_recurring_categories": [],
            "recurring_ambiguous_observations": [],
            "unknown_shift_count": 0,
            "discrepancies": ["Forced unresolved verification mismatch"],
            "raw_ai_discrepancies_count": 1,
            "corrected_counts_applied": False,
            "unresolved_failures_count": 1,
            "unsupported_claims_flagged": [],
            "verification_note": "Forced failure",
            "schema_errors": [],
            "pivot_rows": [],
            "xlsx_path": "",
        },
    )
    client = TestClient(app)
    r_block = client.post(
        "/api/pipeline/run",
        json={"mode": "deterministic_non_ai", "prompt_id": "extraction_v3", "incident_ids": ["INC999"]},
    )
    assert r_block.status_code == 200
    body = r_block.json()
    assert body["stage3"]["stage3_status"] == "Failed"
    assert body["stage3"]["unresolved_failures_count"] == 1
    assert body["stage4"]["blocked_by_stage3"] is True
    assert body["stage4"]["generated_count"] == 0


def test_supervisor_review_blocks_duplicate_decisions_and_allows_explicit_revisions():
    """Duplicate identical approvals/rejections/corrections and duplicate final approvals must be blocked cleanly without redundant audit entries."""
    with TestClient(app) as client:
        run_res = client.post(
            "/api/pipeline/run",
            json={"incident_ids": ["INC001"], "mode": "deterministic_non_ai"},
        )
        assert run_res.status_code == 200

        rep = next(
            r for r in client.get("/api/reports?mode=deterministic_non_ai").json()["reports"] if r["incident_id"] == "INC001"
        )
        stmts = rep["safety_statements"]
        assert len(stmts) >= 2
        s0 = stmts[0]

        # 1. Approve s0 once -> 200 OK
        r1 = client.post(
            f"/api/review/statement/{s0['statement_id']}",
            json={"review_status": "Approved", "reviewer_name": "Supervisor", "is_automated_test": True},
        )
        assert r1.status_code == 200

        # 2. Repeat identical Approved -> Approved -> 409 Conflict (no duplicate audit row)
        r_dup_app = client.post(
            f"/api/review/statement/{s0['statement_id']}",
            json={"review_status": "Approved", "reviewer_name": "Supervisor", "is_automated_test": True},
        )
        assert r_dup_app.status_code == 409

        # 3. Revise decision Approved -> Rejected -> 200 OK; then repeat Rejected -> Rejected -> 409 Conflict
        r_rej = client.post(
            f"/api/review/statement/{s0['statement_id']}",
            json={"review_status": "Rejected", "reviewer_name": "Supervisor", "reviewer_comment": "Needs check", "is_automated_test": True},
        )
        assert r_rej.status_code == 200
        r_dup_rej = client.post(
            f"/api/review/statement/{s0['statement_id']}",
            json={"review_status": "Rejected", "reviewer_name": "Supervisor", "reviewer_comment": "Needs check again", "is_automated_test": True},
        )
        assert r_dup_rej.status_code == 409

        # 4. Revise Rejected -> Corrected -> 200 OK; repeat identical Corrected text -> 409 Conflict
        corr_text = s0["statement_text"].rstrip(".") + " — verified phrasing."
        r_corr = client.post(
            f"/api/review/statement/{s0['statement_id']}",
            json={"review_status": "Corrected", "corrected_text": corr_text, "reviewer_name": "Supervisor", "is_automated_test": True},
        )
        assert r_corr.status_code == 200
        r_dup_corr = client.post(
            f"/api/review/statement/{s0['statement_id']}",
            json={"review_status": "Corrected", "corrected_text": corr_text, "reviewer_name": "Supervisor", "is_automated_test": True},
        )
        assert r_dup_corr.status_code == 409

        # 5. Revise Corrected -> Approved clears stale corrected_text and approves cleanly
        r_rev_app = client.post(
            f"/api/review/statement/{s0['statement_id']}",
            json={"review_status": "Approved", "reviewer_name": "Supervisor", "is_automated_test": True},
        )
        assert r_rev_app.status_code == 200
        with db_mod.get_conn() as conn:
            row = conn.execute(
                "SELECT review_status, corrected_text FROM safety_statements WHERE statement_id = ?",
                (s0["statement_id"],),
            ).fetchone()
            assert row["review_status"] == "Approved"
            assert row["corrected_text"] is None

        # Approve all remaining statements and finalise report approval once
        for st in stmts[1:]:
            res_st = client.post(
                f"/api/review/statement/{st['statement_id']}",
                json={"review_status": "Approved", "reviewer_name": "Supervisor", "is_automated_test": True},
            )
            assert res_st.status_code == 200

        fin1 = client.post(
            "/api/review/report/INC001/approve?mode=deterministic_non_ai",
            json={"reviewer_name": "Supervisor", "is_automated_test": True},
        )
        assert fin1.status_code == 200

        # 6. Duplicate final approval attempt MUST return 409 Conflict without creating redundant FINAL_REPORT_APPROVAL rows
        fin_dup = client.post(
            "/api/review/report/INC001/approve?mode=deterministic_non_ai",
            json={"reviewer_name": "Supervisor", "is_automated_test": True},
        )
        assert fin_dup.status_code == 409

        hist = client.get("/api/review/history?incident_id=INC001&include_automated=true").json()["history"]
        s0_transitions = [(h["previous_status"], h["new_status"]) for h in hist if h["statement_id"] == s0["statement_id"]]
        assert all(prev != nxt for prev, nxt in s0_transitions)
        final_approvals = [h for h in hist if h["action"] == "FINAL_REPORT_APPROVAL"]
        assert len(final_approvals) == 1


def test_inc046_field_level_classification_correction_and_original_ai_preservation():
    """Expanding safety-relevant field statements enables independent INC046 category correction while preserving original AI outputs."""
    import json

    with db_mod.get_conn() as conn:
        conn.execute(
            """
            INSERT INTO extractions (
                incident_id, processing_mode, who, date, time, shift, location, description,
                observed_hazard, hazard_category, explicitly_stated_cause, possible_root_cause,
                injury_reported, source_evidence, verification_status, prompt_id, model_used,
                evidence_grounded, schema_valid, factual_status, factual_checks_json, processed_at
            ) VALUES (?, 'gemini_api', 'Guard', NULL, '18:15', 'Evening', 'Substation exterior fence',
                      'A guard heard an abnormal clicking sound near the substation exterior fence.',
                      'Abnormal clicking sound', 'Electrical hazard', NULL, NULL, NULL,
                      'a guard heard an abnormal clicking sound near the substation exterior fence.',
                      'Unverified', 'extraction_v3', 'gemini-3.5-flash-lite', 1, 1, 'Fact grounded', '{}', ?)
            """,
            ("INC046", "2026-12-10T10:00:00Z"),
        )
        rep_json = {
            "incident_id": "INC046",
            "who": "Guard",
            "date": None,
            "time": "18:15",
            "shift": "Evening",
            "location": "Substation exterior fence",
            "incident_description": "A guard heard an abnormal clicking sound near the substation exterior fence.",
            "observed_hazard": "Abnormal clicking sound",
            "hazard_category": "Electrical hazard",
            "explicitly_stated_cause": None,
            "possible_root_cause": None,
            "injury_reported": None,
            "source_evidence": "a guard heard an abnormal clicking sound near the substation exterior fence.",
            "missing_information": ["date", "injury_reported"],
            "safety_statements": [
                {"statement_id": "INC046-gemini_api-v1-S1", "statement_text": "The incident occurred at 18:15.", "source_evidence": "18:15", "fact_check_passed": True, "review_status": "Pending"}
            ],
            "report_status": "Draft - Pending Supervisor Review",
            "verification_status": "Pending supervisor review",
        }
        conn.execute(
            """
            INSERT INTO reports (
                incident_id, processing_mode, report_version, report_json,
                report_status, prompt_id, model_used, generated_at
            ) VALUES ('INC046', 'gemini_api', 1, ?, 'Draft - Pending Supervisor Review', 'extraction_v3', 'gemini-3.5-flash-lite', ?)
            """,
            (json.dumps(rep_json), "2026-12-10T10:00:00Z"),
        )
        conn.execute(
            """
            INSERT INTO safety_statements (
                statement_id, incident_id, processing_mode, report_version,
                statement_text, source_evidence, fact_check_passed, factual_status,
                factual_checks_json, review_status
            ) VALUES ('INC046-gemini_api-v1-S1', 'INC046', 'gemini_api', 1,
                      'The incident occurred at 18:15.', '18:15', 1, 'Pending human verification',
                      '{"display_label":"Statement 01","claim_category":"Safety Fact"}', 'Pending')
            """
        )

    mig = pipe_mod.ensure_expanded_safety_statements_in_db()
    assert mig["added_statements"] >= 6

    with TestClient(app) as client:
        rep = next(r for r in client.get("/api/reports?mode=gemini_api").json()["reports"] if r["incident_id"] == "INC046")
        field_keys = {s.get("field_key") for s in rep["safety_statements"] if s.get("field_key")}
        assert {"observed_hazard", "hazard_category", "explicitly_stated_cause", "possible_root_cause", "who", "injury_reported"}.issubset(field_keys)

        haz_cat_stmt = next(s for s in rep["safety_statements"] if s.get("field_key") == "hazard_category")
        assert haz_cat_stmt["fact_check_passed"] == 0
        assert "Electrical hazard" in haz_cat_stmt["statement_text"]

        # Supervisor corrects Hazard Classification -> Ambiguous / unconfirmed hazard
        corr_res = client.post(
            f"/api/review/statement/{haz_cat_stmt['statement_id']}",
            json={
                "review_status": "Corrected",
                "corrected_text": "Assigned hazard classification: Ambiguous / unconfirmed hazard.",
                "reviewer_name": "Supervisor",
                "reviewer_comment": "Abnormal clicking alone does not establish an electrical fault.",
                "is_automated_test": True,
            },
        )
        assert corr_res.status_code == 200

        # Cannot finalise until all remaining pending fields are verified
        blocked = client.post("/api/review/report/INC046/approve?mode=gemini_api", json={"reviewer_name": "Supervisor", "is_automated_test": True})
        assert blocked.status_code == 409

        # Reviewed report reflects Ambiguous / unconfirmed hazard while preserving original AI Electrical hazard
        rep_after = next(r for r in client.get("/api/reports?mode=gemini_api").json()["reports"] if r["incident_id"] == "INC046")
        assert rep_after["hazard_category"] == "Ambiguous / unconfirmed hazard"
        assert rep_after["original_ai_output"]["hazard_category"] == "Electrical hazard"
        assert rep_after["supervisor_corrections"]["hazard_category"]["corrected_value"] == "Ambiguous / unconfirmed hazard"
        assert rep_after["supervisor_corrections"]["hazard_category"]["original_value"] == "Electrical hazard"

        with db_mod.get_conn() as conn:
            ext_row = conn.execute("SELECT hazard_category FROM extractions WHERE incident_id='INC046' AND processing_mode='gemini_api'").fetchone()
            assert ext_row["hazard_category"] == "Electrical hazard"

        # Verify remaining Pending statements and approve cleanly
        for st in rep_after["safety_statements"]:
            if st["review_status"] == "Pending":
                r_st = client.post(
                    f"/api/review/statement/{st['statement_id']}",
                    json={"review_status": "Approved", "reviewer_name": "Supervisor", "is_automated_test": True},
                )
                assert r_st.status_code == 200

        fin = client.post("/api/review/report/INC046/approve?mode=gemini_api", json={"reviewer_name": "Supervisor", "is_automated_test": True})
        assert fin.status_code == 200
        assert fin.json()["report_status"] == "Supervisor Approved"


def test_prior_scope_approved_report_marked_additional_review_when_fields_expanded():
    """Preserves prior INC001 approval history and marks report as requiring additional field review rather than silently resetting."""
    import json

    with db_mod.get_conn() as conn:
        conn.execute(
            """
            INSERT INTO extractions (
                incident_id, processing_mode, who, date, time, shift, location, description,
                observed_hazard, hazard_category, explicitly_stated_cause, possible_root_cause,
                injury_reported, source_evidence, verification_status, prompt_id, model_used,
                evidence_grounded, schema_valid, factual_status, factual_checks_json, processed_at
            ) VALUES ('INC001', 'gemini_api', 'Operator', NULL, NULL, 'Morning', 'Walkway near Machine 4',
                      'During the morning shift, an operator nearly slipped near Machine 4 after noticing oil leaking onto the walkway. No injury was reported.',
                      'Oil leakage', 'Slip and trip hazard', 'oil leaking onto the walkway', NULL, 0,
                      'oil leaking onto the walkway', 'Approved', 'extraction_v3', 'gemini-3.5-flash-lite',
                      1, 1, 'Fact supported', '{}', ?)
            """,
            ("2026-12-10T10:00:00Z",),
        )
        rep_json = {
            "incident_id": "INC001",
            "who": "Operator",
            "date": None,
            "time": None,
            "shift": "Morning",
            "location": "Walkway near Machine 4",
            "incident_description": "An operator nearly slipped near Machine 4.",
            "observed_hazard": "Oil leakage",
            "hazard_category": "Slip and trip hazard",
            "explicitly_stated_cause": "oil leaking onto the walkway",
            "possible_root_cause": None,
            "injury_reported": False,
            "source_evidence": "oil leaking onto the walkway",
            "missing_information": ["date", "time"],
            "safety_statements": [
                {"statement_id": "INC001-gemini_api-v1-S1", "statement_text": "An operator nearly slipped near Machine 4.", "source_evidence": "nearly slipped", "fact_check_passed": True, "review_status": "Approved"}
            ],
            "report_status": "Supervisor Approved",
            "verification_status": "Approved",
        }
        conn.execute(
            """
            INSERT INTO reports (
                incident_id, processing_mode, report_version, report_json,
                report_status, prompt_id, model_used, generated_at, approved_at, approved_by
            ) VALUES ('INC001', 'gemini_api', 1, ?, 'Supervisor Approved', 'extraction_v3', 'gemini-3.5-flash-lite', ?, ?, 'A. Sharma')
            """,
            (json.dumps(rep_json), "2026-12-10T10:00:00Z", "2026-12-12T05:14:04Z"),
        )
        conn.execute(
            """
            INSERT INTO safety_statements (
                statement_id, incident_id, processing_mode, report_version,
                statement_text, source_evidence, fact_check_passed, factual_status,
                factual_checks_json, review_status, reviewer_name, reviewed_at
            ) VALUES ('INC001-gemini_api-v1-S1', 'INC001', 'gemini_api', 1,
                      'An operator nearly slipped near Machine 4.', 'nearly slipped', 1, 'Human verified',
                      '{"display_label":"Statement 01","claim_category":"Safety Fact"}', 'Approved', 'A. Sharma', '2026-12-12T04:58:10Z')
            """
        )
        conn.execute(
            """
            INSERT INTO review_history (
                incident_id, processing_mode, report_version, statement_id, action,
                previous_status, new_status, comment, reviewer_name, is_automated_test, created_at
            ) VALUES ('INC001', 'gemini_api', 1, NULL, 'FINAL_REPORT_APPROVAL',
                      'Draft - Pending Supervisor Review', 'Supervisor Approved', 'Prior 4-stmt approval', 'A. Sharma', 1, '2026-12-12T05:14:04Z')
            """
        )

    mig = pipe_mod.ensure_expanded_safety_statements_in_db()
    assert "INC001:gemini_api" in mig["marked_additional_review"]

    with TestClient(app) as client:
        rep = next(r for r in client.get("/api/reports?mode=gemini_api").json()["reports"] if r["incident_id"] == "INC001")
        assert rep["report_version"] == 1
        assert rep["report_status"] == "Approved (Prior Scope) — Additional Field Review Required"
        assert rep["approved_by"] == "A. Sharma"
        assert rep["approved_at"] == "2026-12-12T05:14:04Z"
        s1 = next(s for s in rep["safety_statements"] if s["statement_id"] == "INC001-gemini_api-v1-S1")
        assert s1["review_status"] == "Approved"

        # Prior approval audit log preserved; cannot final-approve again until expanded fields reviewed
        blocked = client.post("/api/review/report/INC001/approve?mode=gemini_api", json={"reviewer_name": "A. Sharma", "is_automated_test": True})
        assert blocked.status_code == 409
        hist = client.get("/api/review/history?incident_id=INC001&include_automated=true").json()["history"]
        assert any(h["action"] == "FINAL_REPORT_APPROVAL" and h["created_at"] == "2026-12-12T05:14:04Z" for h in hist)


def test_fresh_db_hydrates_saved_results_without_api_key(tmp_path, monkeypatch):
    """Starting cleanly without an existing local DB or API key preserves all saved Gemini & baseline results."""
    import shutil
    import app.llm_client as llm_mod

    snap_src = ROOT / "results" / "seed_snapshot.json.gz"
    if not snap_src.exists():
        pytest.skip("seed_snapshot.json.gz not built")

    fresh_db = tmp_path / "fresh_portable.db"
    fresh_res = tmp_path / "fresh_results"
    fresh_res.mkdir(parents=True, exist_ok=True)
    shutil.copy2(snap_src, fresh_res / "seed_snapshot.json.gz")

    monkeypatch.setattr(cfg, "DB_PATH", fresh_db)
    monkeypatch.setattr(db_mod, "DB_PATH", fresh_db)
    monkeypatch.setattr(cfg, "RESULTS_DIR", fresh_res)
    monkeypatch.setattr(pipe_mod, "RESULTS_DIR", fresh_res)
    monkeypatch.setattr(eval_mod, "RESULTS_DIR", fresh_res)
    monkeypatch.setattr(main_mod, "RESULTS_DIR", fresh_res)
    monkeypatch.setattr(cfg, "GEMINI_API_KEY", "")
    monkeypatch.setattr(llm_mod, "GEMINI_API_KEY", "")
    monkeypatch.setattr(cfg, "is_gemini_configured", lambda: False)
    monkeypatch.setattr(llm_mod, "is_gemini_configured", lambda: False)
    monkeypatch.setattr(main_mod, "is_gemini_configured", lambda: False)

    db_mod.init_db()

    with TestClient(app) as client:
        ov = client.get("/api/dashboard/overview").json()
        assert ov["metrics"]["total_incidents"] == 110
        assert ov["metrics"]["processed_incidents"] == 110
        assert ov["metrics"]["verified_reports"] == 5
        assert ov["latest_ai_validation"]["execution_id"] == "EVAL-VAL-F03B12E3"
        assert ov["latest_ai_validation"]["strict_accuracy_pct"] == 60.0

        cfg_res = client.get("/api/config/status").json()
        assert cfg_res["configured"] is False
        assert "/Users/" not in str(llm_mod.call_gemini_json("test").get("error", ""))

        hal = client.get("/api/evaluation/hallucinations").json()["logs"]
        assert len(hal) == 25
        evals = client.get("/api/evaluation/runs").json()["runs"]
        assert any(r["run_type"] == "alternative_model_comparison" for r in evals)
        assert any(r["run_type"] == "model_comparison" for r in evals)


def test_public_demo_mode_enforces_readonly_and_preserves_exports(tmp_path, monkeypatch):
    """PUBLIC_DEMO_MODE=true hydrates cleanly without an API key, blocks API mutations with 403, and keeps exports working."""
    import shutil
    import app.llm_client as llm_mod

    snap_src = ROOT / "results" / "seed_snapshot.json.gz"
    if not snap_src.exists():
        pytest.skip("seed_snapshot.json.gz not built")

    fresh_db = tmp_path / "demo_portable.db"
    fresh_res = tmp_path / "demo_results"
    fresh_res.mkdir(parents=True, exist_ok=True)
    shutil.copy2(snap_src, fresh_res / "seed_snapshot.json.gz")
    if (ROOT / "results" / "live_ai" / "steelsync_live_pivot_verification.xlsx").exists():
        (fresh_res / "live_ai").mkdir(parents=True, exist_ok=True)
        shutil.copy2(
            ROOT / "results" / "live_ai" / "steelsync_live_pivot_verification.xlsx",
            fresh_res / "live_ai" / "steelsync_live_pivot_verification.xlsx",
        )

    monkeypatch.setattr(cfg, "DB_PATH", fresh_db)
    monkeypatch.setattr(db_mod, "DB_PATH", fresh_db)
    monkeypatch.setattr(cfg, "RESULTS_DIR", fresh_res)
    monkeypatch.setattr(pipe_mod, "RESULTS_DIR", fresh_res)
    monkeypatch.setattr(eval_mod, "RESULTS_DIR", fresh_res)
    monkeypatch.setattr(main_mod, "RESULTS_DIR", fresh_res)
    monkeypatch.setattr(cfg, "PUBLIC_DEMO_MODE", True)
    monkeypatch.setattr(cfg, "GEMINI_API_KEY", "dummy-should-remain-masked")
    monkeypatch.setattr(llm_mod, "GEMINI_API_KEY", "dummy-should-remain-masked")

    db_mod.init_db()

    with TestClient(app) as client:
        health = client.get("/api/health").json()
        assert health["public_demo_mode"] is True

        status = client.get("/api/config/status").json()
        assert status["public_demo_mode"] is True
        assert status["configured"] is False
        assert status["env_exists"] is False
        assert "dummy-should-remain-masked" not in str(status)

        ov = client.get("/api/dashboard/overview").json()
        assert ov["metrics"]["total_incidents"] == 110
        assert ov["metrics"]["verified_reports"] == 5

        assert client.get("/api/reports/export/json?mode=gemini_api").status_code == 200
        assert client.get("/api/reports/export/csv?mode=gemini_api").status_code == 200
        if (fresh_res / "live_ai" / "steelsync_live_pivot_verification.xlsx").exists():
            assert client.get("/api/analytics/export/xlsx?mode=gemini_api").status_code == 200

        blocked_calls = [
            client.get("/api/config/models/verify"),
            client.post("/api/incidents", json={"raw_note": "demo blocked"}),
            client.put("/api/incidents/INC001", json={"raw_note": "demo blocked"}),
            client.delete("/api/incidents/INC001"),
            client.post("/api/pipeline/run", json={"mode": "deterministic_non_ai"}),
            client.post("/api/review/statement/INC001-gemini_api-v1-S1", json={"decision": "Approved"}),
            client.post("/api/review/report/INC002/approve?mode=gemini_api", json={"reviewer_name": "Demo"}),
            client.put("/api/prompts/extraction_v3", json={"role": "Blocked"}),
            client.post("/api/prompts/test", json={"prompt_id": "extraction_v3", "incident_text": "test"}),
            client.post("/api/evaluation/validation?mode=deterministic_non_ai"),
        ]
        for resp in blocked_calls:
            assert resp.status_code == 403
            assert resp.json()["error"] == "PUBLIC_DEMO_READONLY"


def test_spa_history_fallback_serves_frontend_and_keeps_api_404(tmp_path, monkeypatch):
    """Single-service SPA fallback serves index.html on UI routes while preserving /api/* 404 responses."""
    fake_dist = tmp_path / "dist"
    (fake_dist / "assets").mkdir(parents=True, exist_ok=True)
    (fake_dist / "index.html").write_text("<!doctype html><html><body>SteelSync SPA</body></html>", encoding="utf-8")
    (fake_dist / "assets" / "app.js").write_text("console.log('ok');", encoding="utf-8")

    monkeypatch.setattr(main_mod, "FRONTEND_DIST_DIR", fake_dist)

    with TestClient(app) as client:
        for route in ["/", "/incidents", "/pipeline", "/analytics", "/reports", "/review", "/prompts", "/evaluation", "/responsible"]:
            r = client.get(route)
            assert r.status_code == 200
            assert "SteelSync SPA" in r.text

        api_missing = client.get("/api/this-route-does-not-exist")
        assert api_missing.status_code == 404










