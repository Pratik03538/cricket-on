# Quantum Cricket SQLite database

This folder contains the normalized database schema only. The full 10,000-match SQL data dump and SQLite database were generated locally, but are not committed to this public repository.

## Build the full local database

Inputs required:
- `quantum_10000_extracted.csv`: all 10,000 source rows with six JSON payload columns.
- `quantum_10000_cleaned/`: normalized CSV files created from the source.

Run:

```bash
python tools/build_quantum_sqlite.py \
  --cleaned-dir ./quantum_10000_cleaned \
  --source-csv ./quantum_10000_extracted.csv \
  --source-parquet ./quantum_10000_matches.parquet \
  --output-dir ./quantum_database_output
```

The builder creates:
- `quantum_10000_cricket.db` — ready-to-query SQLite database.
- `quantum_10000_cricket.sql` — self-contained SQL dump with schema and rows.
- `quantum_10000_cricket.sql.gz` — compressed SQL dump.
- `quantum_10000_sql_manifest.json` — hashes, row counts and integrity checks.

## Tables

`matches`, `source_payloads`, `innings`, `batting`, `bowling`, `overs`, `delivery_outcomes`, `tooltips`, `match_quality`, `data_quality`, and `dataset_metadata`.

Six original JSON payload columns are preserved unchanged in `source_payloads`. The normalized tables provide relational joins and indexes.

## Important data semantics

`delivery_outcomes` contains the populated `b1..b12` score-grid cells supplied by the source. It is not guaranteed to be a complete legal-ball sequence and does not provide batter/non-striker identity per delivery where the source did not supply it. Missing deliveries are not fabricated. Query `v_match_data_coverage` to filter matches by available detail.

## Provider permission

This repository is public. The full match/player/delivery dump is deliberately excluded until written provider permission confirms bulk extraction, storage and redistribution rights. See [API access policy](../docs/API_ACCESS.md) and [historical data research](../docs/historical-data-endpoint-research.md). Keep licensed or unapproved bulk exports in appropriately authorized storage, not in this public repo.
