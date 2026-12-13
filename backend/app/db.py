"""SQLite database initialization, schema migrations, and helper queries for SteelSync."""

import csv
import gzip
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from . import config as cfg
from .config import DATA_DIR, DB_PATH


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@contextmanager
def get_conn():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def _table_columns(conn: sqlite3.Connection, table_name: str) -> List[str]:
    rows = conn.execute(f"PRAGMA table_info({table_name})").fetchall()
    return [r["name"] for r in rows]


def init_db() -> None:
    """Create or migrate all tables cleanly and seed synthetic incidents if empty."""
    with get_conn() as conn:
        # Check if old single-PK extractions/reports schema exists and migrate cleanly
        ext_cols = _table_columns(conn, "extractions")
        if ext_cols and "factual_status" not in ext_cols:
            conn.executescript(
                """
                DROP TABLE IF EXISTS safety_statements;
                DROP TABLE IF EXISTS reports;
                DROP TABLE IF EXISTS extractions;
                """
            )

        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS incidents (
                incident_id TEXT PRIMARY KEY,
                date TEXT,
                time TEXT,
                shift TEXT,
                location TEXT,
                raw_note TEXT NOT NULL,
                needs_reprocessing INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS extractions (
                incident_id TEXT NOT NULL,
                processing_mode TEXT NOT NULL,
                who TEXT,
                shift TEXT,
                date TEXT,
                time TEXT,
                location TEXT,
                incident_type TEXT,
                description TEXT,
                observed_hazard TEXT,
                hazard_category TEXT,
                explicitly_stated_cause TEXT,
                possible_root_cause TEXT,
                injury_reported INTEGER,
                source_evidence TEXT,
                missing_information_json TEXT,
                verification_status TEXT NOT NULL,
                prompt_id TEXT,
                model_used TEXT,
                latency_ms REAL,
                evidence_grounded INTEGER NOT NULL DEFAULT 0,
                schema_valid INTEGER NOT NULL DEFAULT 0,
                factual_status TEXT NOT NULL DEFAULT 'Pending human verification',
                factual_checks_json TEXT,
                processed_at TEXT NOT NULL,
                PRIMARY KEY (incident_id, processing_mode),
                FOREIGN KEY (incident_id) REFERENCES incidents(incident_id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS reports (
                incident_id TEXT NOT NULL,
                processing_mode TEXT NOT NULL,
                report_version INTEGER NOT NULL DEFAULT 1,
                report_json TEXT NOT NULL,
                report_status TEXT NOT NULL,
                prompt_id TEXT,
                model_used TEXT,
                generated_at TEXT NOT NULL,
                approved_at TEXT,
                approved_by TEXT,
                PRIMARY KEY (incident_id, processing_mode),
                FOREIGN KEY (incident_id) REFERENCES incidents(incident_id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS safety_statements (
                statement_id TEXT PRIMARY KEY,
                incident_id TEXT NOT NULL,
                processing_mode TEXT NOT NULL,
                report_version INTEGER NOT NULL DEFAULT 1,
                statement_text TEXT NOT NULL,
                corrected_text TEXT,
                source_evidence TEXT,
                fact_check_passed INTEGER NOT NULL DEFAULT 0,
                factual_status TEXT NOT NULL DEFAULT 'Pending human verification',
                factual_checks_json TEXT,
                review_status TEXT NOT NULL DEFAULT 'Pending',
                reviewer_comment TEXT,
                reviewer_name TEXT,
                reviewed_at TEXT,
                FOREIGN KEY (incident_id) REFERENCES incidents(incident_id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS review_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                incident_id TEXT NOT NULL,
                processing_mode TEXT,
                report_version INTEGER,
                statement_id TEXT,
                action TEXT NOT NULL,
                previous_status TEXT,
                new_status TEXT NOT NULL,
                comment TEXT,
                reviewer_name TEXT,
                is_automated_test INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS pipeline_runs (
                run_id TEXT PRIMARY KEY,
                processing_mode TEXT NOT NULL,
                prompt_id TEXT,
                model_name TEXT,
                total_received INTEGER NOT NULL DEFAULT 0,
                completed_count INTEGER NOT NULL DEFAULT 0,
                failed_count INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL,
                stage1_json TEXT,
                stage2_json TEXT,
                stage3_json TEXT,
                stage4_json TEXT,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS prompt_overrides (
                prompt_id TEXT PRIMARY KEY,
                prompt_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS eval_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_type TEXT NOT NULL,
                mode TEXT NOT NULL DEFAULT 'gemini',
                prompt_id TEXT,
                model_name TEXT,
                summary_json TEXT NOT NULL,
                details_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS hallucination_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                incident_id TEXT,
                processing_mode TEXT NOT NULL DEFAULT 'gemini_api',
                prompt_id TEXT,
                model_name TEXT,
                error_type TEXT NOT NULL,
                original_input TEXT,
                problematic_output TEXT,
                detection_method TEXT,
                description TEXT NOT NULL,
                mitigation TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Open',
                resolved INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS productivity_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_label TEXT NOT NULL,
                processing_mode TEXT NOT NULL DEFAULT 'gemini_api',
                record_count INTEGER NOT NULL,
                manual_minutes REAL NOT NULL,
                ai_processing_seconds REAL NOT NULL,
                human_review_minutes REAL NOT NULL,
                manual_quality_score REAL,
                ai_assisted_quality_score REAL,
                rubric_notes TEXT,
                notes TEXT,
                created_at TEXT NOT NULL
            );
            """
        )

        # Ensure new columns exist on older DBs if partially migrated
        inc_cols = _table_columns(conn, "incidents")
        if "needs_reprocessing" not in inc_cols:
            conn.execute("ALTER TABLE incidents ADD COLUMN needs_reprocessing INTEGER NOT NULL DEFAULT 0;")

        eval_cols = _table_columns(conn, "eval_runs")
        if "mode" not in eval_cols:
            conn.execute("ALTER TABLE eval_runs ADD COLUMN mode TEXT NOT NULL DEFAULT 'gemini';")

        hal_cols = _table_columns(conn, "hallucination_logs")
        for col, ddl in [
            ("processing_mode", "TEXT NOT NULL DEFAULT 'gemini_api'"),
            ("original_input", "TEXT"),
            ("problematic_output", "TEXT"),
            ("detection_method", "TEXT"),
            ("status", "TEXT NOT NULL DEFAULT 'Open'"),
        ]:
            if col not in hal_cols:
                conn.execute(f"ALTER TABLE hallucination_logs ADD COLUMN {col} {ddl};")

        prod_cols = _table_columns(conn, "productivity_logs")
        for col, ddl in [
            ("processing_mode", "TEXT NOT NULL DEFAULT 'gemini_api'"),
            ("rubric_notes", "TEXT"),
        ]:
            if col not in prod_cols:
                conn.execute(f"ALTER TABLE productivity_logs ADD COLUMN {col} {ddl};")

        # Seed synthetic incidents if table is empty
        count = conn.execute("SELECT COUNT(*) FROM incidents").fetchone()[0]
        if count == 0:
            _seed_from_csv(conn)

        # Hydrate persisted baseline, Live AI, supervisor demo, and evaluation records
        # when booting on a brand-new empty DB alongside results/seed_snapshot.json.gz
        ext_cnt = conn.execute("SELECT COUNT(*) FROM extractions").fetchone()[0]
        eval_cnt = conn.execute("SELECT COUNT(*) FROM eval_runs").fetchone()[0]
        hal_cnt = conn.execute("SELECT COUNT(*) FROM hallucination_logs").fetchone()[0]
        if ext_cnt == 0 and eval_cnt == 0 and hal_cnt == 0:
            _hydrate_from_seed_snapshot(conn)


def _hydrate_from_seed_snapshot(conn: sqlite3.Connection) -> bool:
    """Populate saved experimental artifacts onto a fresh DB without requiring API calls."""
    snap_path = cfg.RESULTS_DIR / "seed_snapshot.json.gz"
    if not snap_path.exists():
        return False
    snap = json.loads(gzip.decompress(snap_path.read_bytes()).decode("utf-8"))
    for table, rows in snap.items():
        if not rows:
            continue
        if table in {"eval_runs", "hallucination_logs", "productivity_logs", "review_history"}:
            cols = [c for c in rows[0].keys()]
        else:
            cols = list(rows[0].keys())
        placeholders = ", ".join("?" for _ in cols)
        col_list = ", ".join(cols)
        conn.executemany(
            f"INSERT OR IGNORE INTO {table} ({col_list}) VALUES ({placeholders})",
            [tuple(r[c] for c in cols) for r in rows],
        )
    return True


def _seed_from_csv(conn: sqlite3.Connection) -> int:
    csv_path = DATA_DIR / "synthetic_incidents.csv"
    if not csv_path.exists():
        return 0
    now = utc_now_iso()
    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = [
            (
                row["incident_id"].strip(),
                row["date"].strip() or None,
                row["time"].strip() or None,
                row["shift"].strip() or None,
                row["location"].strip() or None,
                row["raw_note"].strip(),
                0,
                now,
                now,
            )
            for row in reader
            if row.get("incident_id") and row.get("raw_note")
        ]
    before = conn.total_changes
    conn.executemany(
        """
        INSERT OR IGNORE INTO incidents
        (incident_id, date, time, shift, location, raw_note, needs_reprocessing, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )
    return conn.total_changes - before


def seed_synthetic_incidents() -> int:
    """Idempotently load synthetic_incidents.csv into SQLite without duplicating existing IDs."""
    with get_conn() as conn:
        return _seed_from_csv(conn)


def resolve_active_mode(conn: sqlite3.Connection, requested_mode: str = "auto") -> Optional[str]:
    """Resolve active processing mode ('gemini_api' or 'deterministic_non_ai') cleanly."""
    if requested_mode in {"gemini_api", "deterministic_non_ai"}:
        return requested_mode
    has_ai = conn.execute(
        "SELECT 1 FROM extractions WHERE processing_mode = 'gemini_api' LIMIT 1"
    ).fetchone()
    if has_ai:
        return "gemini_api"
    has_base = conn.execute(
        "SELECT 1 FROM extractions WHERE processing_mode = 'deterministic_non_ai' LIMIT 1"
    ).fetchone()
    return "deterministic_non_ai" if has_base else None


def list_incidents(
    shift: Optional[str] = None,
    search: Optional[str] = None,
    mode: str = "auto",
) -> List[Dict[str, Any]]:
    with get_conn() as conn:
        active_mode = resolve_active_mode(conn, mode)
        query = """
            SELECT i.*,
                   e.observed_hazard,
                   e.hazard_category,
                   e.verification_status,
                   e.processing_mode,
                   e.model_used,
                   e.prompt_id,
                   e.evidence_grounded,
                   e.factual_status,
                   r.report_status,
                   r.report_version
            FROM incidents i
            LEFT JOIN extractions e
              ON i.incident_id = e.incident_id AND e.processing_mode = ?
            LEFT JOIN reports r
              ON i.incident_id = r.incident_id AND r.processing_mode = ?
            WHERE 1=1
        """
        params: List[Any] = [active_mode or "", active_mode or ""]
        if shift and shift != "All":
            if shift == "Unknown":
                query += " AND (i.shift IS NULL OR i.shift = '')"
            else:
                query += " AND i.shift = ?"
                params.append(shift)
        if search:
            query += (
                " AND (i.incident_id LIKE ? OR i.raw_note LIKE ? OR i.location LIKE ? "
                "OR COALESCE(e.observed_hazard, '') LIKE ?)"
            )
            like = f"%{search}%"
            params.extend([like, like, like, like])
        query += " ORDER BY i.incident_id ASC"
        rows = conn.execute(query, params).fetchall()
        return [dict(r) for r in rows]


def get_incident(incident_id: str) -> Optional[Dict[str, Any]]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM incidents WHERE incident_id = ?", (incident_id,)).fetchone()
        return dict(row) if row else None


def upsert_incident(data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Create or update an incident.
    If updating an existing incident whose fields changed, invalidate prior extractions,
    reports, and supervisor approvals so stale approvals never persist.
    """
    now = utc_now_iso()
    inc_id = data["incident_id"].strip()
    new_date = (data.get("date") or "").strip() or None
    new_time = (data.get("time") or "").strip() or None
    raw_shift = (data.get("shift") or "").strip()
    new_shift = raw_shift.title() if raw_shift.lower() in {"morning", "evening", "night"} else None
    new_loc = (data.get("location") or "").strip() or None
    new_note = data["raw_note"].strip()

    with get_conn() as conn:
        existing = conn.execute("SELECT * FROM incidents WHERE incident_id = ?", (inc_id,)).fetchone()
        created_at = existing["created_at"] if existing else now
        needs_reprocess = 0

        if existing:
            changed = (
                existing["date"] != new_date
                or existing["time"] != new_time
                or existing["shift"] != new_shift
                or existing["location"] != new_loc
                or existing["raw_note"] != new_note
            )
            if changed:
                prev_reports = conn.execute(
                    "SELECT processing_mode, report_version, report_status FROM reports WHERE incident_id = ?",
                    (inc_id,),
                ).fetchall()
                if prev_reports:
                    needs_reprocess = 1
                    for pr in prev_reports:
                        conn.execute(
                            """
                            INSERT INTO review_history (
                                incident_id, processing_mode, report_version, statement_id,
                                action, previous_status, new_status, comment, reviewer_name,
                                is_automated_test, created_at
                            ) VALUES (?, ?, ?, NULL, 'INCIDENT_EDITED_INVALIDATION', ?, 'Reprocessing Required',
                                      'Source incident edited; previous report & approvals invalidated.', 'System', 0, ?)
                            """,
                            (inc_id, pr["processing_mode"], pr["report_version"], pr["report_status"], now),
                        )
                    conn.execute("DELETE FROM safety_statements WHERE incident_id = ?", (inc_id,))
                    conn.execute("DELETE FROM reports WHERE incident_id = ?", (inc_id,))
                    conn.execute("DELETE FROM extractions WHERE incident_id = ?", (inc_id,))

        conn.execute(
            """
            INSERT INTO incidents (incident_id, date, time, shift, location, raw_note, needs_reprocessing, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(incident_id) DO UPDATE SET
                date = excluded.date,
                time = excluded.time,
                shift = excluded.shift,
                location = excluded.location,
                raw_note = excluded.raw_note,
                needs_reprocessing = excluded.needs_reprocessing,
                updated_at = excluded.updated_at
            """,
            (inc_id, new_date, new_time, new_shift, new_loc, new_note, needs_reprocess, created_at, now),
        )
    return get_incident(inc_id)  # type: ignore


def delete_incident(incident_id: str) -> bool:
    now = utc_now_iso()
    with get_conn() as conn:
        existing = conn.execute("SELECT 1 FROM incidents WHERE incident_id = ?", (incident_id,)).fetchone()
        if not existing:
            return False
        conn.execute(
            """
            INSERT INTO review_history (
                incident_id, processing_mode, report_version, statement_id,
                action, previous_status, new_status, comment, reviewer_name,
                is_automated_test, created_at
            ) VALUES (?, NULL, NULL, NULL, 'INCIDENT_DELETED', 'Active', 'Deleted',
                      'Incident deleted along with associated extractions and reports.', 'User', 0, ?)
            """,
            (incident_id, now),
        )
        cur = conn.execute("DELETE FROM incidents WHERE incident_id = ?", (incident_id,))
        return cur.rowcount > 0
