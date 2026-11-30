#!/usr/bin/env python3
"""Build the full local Quantum Cricket SQLite DB and SQL dump from CSV exports."""
from __future__ import annotations
import argparse, csv, gzip, hashlib, json, sqlite3
from pathlib import Path

RAW_JSON = ["innings_json", "scorecard_json", "scoregrid_json",
            "tooltips_json", "fixture_raw_json", "detail_response_json"]
FILES = {
    "matches": "matches.csv", "innings": "innings.csv", "batting": "batting.csv",
    "bowling": "bowling.csv", "overs": "overs.csv",
    "delivery_outcomes": "deliveries.csv", "tooltips": "tooltips.csv",
    "match_quality": "match_quality.csv", "data_quality": "data_quality.csv",
}
SURROGATE_IDS = {"batting_id", "bowling_id", "over_id", "delivery_id"}

def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()

def convert(value: str, declared_type: str):
    if value == "":
        return None
    if value in ("True", "true"):
        return 1
    if value in ("False", "false"):
        return 0
    return int(value) if declared_type.upper() == "INTEGER" else value

def import_csv(conn, table: str, path: Path) -> int:
    info = list(conn.execute(f"PRAGMA table_info({table})"))
    types = {row[1]: row[2] for row in info}
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames or not set(reader.fieldnames).issubset(types):
            raise ValueError(f"Unexpected columns in {path}: {reader.fieldnames}")
        columns = reader.fieldnames
        sql = f"INSERT INTO {table} ({','.join(columns)}) VALUES ({','.join('?' for _ in columns)})"
        batch, count = [], 0
        for row in reader:
            batch.append(tuple(convert(row[c], types[c]) for c in columns))
            if len(batch) >= 5000:
                conn.executemany(sql, batch)
                count += len(batch)
                batch.clear()
        if batch:
            conn.executemany(sql, batch)
            count += len(batch)
    return count

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cleaned-dir", type=Path, required=True)
    p.add_argument("--source-csv", type=Path, required=True,
                   help="Extracted source CSV with all six original JSON payload columns")
    p.add_argument("--schema", type=Path, default=Path("database/schema.sql"))
    p.add_argument("--source-parquet", type=Path)
    p.add_argument("--output-dir", type=Path, default=Path("quantum_database_output"))
    a = p.parse_args()
    for path in [a.source_csv, a.schema, *[a.cleaned_dir / f for f in FILES.values()]]:
        if not path.exists():
            raise FileNotFoundError(path)
    a.output_dir.mkdir(parents=True, exist_ok=True)
    db = a.output_dir / "quantum_10000_cricket.db"
    dump = a.output_dir / "quantum_10000_cricket.sql"
    zipped = a.output_dir / "quantum_10000_cricket.sql.gz"
    manifest_path = a.output_dir / "quantum_10000_sql_manifest.json"
    for path in (db, dump, zipped):
        if path.exists():
            path.unlink()

    conn = sqlite3.connect(db)
    conn.execute("PRAGMA foreign_keys=ON")
    conn.executescript(a.schema.read_text(encoding="utf-8"))
    conn.execute("BEGIN")
    counts = {"matches": import_csv(conn, "matches", a.cleaned_dir / FILES["matches"])}

    cols = ["match_id", *RAW_JSON]
    insert = f"INSERT INTO source_payloads ({','.join(cols)}) VALUES ({','.join('?' for _ in cols)})"
    payload_count, json_errors, batch = 0, 0, []
    with a.source_csv.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not set(cols).issubset(reader.fieldnames or []):
            raise ValueError("Source CSV is missing one or more JSON columns")
        for row in reader:
            payloads = [row.get(c, "") for c in RAW_JSON]
            for raw in payloads:
                try:
                    json.loads(raw)
                except Exception:
                    json_errors += 1
            batch.append((row["match_id"], *payloads))
            if len(batch) >= 250:
                conn.executemany(insert, batch)
                payload_count += len(batch)
                batch.clear()
        if batch:
            conn.executemany(insert, batch)
            payload_count += len(batch)
    if json_errors:
        raise ValueError(f"Invalid JSON payload count: {json_errors}")
    counts["source_payloads"] = payload_count

    for table in ("innings", "batting", "bowling", "overs",
                  "delivery_outcomes", "tooltips", "match_quality", "data_quality"):
        counts[table] = import_csv(conn, table, a.cleaned_dir / FILES[table])

    parquet_hash = sha256(a.source_parquet) if a.source_parquet and a.source_parquet.exists() else ""
    metadata = {
        "dataset_name": "Quantum Cricket 10,000-match normalized dataset",
        "source_csv": a.source_csv.name,
        "source_parquet_sha256": parquet_hash,
        "source_json_parse_errors": "0",
        "delivery_semantics": "Populated provider score-grid slots only; not guaranteed complete legal-ball events",
        "publication_note": "Do not publish bulk data publicly without written provider redistribution permission.",
    }
    conn.executemany("INSERT INTO dataset_metadata(key,value) VALUES (?,?)", metadata.items())
    conn.commit()
    integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
    foreign_keys = list(conn.execute("PRAGMA foreign_key_check"))
    if integrity != "ok" or foreign_keys:
        raise RuntimeError(f"Database validation failed: {integrity}; FK errors={len(foreign_keys)}")

    with dump.open("w", encoding="utf-8", newline="\n") as f:
        f.write("-- Full Quantum Cricket database dump.\n")
        f.write("-- delivery_outcomes are score-grid slots, not a guaranteed legal-ball event feed.\n")
        f.write("-- Do not publish bulk data without written provider permission.\n")
        f.write("PRAGMA foreign_keys=OFF;\n")
        for statement in conn.iterdump():
            f.write(statement + "\n")
        f.write("PRAGMA foreign_keys=ON;\nPRAGMA integrity_check;\nPRAGMA foreign_key_check;\n")
    with dump.open("rb") as src, gzip.open(zipped, "wb", compresslevel=9) as dst:
        for block in iter(lambda: src.read(1024 * 1024), b""):
            dst.write(block)
    manifest = {
        "counts": counts, "source_json_parse_errors": json_errors,
        "integrity_check": integrity, "foreign_key_errors": len(foreign_keys),
        "files": {x.name: {"bytes": x.stat().st_size, "sha256": sha256(x)}
                  for x in (db, dump, zipped)},
    }
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    conn.close()
    print(json.dumps(manifest, indent=2))

if __name__ == "__main__":
    main()
