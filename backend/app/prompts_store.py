"""Prompt library loader, renderer, and override persistence."""

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from .config import PROMPTS_DIR, SCHEMAS_DIR
from .db import get_conn, utc_now_iso


def _compute_prompt_hash(prompt_obj: Dict[str, Any]) -> str:
    canonical = json.dumps(prompt_obj.get("blocks", {}), sort_keys=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:12]


def load_schema(schema_filename: str) -> Dict[str, Any]:
    path = SCHEMAS_DIR / schema_filename
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def list_prompts() -> List[Dict[str, Any]]:
    """Load all prompt templates from prompts/ and apply any DB overrides."""
    overrides: Dict[str, Dict[str, Any]] = {}
    with get_conn() as conn:
        for row in conn.execute("SELECT prompt_id, prompt_json FROM prompt_overrides").fetchall():
            overrides[row["prompt_id"]] = json.loads(row["prompt_json"])

    prompts: List[Dict[str, Any]] = []
    for path in sorted(PROMPTS_DIR.rglob("*.json")):
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        pid = data["prompt_id"]
        if pid in overrides:
            merged = overrides[pid]
            merged["is_customized"] = True
            merged["content_hash"] = _compute_prompt_hash(merged)
            prompts.append(merged)
        else:
            data["is_customized"] = False
            data["content_hash"] = _compute_prompt_hash(data)
            prompts.append(data)
    return prompts


def get_prompt(prompt_id: str) -> Optional[Dict[str, Any]]:
    for p in list_prompts():
        if p["prompt_id"] == prompt_id:
            return p
    return None


def save_prompt_override(prompt_id: str, updated_data: Dict[str, Any]) -> Dict[str, Any]:
    """Save an edited prompt into SQLite prompt_overrides and append version history if changed."""
    existing = get_prompt(prompt_id)
    if not existing:
        raise ValueError(f"Prompt '{prompt_id}' not found.")

    merged = {**existing, **updated_data, "prompt_id": prompt_id}
    now = utc_now_iso()
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO prompt_overrides (prompt_id, prompt_json, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(prompt_id) DO UPDATE SET
                prompt_json = excluded.prompt_json,
                updated_at = excluded.updated_at
            """,
            (prompt_id, json.dumps(merged), now),
        )
    merged["is_customized"] = True
    return merged


def reset_prompt_override(prompt_id: str) -> Optional[Dict[str, Any]]:
    with get_conn() as conn:
        conn.execute("DELETE FROM prompt_overrides WHERE prompt_id = ?", (prompt_id,))
    return get_prompt(prompt_id)


def render_prompt_text(prompt_obj: Dict[str, Any], replacements: Dict[str, str]) -> str:
    """Render the 6 mandatory blocks cleanly and substitute placeholders."""
    blocks = prompt_obj["blocks"]
    constraints_str = "\n".join(f"- {c}" for c in blocks["constraints"])
    examples_str = json.dumps(blocks["examples"], indent=2)

    full_text = (
        f"Role:\n{blocks['role']}\n\n"
        f"Context:\n{blocks['context']}\n\n"
        f"Task:\n{blocks['task']}\n\n"
        f"Constraints:\n{constraints_str}\n\n"
        f"Examples:\n{examples_str}\n\n"
        f"Format:\n{blocks['format']}"
    )
    for key, val in replacements.items():
        full_text = full_text.replace(key, val)
    return full_text
