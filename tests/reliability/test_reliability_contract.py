"""Reliability test contract checks (verifies honest Not Run behavior without API key)."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from fastapi.testclient import TestClient  # noqa: E402
from app.config import is_gemini_configured  # noqa: E402
from app.main import app  # noqa: E402


def test_reliability_honestly_reports_not_run_without_api_key():
    if is_gemini_configured():
        return
    with TestClient(app) as client:
        res = client.post(
            "/api/evaluation/reliability",
            json={"incident_id": "INC001", "prompt_id": "extraction_v3", "runs": 10},
        )
        assert res.status_code == 200
        data = res.json()
        assert data["executed"] is False
        assert data["status"] == "Not Run"
