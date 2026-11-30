-- Quantum Cricket normalized SQLite schema (schema only; no bulk data rows).
PRAGMA foreign_keys=ON;

CREATE TABLE dataset_metadata(key TEXT PRIMARY KEY, value TEXT NOT NULL);

CREATE TABLE matches(
 match_id TEXT PRIMARY KEY, match_name TEXT, match_status TEXT, competition TEXT,
 tier INTEGER, category TEXT,
 in_venue_scoring INTEGER CHECK(in_venue_scoring IN(0,1) OR in_venue_scoring IS NULL),
 match_start_utc TEXT, match_end_utc TEXT, last_updated_utc TEXT, toss TEXT,
 innings_count INTEGER,
 scorecard_available INTEGER CHECK(scorecard_available IN(0,1) OR scorecard_available IS NULL),
 scoregrid_available INTEGER CHECK(scoregrid_available IN(0,1) OR scoregrid_available IS NULL),
 batting_player_count INTEGER, bowling_player_count INTEGER, over_record_count INTEGER,
 delivery_outcome_count INTEGER,
 is_event_fulfilled INTEGER CHECK(is_event_fulfilled IN(0,1) OR is_event_fulfilled IS NULL)
);

-- Original six JSON payload columns are preserved per match in the full local SQL dump.
CREATE TABLE source_payloads(
 match_id TEXT PRIMARY KEY REFERENCES matches(match_id),
 innings_json TEXT, scorecard_json TEXT, scoregrid_json TEXT,
 tooltips_json TEXT, fixture_raw_json TEXT, detail_response_json TEXT
);

CREATE TABLE innings(
 match_id TEXT NOT NULL REFERENCES matches(match_id), innings_number INTEGER NOT NULL,
 runs INTEGER, wickets INTEGER, extras_byes INTEGER, extras_penalty INTEGER,
 extras_leg_byes INTEGER, extras_no_balls INTEGER, extras_wides INTEGER, extras_total INTEGER,
 batting_player_count INTEGER, bowling_player_count INTEGER, data_source TEXT,
 PRIMARY KEY(match_id,innings_number)
);

CREATE TABLE batting(
 batting_id INTEGER PRIMARY KEY, match_id TEXT NOT NULL, innings_number INTEGER NOT NULL,
 player_id TEXT, player_name TEXT NOT NULL, runs INTEGER, balls INTEGER,
 fours INTEGER, sixes INTEGER, dots INTEGER, status TEXT,
 FOREIGN KEY(match_id,innings_number) REFERENCES innings(match_id,innings_number)
);

CREATE TABLE bowling(
 bowling_id INTEGER PRIMARY KEY, match_id TEXT NOT NULL, innings_number INTEGER NOT NULL,
 player_id TEXT, player_name TEXT NOT NULL, overs TEXT, runs_conceded INTEGER,
 wickets INTEGER, wides INTEGER, no_balls INTEGER,
 FOREIGN KEY(match_id,innings_number) REFERENCES innings(match_id,innings_number)
);

CREATE TABLE overs(
 over_id INTEGER PRIMARY KEY, match_id TEXT NOT NULL, innings_number INTEGER NOT NULL,
 over_number INTEGER, over_sequence_index INTEGER NOT NULL, bowler_id TEXT, bowler_name TEXT,
 runs_in_over INTEGER, wickets_in_over INTEGER, innings_total_after_over INTEGER,
 populated_delivery_slots INTEGER,
 UNIQUE(match_id,innings_number,over_sequence_index),
 FOREIGN KEY(match_id,innings_number) REFERENCES innings(match_id,innings_number)
);

-- These rows are populated provider score-grid slots, not guaranteed legal-ball events.
CREATE TABLE delivery_outcomes(
 delivery_id INTEGER PRIMARY KEY, match_id TEXT NOT NULL, innings_number INTEGER NOT NULL,
 over_number INTEGER, over_sequence_index INTEGER NOT NULL, delivery_slot INTEGER NOT NULL,
 outcome_code TEXT, bowler_id TEXT, bowler_name TEXT, runs_in_over INTEGER,
 wickets_in_over INTEGER, innings_total_after_over INTEGER,
 UNIQUE(match_id,innings_number,over_sequence_index,delivery_slot),
 FOREIGN KEY(match_id,innings_number,over_sequence_index)
 REFERENCES overs(match_id,innings_number,over_sequence_index)
);

