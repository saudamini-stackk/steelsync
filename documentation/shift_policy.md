# SteelSync — Shift-Normalisation Policy

## 1. Canonical Shift Values
SteelSync recognises strictly four shift states across dataset ingestion, prompt examples, baseline extraction, analytics, and exports:
- `Morning`
- `Evening`
- `Night`
- `Unknown` (represented as `null` in structured extraction JSON and `Unknown` in analytics/pivot tables)

## 2. Normalisation Rules
1. **Explicit Match Only:** Only explicit occurrences of `morning` (`morning shift`), `evening` (`evening shift`), or `night` (`night shift`) map to `Morning`, `Evening`, or `Night`.
2. **No Undocumented Synonym Mapping:** Terms such as `"afternoon"` or `"graveyard"` are **not** silently mapped to `Evening` or `Night`. Unrecognised shift wording is preserved as a validation warning while canonical shift is recorded as `null` / `Unknown`.
3. **No Timestamp Inference:** Canonical shift is **never** inferred from `time` values (e.g., `16:40`), because Jamshedpur plant shift handover boundaries are not defined in Case Study #132.
4. **Contradictory Shifts:** If both structured shift metadata and note text specify conflicting named shifts, the conflict is flagged for human verification rather than silently overwritten.
5. **Cross-Shift Counting Rule:** Only named canonical shifts (`Morning`, `Evening`, `Night`) increment `distinct_shifts`. `Unknown` shift occurrences are counted in `unknown_shift` and included in `Total = Morning + Evening + Night + Unknown`, never inflating `distinct_shifts`.
