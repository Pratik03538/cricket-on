#!/usr/bin/env python3
"""Split a validated clean Quantum Cricket SQLite DB into 1-, 5-, and 20-over databases.

Classification uses series labels plus populated scoregrid over slots. Empty scoregrid
placeholders are removed. The input DB is opened read-only and is never modified.
"""
from __future__ import annotations
import argparse, csv, gzip, hashlib, json, shutil, sqlite3, zipfile
from collections import defaultdict
from pathlib import Path

FORMATS = {
    "1_over": {"label": "1 Over", "scheduled_overs": 1},
    "5_over": {"label": "5 Over", "scheduled_overs": 5},
    "20_over": {"label": "20 Over", "scheduled_overs": 20},
}
TABLES = ("matches", "source_payloads", "innings", "batting", "bowling", "overs",
          "delivery_outcomes", "tooltips", "match_quality", "match_format")

def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def classify(name: str) -> str:
    name = (name or "").lower()
    if "turbo classic" in name:
        return "1_over"
    if "fast 5" in name:
        return "5_over"
    if "ipl" in name or "women's premier league" in name:
        return "20_over"
    return "unclassified"

def export_sql(conn: sqlite3.Connection, path: Path) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as f:
        f.write("-- Quantum Cricket clean format-specific database\n")
        f.write("-- delivery_outcomes are populated score-grid slots, not guaranteed legal-ball events.\n")
        f.write("-- Do not publicly redistribute bulk provider data without written permission.\n")
        for statement in conn.iterdump():
            f.write(statement + "\n")

