# Quantum Cricket — 10,000-record cleaning metadata

This directory contains aggregate metadata for the normalized export. The complete match/player/score-grid CSV tables and ZIP archive are **not stored in this public repository** pending written provider permission for bulk redistribution.

## Dataset summary

- Source: `quantum_10000_matches.parquet`
- Source rows: 10,000
- Source columns: 13
- Unique match IDs: 10,000
- Normalized rows: 10,000 matches; 13,778 innings; 41,309 batting rows; 26,197 bowling rows; 40,006 overs; 205,149 populated score-grid outcomes; 40 tooltip records
- Availability: 6,879 matches have both scorecard and scoregrid; 9 have scorecard only; 1 has scoregrid only; 3,111 retain fixture metadata only
- JSON parsing errors: 0

## Files

- `data_quality.csv`: aggregate row counts and definitions.
- `cleaning_report.json`: machine-readable cleaning rules, source hash and availability counts.

## Interpretation

- Incomplete detailed records are flagged, not discarded.
- `deliveries` refers only to populated provider score-grid slots `b1`–`b12`; it is not a guaranteed complete ball-event feed or legal-ball sequence.
- The original Parquet file was not modified.
- Raw match, player and delivery exports must not be published here until written provider permission confirms bulk extraction and redistribution rights. See [API access policy](../../docs/API_ACCESS.md) and [historical endpoint research](../../docs/historical-data-endpoint-research.md).