CREATE TABLE tooltips(
 provider_tooltip_id INTEGER PRIMARY KEY, outcome_code TEXT, description TEXT, alt_text TEXT
);

CREATE TABLE match_quality(
 match_id TEXT PRIMARY KEY REFERENCES matches(match_id),
 has_scorecard INTEGER CHECK(has_scorecard IN(0,1) OR has_scorecard IS NULL),
 has_scoregrid INTEGER CHECK(has_scoregrid IN(0,1) OR has_scoregrid IS NULL),
 innings_count INTEGER, batting_player_rows INTEGER, bowling_player_rows INTEGER,
 over_rows INTEGER, delivery_rows INTEGER, quality_class TEXT
);


-- Populated for format-specific databases produced by tools/split_quantum_formats.py.
CREATE TABLE match_format(
 match_id TEXT PRIMARY KEY REFERENCES matches(match_id),
 format_code TEXT NOT NULL,
 format_label TEXT NOT NULL,
 scheduled_overs INTEGER NOT NULL,
 first_innings_populated_overs INTEGER NOT NULL,
 second_innings_populated_overs INTEGER NOT NULL,
 second_innings_ended_early INTEGER NOT NULL CHECK(second_innings_ended_early IN(0,1)),
 classification_basis TEXT NOT NULL
);
CREATE INDEX idx_match_format_code ON match_format(format_code);

CREATE TABLE data_quality(metric TEXT PRIMARY KEY, value INTEGER, definition TEXT);

CREATE INDEX idx_matches_status_start ON matches(match_status,match_start_utc);
CREATE INDEX idx_matches_competition ON matches(competition);
CREATE INDEX idx_batting_player ON batting(player_id,player_name);
CREATE INDEX idx_batting_match_innings ON batting(match_id,innings_number);
CREATE INDEX idx_bowling_player ON bowling(player_id,player_name);
CREATE INDEX idx_bowling_match_innings ON bowling(match_id,innings_number);
CREATE INDEX idx_overs_match_innings ON overs(match_id,innings_number,over_sequence_index);
CREATE INDEX idx_delivery_match_innings ON delivery_outcomes(match_id,innings_number,over_sequence_index,delivery_slot);
CREATE INDEX idx_delivery_outcome_code ON delivery_outcomes(outcome_code);
CREATE INDEX idx_tooltips_outcome_code ON tooltips(outcome_code);
CREATE INDEX idx_quality_class ON match_quality(quality_class);

CREATE VIEW v_match_data_coverage AS
SELECT m.match_id,m.match_name,m.match_status,m.match_start_utc,
 q.quality_class,q.has_scorecard,q.has_scoregrid,q.innings_count,
 q.batting_player_rows,q.bowling_player_rows,q.over_rows,q.delivery_rows
FROM matches m LEFT JOIN match_quality q ON q.match_id=m.match_id;

CREATE VIEW v_innings_scorecard AS
SELECT i.match_id,i.innings_number,i.runs,i.wickets,
 i.extras_byes,i.extras_penalty,i.extras_leg_byes,i.extras_no_balls,
 i.extras_wides,i.extras_total,i.data_source,
 (SELECT COUNT(*) FROM batting b WHERE b.match_id=i.match_id AND b.innings_number=i.innings_number) AS batting_rows,
 (SELECT COUNT(*) FROM bowling bo WHERE bo.match_id=i.match_id AND bo.innings_number=i.innings_number) AS bowling_rows
FROM innings i;

CREATE VIEW v_format_matches AS
SELECT m.*,f.format_code,f.format_label,f.scheduled_overs,
 f.first_innings_populated_overs,f.second_innings_populated_overs,f.second_innings_ended_early
FROM matches m JOIN match_format f USING(match_id);