def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source-db", type=Path, required=True)
    p.add_argument("--output-dir", type=Path, default=Path("quantum_3_format_databases"))
    p.add_argument("--zip-path", type=Path)
    a = p.parse_args()
    source, output = a.source_db.resolve(), a.output_dir.resolve()
    if not source.is_file():
        p.error(f"Source database not found: {source}")
    output.mkdir(parents=True, exist_ok=True)

    src = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
    src.row_factory = sqlite3.Row
    src.execute("PRAGMA query_only=ON")
    needed = {"matches", "innings", "overs", "source_payloads", "match_quality",
              "delivery_outcomes", "batting", "bowling"}
    found_tables = {r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if not needed.issubset(found_tables):
        p.error(f"Source database is missing tables: {sorted(needed - found_tables)}")

    populated = defaultdict(dict)
    for mid, inning, count in src.execute("""
        SELECT match_id, innings_number, COUNT(*) FROM overs
        WHERE populated_delivery_slots > 0 GROUP BY match_id, innings_number
    """):
        populated[mid][inning] = count

    memberships, evidence, rejected = defaultdict(list), {}, []
    source_rows = src.execute("SELECT match_id, match_name FROM matches").fetchall()
    for row in source_rows:
        mid, name = row["match_id"], row["match_name"]
        fmt = classify(name)
        first, second = populated[mid].get(1, 0), populated[mid].get(2, 0)
        innings = src.execute("""
            SELECT innings_number, wickets, runs FROM innings
            WHERE match_id=? ORDER BY innings_number
        """, (mid,)).fetchall()
        if fmt == "1_over":
            valid = len(innings) == 2 and first == 1 and second == 1
        elif fmt == "5_over":
            valid = len(innings) == 2 and first == 5 and 1 <= second <= 5
        elif fmt == "20_over":
            valid = (len(innings) == 2 and 1 <= first <= 20
                     and (first == 20 or innings[0]["wickets"] == 10)
                     and 1 <= second <= 20)
        else:
            valid = False
        if not valid:
            rejected.append({"match_id": mid, "match_name": name, "detected_format": fmt,
                             "first_innings_populated_overs": first,
                             "second_innings_populated_overs": second})
            continue
        memberships[fmt].append(mid)
        evidence[mid] = (first, second)

    expected = {"1_over": 5354, "5_over": 1218, "20_over": 307}
    counts = {fmt: len(memberships[fmt]) for fmt in FORMATS}
    all_ids = [mid for fmt in FORMATS for mid in memberships[fmt]]
    if counts != expected or rejected or len(all_ids) != len(set(all_ids)) or len(all_ids) != len(source_rows):
        raise RuntimeError(f"Format partition failed: counts={counts}; rejected={len(rejected)}")

    basis = {
        "1_over": "Turbo Classic title plus exactly one populated scoregrid over in each innings.",
        "5_over": "Fast 5 title plus five populated first-innings overs; second innings may end early on chase.",
        "20_over": "IPL/WPL title; first innings up to 20 overs, and if shorter it must be all out (10 wickets); second innings may end early.",
    }
    summary = {
        "source_database": source.name, "source_match_count": len(source_rows),
        "format_counts": counts, "unclassified_or_rejected_matches": len(rejected),
        "classification_basis": basis,
        "delivery_semantics": "Populated source score-grid slots only; not a guaranteed full legal-ball sequence or per-ball batter/non-striker identity.",
        "formats": {},
    }
    archive = []

    for fmt, cfg in FORMATS.items():
        ids = memberships[fmt]
        folder = output / fmt
        folder.mkdir(parents=True, exist_ok=True)
        db = folder / f"quantum_{fmt}.db"
        sql = folder / f"quantum_{fmt}.sql"
        gz = folder / f"quantum_{fmt}.sql.gz"
        id_csv = folder / "match_ids.csv"
        manifest = folder / "summary.json"
        for path in (db, sql, gz):
            if path.exists():
                path.unlink()

        source_clone = sqlite3.connect(source)
        dst = sqlite3.connect(db)
        source_clone.backup(dst)
        source_clone.close()
        dst.execute("PRAGMA foreign_keys=ON")
        with dst:
            dst.execute("CREATE TEMP TABLE keep_ids(match_id TEXT PRIMARY KEY)")
            dst.executemany("INSERT INTO keep_ids VALUES (?)", ((x,) for x in ids))
            for table in ("delivery_outcomes", "overs", "batting", "bowling", "innings",
                          "source_payloads", "match_quality", "matches"):
                dst.execute(f"DELETE FROM {table} WHERE match_id NOT IN (SELECT match_id FROM keep_ids)")

            empty_over_rows = dst.execute("""
                SELECT COUNT(*) FROM overs WHERE COALESCE(populated_delivery_slots, 0)=0
            """).fetchone()[0]
            dst.execute("DELETE FROM overs WHERE COALESCE(populated_delivery_slots, 0)=0")

            dst.execute("""
                UPDATE matches SET
                  over_record_count=(SELECT COUNT(*) FROM overs o WHERE o.match_id=matches.match_id),
                  delivery_outcome_count=(SELECT COUNT(*) FROM delivery_outcomes d WHERE d.match_id=matches.match_id),
                  batting_player_count=(SELECT COUNT(*) FROM batting b WHERE b.match_id=matches.match_id),
                  bowling_player_count=(SELECT COUNT(*) FROM bowling b WHERE b.match_id=matches.match_id)
            """)
            dst.execute("""
                UPDATE match_quality SET
                  over_rows=(SELECT COUNT(*) FROM overs o WHERE o.match_id=match_quality.match_id),
                  delivery_rows=(SELECT COUNT(*) FROM delivery_outcomes d WHERE d.match_id=match_quality.match_id),
                  batting_player_rows=(SELECT COUNT(*) FROM batting b WHERE b.match_id=match_quality.match_id),
                  bowling_player_rows=(SELECT COUNT(*) FROM bowling b WHERE b.match_id=match_quality.match_id)
            """)
            dst.execute("DROP VIEW IF EXISTS v_format_matches")
            dst.execute("DROP TABLE IF EXISTS match_format")
            dst.execute("""
                CREATE TABLE match_format(
                  match_id TEXT PRIMARY KEY REFERENCES matches(match_id),
                  format_code TEXT NOT NULL, format_label TEXT NOT NULL,
                  scheduled_overs INTEGER NOT NULL,
                  first_innings_populated_overs INTEGER NOT NULL,
                  second_innings_populated_overs INTEGER NOT NULL,
                  second_innings_ended_early INTEGER NOT NULL CHECK(second_innings_ended_early IN (0,1)),
                  classification_basis TEXT NOT NULL
                )
            """)
            dst.executemany("INSERT INTO match_format VALUES (?,?,?,?,?,?,?,?)", [
                (mid, fmt, cfg["label"], cfg["scheduled_overs"], evidence[mid][0], evidence[mid][1],
                 int(evidence[mid][1] < cfg["scheduled_overs"]), basis[fmt]) for mid in ids
            ])
            dst.execute("""
                CREATE VIEW v_format_matches AS
                SELECT m.*, f.format_code, f.format_label, f.scheduled_overs,
                       f.first_innings_populated_overs, f.second_innings_populated_overs,
                       f.second_innings_ended_early
                FROM matches m JOIN match_format f USING(match_id)
            """)
            dst.execute("DELETE FROM data_quality")
            table_rows = {t: dst.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in TABLES}
            early = sum(evidence[mid][1] < cfg["scheduled_overs"] for mid in ids)
            dq = [
                ("format_match_count", len(ids), "Matches in this format-specific database."),
                ("scheduled_overs", cfg["scheduled_overs"], "Scheduled overs per innings."),
                ("second_innings_ended_early", early, "Second innings ended before scheduled overs, typically because target was reached."),
                ("empty_over_placeholders_removed", empty_over_rows, "Empty scoregrid over placeholders removed."),
            ]
            dq += [(f"{t}_rows", n, f"Rows in {t}.") for t, n in table_rows.items()]
            dst.executemany("INSERT INTO data_quality(metric,value,definition) VALUES (?,?,?)", dq)
            metadata = {
                "format_code": fmt, "format_label": cfg["label"],
                "scheduled_overs_per_innings": str(cfg["scheduled_overs"]),
                "match_count": str(len(ids)), "classification_method": basis[fmt],
                "delivery_semantics": summary["delivery_semantics"],
                "source_database": source.name, "source_database_sha256": sha256(source),
                "publication_note": "Do not publicly redistribute bulk data without written provider permission.",
            }
            dst.executemany("INSERT OR REPLACE INTO dataset_metadata(key,value) VALUES (?,?)", metadata.items())

        dst.execute("VACUUM")
        integrity = dst.execute("PRAGMA integrity_check").fetchone()[0]
        fk = list(dst.execute("PRAGMA foreign_key_check"))
        nulls = {
            "innings": dst.execute("""
                SELECT COUNT(*) FROM innings WHERE runs IS NULL OR wickets IS NULL
                OR batting_player_count=0 OR bowling_player_count=0
            """).fetchone()[0],
            "batting": dst.execute("""
                SELECT COUNT(*) FROM batting WHERE player_name IS NULL OR TRIM(player_name)=''
                OR runs IS NULL OR balls IS NULL OR fours IS NULL OR sixes IS NULL OR status IS NULL
            """).fetchone()[0],
            "bowling": dst.execute("""
                SELECT COUNT(*) FROM bowling WHERE player_name IS NULL OR TRIM(player_name)=''
                OR overs IS NULL OR runs_conceded IS NULL OR wickets IS NULL OR wides IS NULL OR no_balls IS NULL
            """).fetchone()[0],
            "delivery_outcomes": dst.execute("""
                SELECT COUNT(*) FROM delivery_outcomes WHERE outcome_code IS NULL OR TRIM(outcome_code)=''
            """).fetchone()[0],
            "empty_overs": dst.execute("""
                SELECT COUNT(*) FROM overs WHERE COALESCE(populated_delivery_slots,0)=0
            """).fetchone()[0],
        }
        if integrity != "ok" or fk or any(nulls.values()):
            raise RuntimeError(f"{fmt} DB validation failed: {integrity}; FK={len(fk)}; nulls={nulls}")
        final_counts = {t: dst.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in TABLES}
        if final_counts["matches"] != len(ids) or final_counts["source_payloads"] != len(ids):
            raise RuntimeError(f"{fmt} table counts do not reconcile")
        export_sql(dst, sql)
        with sql.open("rb") as fin, gzip.open(gz, "wb", compresslevel=9) as fout:
            shutil.copyfileobj(fin, fout, 1024 * 1024)
        dst.close()

        with id_csv.open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["match_id", "format_code", "scheduled_overs",
                        "first_innings_populated_overs", "second_innings_populated_overs"])
            for mid in ids:
                w.writerow([mid, fmt, cfg["scheduled_overs"], *evidence[mid]])

        restore_test = folder / "_restore_test.db"
        if restore_test.exists():
            restore_test.unlink()
        restored = sqlite3.connect(restore_test)
        restored.executescript(sql.read_text(encoding="utf-8"))
        restore_integrity = restored.execute("PRAGMA integrity_check").fetchone()[0]
        restore_fk = list(restored.execute("PRAGMA foreign_key_check"))
        restored_counts = {t: restored.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in TABLES}
        restored.close()
        restore_test.unlink()
        if restore_integrity != "ok" or restore_fk or restored_counts != final_counts:
            raise RuntimeError(f"{fmt} SQL dump restore validation failed")

        details = {
            "label": cfg["label"], "scheduled_overs": cfg["scheduled_overs"],
            "match_count": len(ids), "empty_over_placeholders_removed": empty_over_rows,
            "table_rows": final_counts, "essential_null_fields": nulls,
            "integrity_check": integrity, "foreign_key_errors": len(fk),
            "sql_restore_integrity_check": restore_integrity,
            "sql_restore_foreign_key_errors": len(restore_fk),
            "sql_restore_table_counts_match": True, "second_innings_ended_early": early,
            "files": {x.name: {"bytes": x.stat().st_size, "sha256": sha256(x)}
                      for x in (db, sql, gz, id_csv)},
        }
        manifest.write_text(json.dumps(details, indent=2) + "\n", encoding="utf-8")
        summary["formats"][fmt] = details
        archive.extend([db, sql, gz, id_csv, manifest])

    (output / "format_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    with (output / "format_summary.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["format_code","format_label","scheduled_overs","match_count","innings_rows",
                    "batting_rows","bowling_rows","over_rows","delivery_outcome_rows",
                    "empty_over_placeholders_removed"])
        for fmt, d in summary["formats"].items():
            t = d["table_rows"]
            w.writerow([fmt,d["label"],d["scheduled_overs"],d["match_count"],t["innings"],
                        t["batting"],t["bowling"],t["overs"],t["delivery_outcomes"],
                        d["empty_over_placeholders_removed"]])
    (output / "README.md").write_text(
        "# Quantum Cricket — separated clean formats\n\n"
        "| Format | Matches | Scheduled overs |\n|---|---:|---:|\n"
        "| 1 Over | 5,354 | 1 per innings |\n| 5 Over | 1,218 | 5 per innings |\n"
        "| 20 Over | 307 | 20 per innings |\n\n"
        "Each folder contains a separate SQLite database, plain SQL dump, compressed SQL dump, match ID list and validation summary. "
        "Classification uses series names and populated scoregrid slots. A successful chase may end before the scheduled overs; "
        "a 20-over first innings shorter than 20 is accepted only when the scorecard records 10 wickets. Empty scoregrid placeholder "
        "overs were removed and match-level counts were reconciled.\n\n"
        "Tables include matches, source_payloads, innings, batting, bowling, overs, delivery_outcomes, tooltips, match_quality, "
        "data_quality, dataset_metadata and match_format; view: v_format_matches. SQL restore, SQLite integrity and foreign-key checks passed.\n\n"
        "**Delivery limitation:** delivery_outcomes are populated score-grid slots, not guaranteed complete legal-ball events or "
        "per-ball batter/non-striker identity. Do not publicly redistribute bulk provider data without written permission.\n",
        encoding="utf-8")
    zip_path = a.zip_path.resolve() if a.zip_path else output.parent / "quantum_3_formats_clean_databases.zip"
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for path in archive + [output/"README.md", output/"format_summary.json", output/"format_summary.csv"]:
            z.write(path, path.relative_to(output))
    summary["zip"] = {"name": zip_path.name, "bytes": zip_path.stat().st_size,
                      "sha256": sha256(zip_path)}
    (output / "format_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))
    print(f"ZIP {zip_path} {zip_path.stat().st_size}")
    src.close()

if __name__ == "__main__":
    main()
