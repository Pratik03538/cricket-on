#!/usr/bin/env python3
"""Create a strict clean-match SQLite subset from an existing Quantum DB.

Keeps matches with both scorecard and scoregrid payloads, two innings,
non-empty batting/bowling/over/delivery tables, and no missing core fields.
The source database is read-only and never modified.
"""
from __future__ import annotations
import argparse, csv, gzip, hashlib, json, shutil, sqlite3, zipfile
from datetime import datetime, timezone
from pathlib import Path

TABLES = ["matches", "source_payloads", "innings", "batting", "bowling",
          "overs", "delivery_outcomes", "tooltips", "match_quality", "data_quality"]
SELECTION = """
SELECT q.match_id
FROM match_quality q
JOIN matches m USING(match_id)
JOIN source_payloads p USING(match_id)
WHERE q.has_scorecard=1 AND q.has_scoregrid=1
  AND q.quality_class='scorecard_and_grid' AND q.innings_count=2
  AND q.batting_player_rows>0 AND q.bowling_player_rows>0
  AND q.over_rows>0 AND q.delivery_rows>0
  AND NULLIF(TRIM(p.scorecard_json),'') IS NOT NULL
  AND NULLIF(TRIM(p.scoregrid_json),'') IS NOT NULL
  AND (SELECT COUNT(*) FROM innings i WHERE i.match_id=q.match_id)=2
  AND NOT EXISTS (SELECT 1 FROM innings i WHERE i.match_id=q.match_id
    AND (i.runs IS NULL OR i.wickets IS NULL OR COALESCE(i.batting_player_count,0)=0
      OR COALESCE(i.bowling_player_count,0)=0))
  AND NOT EXISTS (SELECT 1 FROM batting b WHERE b.match_id=q.match_id
    AND (b.player_name IS NULL OR TRIM(b.player_name)='' OR b.runs IS NULL
      OR b.balls IS NULL OR b.fours IS NULL OR b.sixes IS NULL OR b.status IS NULL))
  AND NOT EXISTS (SELECT 1 FROM bowling b WHERE b.match_id=q.match_id
    AND (b.player_name IS NULL OR TRIM(b.player_name)='' OR b.overs IS NULL
      OR b.runs_conceded IS NULL OR b.wickets IS NULL OR b.wides IS NULL OR b.no_balls IS NULL))
  AND NOT EXISTS (SELECT 1 FROM delivery_outcomes d WHERE d.match_id=q.match_id
    AND (d.outcome_code IS NULL OR TRIM(d.outcome_code)=''))
  AND (SELECT COUNT(*) FROM batting b WHERE b.match_id=q.match_id)=q.batting_player_rows
  AND (SELECT COUNT(*) FROM bowling b WHERE b.match_id=q.match_id)=q.bowling_player_rows
  AND (SELECT COUNT(*) FROM overs o WHERE o.match_id=q.match_id)=q.over_rows
  AND (SELECT COUNT(*) FROM delivery_outcomes d WHERE d.match_id=q.match_id)=q.delivery_rows
ORDER BY m.match_start_utc,q.match_id
"""

