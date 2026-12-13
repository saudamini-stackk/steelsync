"""Generate the 2-3 page SteelSync Case Study #132 PDF Report using headless Google Chrome."""

import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT_PDF = ROOT / "documentation" / "SteelSync_Case_Study_Report.pdf"

HTML_CONTENT = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <title>SteelSync — Case Study #132 Report</title>
  <style>
    @page { size: A4; margin: 16mm 16mm 16mm 16mm; }
    body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; color: #18181b; font-size: 10.5pt; line-height: 1.48; }
    header { border-bottom: 2px solid #d97706; padding-bottom: 8px; margin-bottom: 14px; }
    h1 { font-size: 17pt; margin: 0 0 2px 0; color: #09090b; }
    .sub { font-size: 9.5pt; color: #52525b; margin: 0; }
    h2 { font-size: 12pt; color: #b45309; margin: 14px 0 6px 0; border-left: 3px solid #f59e0b; padding-left: 8px; }
    table { width: 100%; border-collapse: collapse; margin: 8px 0 12px 0; font-size: 9.2pt; }
    th, td { border: 1px solid #d4d4d8; padding: 5px 7px; text-align: left; }
    th { background: #18181b; color: #fbbf24; }
    ul { margin: 4px 0 10px 18px; padding: 0; }
    li { margin-bottom: 3px; }
    .callout { background: #fffbeb; border: 1px solid #f59e0b; padding: 8px 10px; border-radius: 4px; font-size: 9.5pt; margin: 10px 0; }
    code { background: #f4f4f5; padding: 1px 4px; border-radius: 3px; font-size: 9pt; }
  </style>
</head>
<body>
  <header>
    <h1>SteelSync — Incident &amp; Complaint Root-Cause Summariser</h1>
    <p class="sub">Case Study No. 132 (Variant B) • AI and Prompt Engineering • Jamshedpur Manufacturing Plant • Tagline: From incidents to intelligence.</p>
  </header>

  <h2>1. Executive Summary &amp; Business Problem</h2>
  <p>
    SteelSync's Jamshedpur steel manufacturing plant receives approximately 150 unstructured near-miss incident notes per month across Morning, Evening, and Night shifts. Free-text reporting obscures cross-shift hazard patterns, consumes manual spreadsheet collation time, and risks inconsistent classification. SteelSync addresses the core business question—<strong>"Which hazards repeat across shifts?"</strong>—through a four-stage prompt-chain web application built with React, Tailwind CSS, FastAPI, Pandas, SQLite, and the Google Gemini API, governed by JSON Schema validation gates and mandatory human supervisor review.
  </p>

  <h2>2. Four-Stage Architecture &amp; Validation Gates</h2>
  <table>
    <thead>
      <tr><th>Stage</th><th>Operation &amp; Prompt Contract</th><th>Deterministic Gate / Verification</th></tr>
    </thead>
    <tbody>
      <tr><td><strong>Stage 1</strong></td><td>Synthetic Incident Input (110 notes)</td><td>Validates <code>INC###</code> IDs, shift enums, minimum note length, and duplicate IDs (<code>stage1_input_validation.schema.json</code>).</td></tr>
      <tr><td><strong>Stage 2</strong></td><td>Extraction (<code>extraction_v1/v2/v3</code>) + Classification (<code>classification_v1</code>)</td><td>Separates observed facts &amp; explicit contributing conditions from <code>possible_root_cause</code>; runs multi-check factual verification (quotation, metadata, injury, blame).</td></tr>
      <tr><td><strong>Stage 3</strong></td><td>Cross-Shift Counting (<code>counting_v1</code>)</td><td>Independent Pandas count verification across Morning, Evening, Night &amp; Unknown shifts; separates ambiguous observations; generates formula-driven Excel workbook.</td></tr>
      <tr><td><strong>Stage 4</strong></td><td>Structured Report (<code>report_generation_v1</code>)</td><td>Splits safety assertions into atomic lines bound to <code>report_version</code>; hard-blocks final approval (<code>HTTP 409</code>) until human supervisor signs off every line.</td></tr>
    </tbody>
  </table>

  <h2>3. Prompt Engineering, Evaluation &amp; Honest Status</h2>
  <p>
    All six prompt templates follow a strict six-block structure (<strong>1. Role, 2. Context, 3. Task, 4. Constraints, 5. Examples, 6. Format</strong>) with explicit negative constraints, reusable placeholders, and JSON schemas. Controlled extraction experiments alter one variable per iteration: <strong>V1</strong> (baseline) → <strong>V2</strong> (tightened negative constraint against root-cause speculation) → <strong>V3</strong> (added ambiguous incident few-shot example while holding V2 constraints constant).
  </p>
  <ul>
    <li><strong>Deterministic Non-AI Baseline Audit (Executed — 35 Isolated Ground-Truth Cases):</strong> Initial baseline yielded 23 Correct, 12 Partly Correct, 0 Wrong, 0 Unverifiable (65.71% strict). Root-cause investigation uncovered 4 keyword-collision errors (<code>guard</code>/<code>shield</code>—now corrected) and 8 notes where generator metadata roles were omitted from prose.</li>
    <li><strong>Live Gemini API Evaluations (Not Run — Pending <code>GEMINI_API_KEY</code>):</strong> Live 35-case validation, 10-run reliability, fast vs. reasoning model comparison, and V1–V3 controlled AI experiments have not been executed without an API key and remain transparently marked <em>Not Run</em>.</li>
    <li><strong>Productivity Comparison:</strong> Timing &amp; quality-rubric logging is implemented in the Evaluation Workbench; manual stopwatch measurements remain pending field recording.</li>
  </ul>

  <h2>4. Responsible AI, Limitations &amp; Go/No-Go Decision</h2>
  <div class="callout">
    <strong>Operational Deployment Status: PENDING EVALUATION / NO-GO FOR OPERATIONAL DEPLOYMENT.</strong><br/>
    SteelSync is scoped strictly as an educational prototype. Live AI evaluation gates remain incomplete without a configured Gemini API key, and autonomous safety sign-off is permanently prohibited.
  </div>
  <ul>
    <li><strong>Human-in-the-Loop Necessity:</strong> Quotation matching confirms a phrase exists in source text but cannot prove semantic correctness; shift supervisors must verify every safety statement before approval.</li>
    <li><strong>AI-Use Disclosure:</strong> Antigravity assisted with software engineering, debugging, and verification; Google Gemini API provides configurable fast/reasoning inference when configured; deterministic Python rules provide the Non-AI offline baseline.</li>
  </ul>
</body>
</html>
"""


def main():
    chrome = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
    with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8") as tf:
        tf.write(HTML_CONTENT)
        html_path = tf.name

    with tempfile.TemporaryDirectory() as user_dir:
        subprocess.run(
            [
                chrome,
                "--headless=new",
                "--disable-gpu",
                "--no-sandbox",
                f"--user-data-dir={user_dir}",
                "--no-pdf-header-footer",
                f"--print-to-pdf={OUT_PDF}",
                f"file://{html_path}",
            ],
            check=True,
        )
    print(f"Generated {OUT_PDF} ({OUT_PDF.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
