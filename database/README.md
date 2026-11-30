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


## Strict clean-match subset

The filtering utility `tools/filter_clean_quantum_db.py` builds a separate database containing only matches that pass all of these checks:

1. Both original scorecard and scoregrid payloads are present.
2. Exactly two innings are present.
3. Innings totals and batting/bowling player rows exist for both innings.
4. Essential batting fields (player name, runs, balls, fours, sixes and status) are non-null.
5. Essential bowling fields (player name, overs, runs, wickets, wides and no-balls) are non-null.
6. Over and populated delivery-outcome rows exist, their outcome codes are non-empty, and their counts match the match-quality manifest.
7. Original source JSON payloads are retained for each selected match.

For the supplied 10,000-match snapshot this selected **6,879 clean matches**; **3,121** were excluded (3,111 fixture-only, 9 scorecard-only, 1 scoregrid-only). The excluded IDs and reasons are exported separately. The original source database is not modified.

Run locally:

```bash
python tools/filter_clean_quantum_db.py \
  --source-db ./quantum_10000_cricket.db \
  --output-dir ./quantum_6879_clean_database
```

The utility creates a filtered SQLite database, a self-contained SQL dump, a compressed SQL dump, a clean match-ID list, an excluded-match list and a verification summary. It runs SQLite integrity and foreign-key checks and restores the SQL dump into a scratch database to compare table counts.

**Delivery-data limitation:** `delivery_outcomes` means populated provider score-grid slots. It is not proof of a complete legal-ball sequence or per-ball batter/non-striker identity. Missing events are never invented.

The full data files are not checked into this public repository pending written provider permission for bulk redistribution. Commit schema, scripts and aggregate metadata only; keep the actual bulk export in authorized storage.
