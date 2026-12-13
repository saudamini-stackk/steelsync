"""Model comparison test contract checks."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from fastapi.testclient import TestClient  # noqa: E402
from app.config import is_gemini_configured  # noqa: E402
from app.main import app  # noqa: E402


def test_model_comparison_specs_and_not_run_without_key():
    with TestClient(app) as client:
        cfg = client.get("/api/config/status").json()
        assert "fast_model" in cfg and "reasoning_model" in cfg
        assert len(cfg["reference_specs"]) >= 2
        assert "gemini-3.5-flash-lite" in cfg["reference_specs"]
        assert "gemini-3.8-flash" in cfg["reference_specs"]

        if not is_gemini_configured():
            res = client.post(
                "/api/evaluation/comparison",
                json={"prompt_id": "extraction_v3", "limit": 5},
            )
            assert res.status_code == 200
            data = res.json()
            assert data["executed"] is False
            assert data["status"] == "Not Run"