def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source-db", type=Path, required=True)
    p.add_argument("--output-dir", type=Path, default=Path("quantum_clean_output"))
    p.add_argument("--zip-path", type=Path)
    a = p.parse_args()
    source, out = a.source_db.resolve(), a.output_dir.resolve()
    if not source.is_file():
        p.error(f"Source database not found: {source}")
    out.mkdir(parents=True, exist_ok=True)
    db_path = out / "quantum_clean_cricket.db"
    sql_path = out / "quantum_clean_cricket.sql"
    gz_path = out / "quantum_clean_cricket.sql.gz"
    for path in (db_path, sql_path, gz_path):
        if path.exists():
            path.unlink()

    src = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
    src.row_factory = sqlite3.Row
    src.execute("PRAGMA query_only=ON")
    source_total = src.execute("SELECT COUNT(*) FROM matches").fetchone()[0]
    ids = [r[0] for r in src.execute(SELECTION)]
    if not ids or len(set(ids)) != len(ids):
        raise RuntimeError("Strict selection returned zero rows or duplicate match IDs")

    marks = ",".join("?" for _ in ids)
    excluded = src.execute(f"""
      SELECT m.match_id,m.match_name,m.match_status,m.match_start_utc,q.quality_class,
             q.has_scorecard,q.has_scoregrid,q.innings_count,q.batting_player_rows,
             q.bowling_player_rows,q.over_rows,q.delivery_rows
      FROM matches m JOIN match_quality q USING(match_id)
      WHERE q.match_id NOT IN ({marks}) ORDER BY m.match_start_utc,m.match_id
    """, ids).fetchall()
    with (out / "excluded_matches.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(excluded[0].keys() if excluded else ["match_id"])
        w.writerows(tuple(r) for r in excluded)
    with (out / "clean_match_ids.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["match_id"])
        w.writerows((x,) for x in ids)

    copy_src = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
    dest = sqlite3.connect(db_path)
    copy_src.backup(dest)
    copy_src.close()
    dest.execute("PRAGMA foreign_keys=ON")
    with dest:
        dest.execute("CREATE TEMP TABLE keep_match_ids(match_id TEXT PRIMARY KEY)")
        dest.executemany("INSERT INTO keep_match_ids VALUES (?)", ((x,) for x in ids))
        for table in ("delivery_outcomes", "overs", "batting", "bowling", "innings",
                      "source_payloads", "match_quality", "matches"):
            dest.execute(f"DELETE FROM {table} WHERE match_id NOT IN (SELECT match_id FROM keep_match_ids)")
        dest.execute("UPDATE match_quality SET quality_class='clean_scorecard_and_grid'")
        dest.execute("DELETE FROM data_quality")
        counts = {t: dest.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                  for t in TABLES if t != "data_quality"}
        metrics = [
            ("source_matches_total", source_total, "Total rows in original source DB"),
            ("clean_matches_selected", len(ids), "Matches passing strict scorecard and scoregrid checks"),
            ("excluded_matches", len(excluded), "Excluded rows listed in excluded_matches.csv"),
        ] + [(f"clean_{k}_rows", v, f"Rows in clean table {k}") for k, v in counts.items()]
        metrics += [("essential_null_fields", 0, "No missing essential fields in selected matches")]
        dest.executemany("INSERT INTO data_quality(metric,value,definition) VALUES (?,?,?)", metrics)
        metadata = {
            "subset_name": "Clean scorecard + scoregrid match subset",
            "selection_rule": "Both scorecard and scoregrid; exactly two innings; source payloads present; core batting/bowling/innings/delivery fields non-null; normalized row counts match quality manifest.",
            "selected_match_count": str(len(ids)),
            "excluded_match_count": str(len(excluded)),
            "source_database": source.name,
            "source_database_sha256": sha256(source),
            "delivery_semantics": "Populated provider score-grid slots only; not guaranteed full legal-ball events or per-ball batter/non-striker identity.",
            "publication_note": "Do not publicly redistribute bulk data without written provider permission.",
            "created_utc": datetime.now(timezone.utc).isoformat(),
        }
        dest.executemany("INSERT OR REPLACE INTO dataset_metadata(key,value) VALUES (?,?)", metadata.items())
        dest.execute("DROP TABLE keep_match_ids")
    dest.execute("VACUUM")

    integrity = dest.execute("PRAGMA integrity_check").fetchone()[0]
    fk_errors = dest.execute("PRAGMA foreign_key_check").fetchall()
    null_checks = {
        "innings": dest.execute("SELECT COUNT(*) FROM innings WHERE runs IS NULL OR wickets IS NULL OR batting_player_count=0 OR bowling_player_count=0").fetchone()[0],
        "batting": dest.execute("SELECT COUNT(*) FROM batting WHERE TRIM(player_name)='' OR runs IS NULL OR balls IS NULL OR fours IS NULL OR sixes IS NULL OR status IS NULL").fetchone()[0],
        "bowling": dest.execute("SELECT COUNT(*) FROM bowling WHERE TRIM(player_name)='' OR overs IS NULL OR runs_conceded IS NULL OR wickets IS NULL OR wides IS NULL OR no_balls IS NULL").fetchone()[0],
        "delivery_outcomes": dest.execute("SELECT COUNT(*) FROM delivery_outcomes WHERE outcome_code IS NULL OR TRIM(outcome_code)=''").fetchone()[0],
    }
    if integrity != "ok" or fk_errors or any(null_checks.values()):
        raise RuntimeError(f"Database validation failed: {integrity}; FK={len(fk_errors)}; nulls={null_checks}")
    final_counts = {t: dest.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in TABLES}
    if final_counts["matches"] != len(ids) or final_counts["source_payloads"] != len(ids):
        raise RuntimeError(f"Unexpected filtered counts: {final_counts}")

    with sql_path.open("w", encoding="utf-8", newline="\n") as f:
        f.write("-- Clean match subset: complete scorecard + provider scoregrid.\n")
        f.write("-- Delivery outcomes are populated score-grid cells, not a guaranteed legal-ball archive.\n")
        f.write("-- Do not publicly redistribute bulk provider data without written permission.\n")
        for statement in dest.iterdump():
            f.write(statement + "\n")
    with sql_path.open("rb") as inp, gzip.open(gz_path, "wb", compresslevel=9) as out_gz:
        shutil.copyfileobj(inp, out_gz, 1024 * 1024)
    dest.close()
    src.close()

    # Verify SQL dump restore and compare every table count.
    restore_path = out / "_sql_restore_check.db"
    if restore_path.exists():
        restore_path.unlink()
    restored = sqlite3.connect(restore_path)
    restored.executescript(sql_path.read_text(encoding="utf-8"))
    restore_integrity = restored.execute("PRAGMA integrity_check").fetchone()[0]
    restore_fk_errors = restored.execute("PRAGMA foreign_key_check").fetchall()
    restored_counts = {t: restored.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in TABLES}
    restored.close()
    restore_path.unlink()
    if restore_integrity != "ok" or restore_fk_errors or restored_counts != final_counts:
        raise RuntimeError("SQL dump restore validation failed")

    manifest = {
        "source_database": source.name,
        "source_matches": source_total,
        "selected_matches": len(ids),
        "excluded_matches": len(excluded),
        "table_rows": final_counts,
        "essential_null_fields": null_checks,
        "integrity_check": integrity,
        "foreign_key_errors": len(fk_errors),
        "sql_restore_integrity_check": restore_integrity,
        "sql_restore_foreign_key_errors": len(restore_fk_errors),
        "sql_restore_row_counts_match": restored_counts == final_counts,
        "quality_rule": "strict scorecard + scoregrid + two innings + complete essential scorecard and populated scoregrid outcome fields",
        "delivery_limit": "Score-grid outcomes only; full legal-ball events and per-ball batter identities are not guaranteed.",
        "files": {x.name: {"bytes": x.stat().st_size, "sha256": sha256(x)}
                  for x in (db_path, sql_path, gz_path)},
    }
    (out / "cleaning_summary.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    zip_path = a.zip_path.resolve() if a.zip_path else out.parent / "quantum_clean_database_bundle.zip"
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for x in (db_path, sql_path, gz_path, out/"clean_match_ids.csv",
                  out/"excluded_matches.csv", out/"cleaning_summary.json"):
            z.write(x, x.name)
    manifest["zip"] = {"path": str(zip_path), "bytes": zip_path.stat().st_size, "sha256": sha256(zip_path)}
    print(json.dumps(manifest, indent=2))

if __name__ == "__main__":
    main()
