# SteelSync — Problem Canvas (Case Study #132, Variant B)

| Dimension | Definition |
| :--- | :--- |
| **Title** | SteelSync (Manufacturing and Quality) — Incident and Complaint Root-Cause Summariser |
| **Location & Scale** | Single steel manufacturing plant, Jamshedpur, India (~150 incident notes/month) |
| **Primary Users** | Shift Supervisors, Plant Safety & Quality Assurance Engineers, Operations Leads |
| **Input** | Unstructured free-text synthetic near-miss incident notes across Morning, Evening, and Night shifts (CSV, Excel, or manual entry) |
| **Output** | Schema-validated structured incident JSON, cross-shift hazard frequency tables, Excel pivot verification workbook, and supervisor-reviewed safety reports |
| **Core Pain Point** | Free-text incident notes delay recognition of cross-shift recurring hazards, require heavy manual spreadsheet collation, and risk inconsistent reporting across shifts |
| **Core Business Question** | **Which hazards repeat across shifts?** |
| **Success Measures** | (1) JSON schema compliance across all 4 pipeline stages; (2) 100% deterministic count verification accuracy; (3) >=90% evidence-grounded extraction without hallucinated root causes; (4) Measurable reduction in reporting time with mandatory human sign-off |
| **Key Risks & Mitigations** | **Risk:** AI invents missing dates, shifts, or unstated root causes.<br>**Mitigation:** Strict negative constraints (V2/V3), verbatim `source_evidence` grounding check, and mandatory human-in-the-loop supervisor approval gate blocking unverified reports. |
