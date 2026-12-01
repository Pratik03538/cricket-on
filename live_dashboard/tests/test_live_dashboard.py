import asyncio
import unittest
from datetime import datetime, timezone

from predictor import MultiFormatPredictor

from app import (
    IC_OWNER_MODE, detect_format, fetch_live_fixtures, is_current_live_fixture,
    normalize_event, normalize_fixture, predictor, provider_configuration_blockers,
    _team_slot,
)

class LiveFeedTests(unittest.TestCase):
    def test_owner_mode_allows_the_site_owned_quantum_feed(self):
        self.assertTrue(IC_OWNER_MODE)
        self.assertEqual([], provider_configuration_blockers())

    def test_format_detection(self):
        self.assertEqual(1, detect_format({}, "Turbo Classic 2026 Match 11"))
        self.assertEqual(5, detect_format({}, "Fast 5 World Legends Match 8"))
        self.assertEqual(20, detect_format({}, "WPL Virtual Match 4"))

    def test_fixture_mapping(self):
        raw = {
            "match_id": "306749QUANTUM2026",
            "match_name": "QUANTUM: Chennai (V) v Gujarat (V), Turbo Classic 2026 Match 277, from MA Chidambaram Stadium",
            "status": "Match in Progress - Match Stable",
            "match_start": datetime.now(timezone.utc).isoformat(),
        }
        row = normalize_fixture(raw)
        self.assertEqual("Chennai (V)", row["team1"])
        self.assertEqual("Gujarat (V)", row["team2"])
        self.assertEqual(1, row["format_overs"])
        self.assertEqual("FIXTURE LIST", row["source"])
        self.assertEqual("MA Chidambaram Stadium", row["venue"])
        self.assertEqual(
            "https://widget.decimalcricket.net/?id=306749QUANTUM2026",
            row["widget_url"],
        )
        self.assertEqual(
            "https://www.intelligentcricket.com/games/scoreboard-demo?id=306749QUANTUM2026&page=1",
            row["scoreboard_url"],
        )

    def test_innings_scores_are_mapped_to_batting_team_not_fixture_order(self):
        fixture = normalize_fixture({
            "match_id": "score-map",
            "match_name": "QUANTUM: RR (V) v KKR (V), Turbo Classic 2026 Match 10",
        })
        event = {
            "event": {
                "scoreline": "KKR (V) are 2 for 0, from 0.2 overs",
                "scoreboard": [
                    {"name": "Current Batting Team", "value": "KKR (V)"},
                    {"name": "Current Innings", "value": "1"},
                    {"name": "Current Innings Runs", "value": "2"},
                    {"name": "Current Innings Wickets", "value": "0"},
                    {"name": "Current Innings Overs", "value": "0.2"},
                    {"name": "runs.1", "value": "2"},
                    {"name": "wkts.1", "value": "0"},
                    {"name": "overs.1", "value": "0.2"},
                    {"name": "batting.1", "value": "KKR (V)"},
                ],
            }
        }
        row = normalize_event(event, fixture)
        self.assertIsNone(row["team_scores"]["team1"])
        self.assertEqual(
            {"runs": 2, "wickets": 0, "overs": "0.2"},
            row["team_scores"]["team2"],
        )
        self.assertEqual("0.2", row["over"])
        self.assertEqual(1, row["event_count"])

    def test_team_aliases_resolve_live_scores_to_fixture_sides(self):
        fixture = normalize_fixture({
            "match_id": "alias-map",
            "match_name": "QUANTUM: RCB Legends (V) v CSK Legends (V), Turbo Classic Match 4",
        })
        self.assertEqual("team1", _team_slot("Royal Challengers Bengaluru Legends (V)", fixture))
        self.assertEqual("team2", _team_slot("Chennai Super Kings Legends (V)", fixture))

        event = {
            "event": {
                "scoreline": "Chennai Super Kings Legends (V) are 7 for 0, from 0.2 overs",
                "scoreboard": [
                    {"name": "Current Batting Team", "value": "Chennai Super Kings Legends (V)"},
                    {"name": "Current Innings", "value": "1"},
                    {"name": "Current Innings Runs", "value": "7"},
                    {"name": "Current Innings Wickets", "value": "0"},
                    {"name": "Current Innings Overs", "value": "0"},
                    {"name": "Current Innings Part Overs", "value": "2"},
                    {"name": "runs.1", "value": "7"},
                    {"name": "wkts.1", "value": "0"},
                    {"name": "overs.1", "value": "0.2"},
                    {"name": "batting.1", "value": "Chennai Super Kings Legends (V)"},
                ],
            }
        }
        row = normalize_event(event, fixture)
        self.assertEqual("team2", row["current_batting_slot"])
        self.assertIsNone(row["team_scores"]["team1"])
        self.assertEqual(
            {"runs": 7, "wickets": 0, "overs": "0.2"},
            row["team_scores"]["team2"],
        )

    def test_team_aliases_cover_aus_and_west_indies(self):
        aus_fixture = normalize_fixture({
            "match_id": "aus-alias",
            "match_name": "QUANTUM: Aus Legends (V) v WI Legends (V), Fast 5 Match 3",
        })
        self.assertEqual("team1", _team_slot("Australia Legends (V)", aus_fixture))
        self.assertEqual("team2", _team_slot("West Indies Legends (V)", aus_fixture))

    def test_observed_nested_websocket_shape(self):
        fixture = normalize_fixture({
            "match_id": "sample",
            "match_name": "QUANTUM: Chennai (V) v Gujarat (V), Turbo Classic Match 1, from Chepauk",
            "status": "Match in Progress - Ball in Progress",
        })
        message = {
            "last_update": "2026-11-30T06:37:03.000Z",
            "event": {
                "event_description": "Match in Progress - Ball in Progress",
                "scoreline": "Gujarat (V) are 11 for 2, from 1.0 overs",
                "score": [
                    {"ball": "0.60006", "result": "4 runs", "runs": 4, "timestamp": "2026-11-30T06:37:02.357Z"},
                    {"ball": "", "result": "---", "runs": 0, "timestamp": ""},
                ],
                "scoreboard": [
                    {"name": "Current Batting Team", "value": "Gujarat (V)"},
                    {"name": "Current Innings", "value": "2"},
                    {"name": "Current Innings Wickets", "value": "2"},
                    {"name": "Current Innings Runs", "value": "11"},
                    {"name": "Current Innings Overs", "value": "1"},
                    {"name": "Current Innings Part Overs", "value": "0"},
                    {"name": "Max Overs", "value": "1"},
                    {"name": "runs.1", "value": "15"},
                    {"name": "runs.2", "value": "11"},
                    {"name": "batting.1", "value": "Chennai (V)"},
                    {"name": "batting.2", "value": "Gujarat (V)"},
                    {"name": "winner", "value": ""},
                ],
            },
        }
        row = normalize_event(message, fixture)
        self.assertEqual("2", row["innings"])
        self.assertEqual(11, row["runs"])
        self.assertEqual(2, row["wickets"])
        self.assertEqual(16, row["target"])
        self.assertEqual("Chennai (V)", row["first_batting_team"])
        self.assertEqual("Gujarat (V)", row["current_batting_team"])
        self.assertEqual(["4"], [x["label"] for x in row["last_balls"]])

    def test_over_notation_preserves_decimal_ball_count(self):
        fixture = normalize_fixture({
            "match_id": "over-test",
            "match_name": "QUANTUM: A (V) v B (V), Fast 5 Match 2",
        })
        decimal_event = {
            "event": {
                "scoreboard": [
                    {"name": "Current Innings", "value": "1"},
                    {"name": "Current Innings Runs", "value": "10"},
                    {"name": "Current Innings Wickets", "value": "0"},
                    {"name": "Current Innings Overs", "value": "0.2"},
                ]
            }
        }
        self.assertEqual("0.2", normalize_event(decimal_event, fixture)["over"])

        innings_fallback = {
            "event": {
                "scoreboard": [
                    {"name": "Current Innings", "value": "2"},
                    {"name": "runs.2", "value": "26"},
                    {"name": "wkts.2", "value": "1"},
                    {"name": "overs.2", "value": "3.4"},
                ]
            }
        }
        self.assertEqual("3.4", normalize_event(innings_fallback, fixture)["over"])

    def test_heartbeat_preserves_last_score_and_decimal_overs(self):
        fixture = normalize_fixture({
            "match_id": "heartbeat-test",
            "match_name": "QUANTUM: Punjab (V) v Hyderabad (V), Fast 5 Match 10",
        })
        first = normalize_event({
            "event": {
                "scoreline": "Hyderabad (V) are 8 for 0, from 0.2 overs",
                "scoreboard": [
                    {"name": "Current Batting Team", "value": "Hyderabad (V)"},
                    {"name": "Current Innings", "value": "1"},
                    {"name": "Current Innings Runs", "value": "8"},
                    {"name": "Current Innings Wickets", "value": "0"},
                    {"name": "Current Innings Overs", "value": "0"},
                    {"name": "Current Innings Part Overs", "value": "2"},
                    {"name": "Max Overs", "value": "5"},
                    {"name": "runs.1", "value": "8"},
                    {"name": "wkts.1", "value": "0"},
                    {"name": "overs.1", "value": "0.2"},
                    {"name": "batting.1", "value": "Hyderabad (V)"},
                ],
            }
        }, fixture)
        self.assertEqual("0.2", first["over"])
        self.assertEqual({"runs": 8, "wickets": 0, "overs": "0.2"}, first["team_scores"]["team2"])
        self.assertEqual(1, first["score_update_count"])

        heartbeat = normalize_event({
            "event": {
                "event_description": "Match in Progress - Match Stable",
                "scoreboard": [
                    {"name": "Current Innings", "value": "1"},
                    {"name": "Current Batting Team", "value": "Hyderabad (V)"},
                    {"name": "overs.1", "value": "0"},
                ],
            }
        }, first)
        self.assertEqual("0.2", heartbeat["over"])
        self.assertEqual(8, heartbeat["runs"])
        self.assertEqual({"runs": 8, "wickets": 0, "overs": "0.2"}, heartbeat["team_scores"]["team2"])
        self.assertEqual(1, heartbeat["score_update_count"])
        self.assertEqual(first["last_score_update_at"], heartbeat["last_score_update_at"])
        self.assertEqual(2, heartbeat["event_count"])

        second_score = normalize_event({
            "event": {
                "scoreline": "Hyderabad (V) are 10 for 0, from 0.4 overs",
                "scoreboard": [
                    {"name": "Current Innings", "value": "1"},
                    {"name": "Current Batting Team", "value": "Hyderabad (V)"},
                    {"name": "Current Innings Runs", "value": "10"},
                    {"name": "Current Innings Wickets", "value": "0"},
                    {"name": "Current Innings Overs", "value": "0"},
                    {"name": "Current Innings Part Overs", "value": "4"},
                    {"name": "runs.1", "value": "10"},
                    {"name": "wkts.1", "value": "0"},
                    {"name": "overs.1", "value": "0.4"},
                    {"name": "batting.1", "value": "Hyderabad (V)"},
                ],
            }
        }, heartbeat)
        self.assertEqual("0.4", second_score["over"])
        self.assertEqual(10, second_score["runs"])
        self.assertEqual(2, second_score["score_update_count"])

    def test_incremental_ball_and_wicket_events(self):
        fixture = normalize_fixture({"match_id": "x", "match_name": "QUANTUM: A (V) v B (V), Fast 5 Match 2"})
        first = normalize_event({"event": {"score": [
            {"ball": "1.1", "result": "1 run", "runs": 1, "timestamp": "2026-11-30T06:00:01Z"},
            {"ball": "1.2", "result": "Ct", "runs": 0, "timestamp": "2026-11-30T06:00:02Z"},
        ]}}, fixture)
        second = normalize_event({"event": {"score": [
            {"ball": "1.3", "result": "wide", "runs": 1, "timestamp": "2026-11-30T06:00:03Z"},
        ]}}, first)
        self.assertEqual(["1", "W", "WD"], [x["label"] for x in second["last_balls"]])

    def test_incremental_ball_updates_runs_wickets_and_over_without_scoreboard(self):
        fixture = normalize_fixture({
            "match_id": "ball-delta",
            "match_name": "QUANTUM: A (V) v B (V), Fast 5 Match 2",
        })
        first_message = {
            "event": {"score": [
                {"ball": "0.10001", "result": "4 runs", "runs": 4, "timestamp": "2026-12-01T10:00:01Z"},
            ]}
        }
        first = normalize_event(first_message, fixture)
        self.assertEqual(4, first["runs"])
        self.assertEqual(0, first["wickets"])
        self.assertEqual("0.1", first["over"])

        repeated = normalize_event(first_message, first)
        self.assertEqual(4, repeated["runs"])
        self.assertEqual(first["score_update_count"], repeated["score_update_count"])

        second = normalize_event({"event": {"score": [
            {"ball": "0.20002", "result": "Ct", "runs": 0, "timestamp": "2026-12-01T10:00:02Z"},
        ]}}, repeated)
        self.assertEqual(4, second["runs"])
        self.assertEqual(1, second["wickets"])
        self.assertEqual("0.2", second["over"])
        self.assertEqual("4/1", second["score"])

    def test_ball_rows_without_result_label_still_update_the_score(self):
        fixture = normalize_fixture({
            "match_id": "ball-no-label",
            "match_name": "QUANTUM: A (V) v B (V), Fast 5 Match 2",
        })
        updated = normalize_event({"event": {"score": [
            {"ball": "0.10001", "runs": 6, "timestamp": "2026-12-01T10:02:01Z"},
        ]}}, fixture)
        self.assertEqual(6, updated["runs"])
        self.assertEqual("6/0", updated["score"])
        self.assertEqual("0.1", updated["over"])

    def test_new_innings_ball_delta_starts_at_zero_and_clears_recent_balls(self):
        fixture = normalize_fixture({
            "match_id": "innings-switch",
            "match_name": "QUANTUM: A (V) v B (V), Fast 5 Match 2",
        })
        first = normalize_event({"event": {
            "scoreline": "A (V) are 52 for 3, from 5.0 overs",
            "scoreboard": [
                {"name": "Current Innings", "value": "1"},
                {"name": "Current Batting Team", "value": "A (V)"},
                {"name": "Current Innings Runs", "value": "52"},
                {"name": "Current Innings Wickets", "value": "3"},
            ],
            "score": [{"ball": "4.60001", "result": "4 runs", "runs": 4, "timestamp": "2026-12-01T10:00:01Z"}],
        }}, fixture)
        second = normalize_event({"event": {
            "scoreboard": [
                {"name": "Current Innings", "value": "2"},
                {"name": "Current Batting Team", "value": "B (V)"},
            ],
            "score": [{"ball": "0.10002", "result": "1 run", "runs": 1, "timestamp": "2026-12-01T10:01:01Z"}],
        }}, first)
        self.assertEqual("2", second["innings"])
        self.assertEqual(1, second["runs"])
        self.assertEqual(0, second["wickets"])
        self.assertEqual("1/0", second["score"])
        self.assertEqual(["1"], [item["label"] for item in second["last_balls"]])

    def test_scoregrid_delivery_rows_update_top_level_score_without_event_channel(self):
        fixture = normalize_fixture({
            "match_id": "scoregrid-delivery",
            "match_name": "QUANTUM: A (V) v B (V), Fast 5 Match 2",
        })
        first_message = {"msg_type": "scoregrid", "scoregrid": {
            "bat_now": "A (V)", "inns_now": 1,
            "overs": {"inns1": [
                {"ball": "0.10001", "runs": 4, "result": "4 runs"},
            ]},
        }}
        first = normalize_event(first_message, fixture)
        self.assertEqual(4, first["runs"])
        self.assertEqual("0.1", first["over"])
        self.assertEqual("A (V)", first["current_batting_team"])

        repeated = normalize_event(first_message, first)
        self.assertEqual(4, repeated["runs"])
        self.assertEqual(first["score_update_count"], repeated["score_update_count"])

        next_message = {"msg_type": "scoregrid", "scoregrid": {
            "bat_now": "A (V)", "inns_now": 1,
            "overs": {"inns1": [
                {"ball": "0.10001", "runs": 4, "result": "4 runs"},
                {"ball": "0.20002", "runs": 2, "result": "2 runs"},
            ]},
        }}
        second = normalize_event(next_message, repeated)
        self.assertEqual(6, second["runs"])
        self.assertEqual("0.2", second["over"])

    def test_scorecard_channel_updates_current_innings_and_both_team_scores(self):
        fixture = normalize_fixture({
            "match_id": "scorecard-feed",
            "match_name": "QUANTUM: SA Legends (V) v Ind Legends (V), Fast 5 World Legends Match 43",
        })
        first_innings = normalize_event({
            "event": {
                "scoreline": "SA Legends (V) are 52 for 3, from 5.0 overs",
                "scoreboard": [
                    {"name": "Current Batting Team", "value": "SA Legends (V)"},
                    {"name": "Current Innings", "value": "1"},
                    {"name": "Current Innings Runs", "value": "52"},
                    {"name": "Current Innings Wickets", "value": "3"},
                    {"name": "Current Innings Overs", "value": "5.0"},
                    {"name": "runs.1", "value": "52"},
                    {"name": "wkts.1", "value": "3"},
                    {"name": "overs.1", "value": "5.0"},
                    {"name": "batting.1", "value": "SA Legends (V)"},
                ],
            }
        }, fixture)

        payload = {
            "bat_now": "Ind Legends (V)",
            "bowl_now": "SA Legends (V)",
            "inns_now": 2,
            "event_status": "Match in Progress - Match Stable",
            "inns1": {"runs": 52, "wkts": 3, "batting": [{"name": "A Batter", "runs": 24}]},
            "inns2": {"runs": 1, "wkts": 0, "batting": [{"name": "B Batter", "runs": 1}]},
        }
        updated = normalize_event({"msg_type": "scorecard", "scorecard": payload}, first_innings)

        self.assertEqual("2", updated["innings"])
        self.assertEqual(1, updated["runs"])
        self.assertEqual(0, updated["wickets"])
        self.assertEqual("Ind Legends (V)", updated["current_batting_team"])
        self.assertEqual("team2", updated["current_batting_slot"])
        self.assertEqual({"runs": 52, "wickets": 3, "overs": "5.0"}, updated["team_scores"]["team1"])
        self.assertEqual({"runs": 1, "wickets": 0, "overs": "0.0"}, updated["team_scores"]["team2"])
        self.assertEqual(53, updated["target"])
        self.assertEqual("SA Legends (V)", updated["live_scorecard"]["innings_teams"]["1"])
        self.assertEqual("Ind Legends (V)", updated["live_scorecard"]["innings_teams"]["2"])

    def test_scorecard_channel_counts_changed_runs_as_score_update(self):
        fixture = normalize_fixture({
            "match_id": "scorecard-refresh",
            "match_name": "QUANTUM: Pakistan (V) v New Zealand (V), Fast 5 International Match 95",
        })
        first = normalize_event({
            "event": {
                "scoreline": "Pakistan (V) are 45 for 4, from 4.4 overs",
                "scoreboard": [
                    {"name": "Current Batting Team", "value": "Pakistan (V)"},
                    {"name": "Current Innings", "value": "1"},
                    {"name": "Current Innings Runs", "value": "45"},
                    {"name": "Current Innings Wickets", "value": "4"},
                    {"name": "Current Innings Overs", "value": "4.4"},
                    {"name": "runs.1", "value": "45"},
                    {"name": "wkts.1", "value": "4"},
                    {"name": "overs.1", "value": "4.4"},
                    {"name": "batting.1", "value": "Pakistan (V)"},
                ],
            }
        }, fixture)
        updated = normalize_event({
            "msg_type": "scorecard",
            "scorecard": {
                "bat_now": "Pakistan (V)",
                "bowl_now": "New Zealand (V)",
                "inns_now": 1,
                "event_status": "Match in Progress - Match Stable",
                "inns1": {"runs": 51, "wkts": 4, "batting": [], "bowling": [], "extras": {}},
            },
        }, first)

        self.assertEqual(51, updated["runs"])
        self.assertEqual("51/4", updated["score"])
        self.assertEqual(51, updated["score1"]["runs"])
        self.assertEqual(2, updated["score_update_count"])
        self.assertIn("live_scorecard", updated)


    def test_scoregrid_fractional_ball_overrides_stale_integer_scoreboard_over(self):
        fixture = normalize_fixture({
            "match_id": "scoregrid-over-precedence",
            "match_name": "QUANTUM: A (V) v B (V), Fast 5 Match 2",
        })
        updated = normalize_event({
            "event": {
                "scoreboard": [
                    {"name": "Current Batting Team", "value": "A (V)"},
                    {"name": "Current Innings", "value": "1"},
                    {"name": "Current Innings Runs", "value": "14"},
                    {"name": "Current Innings Wickets", "value": "0"},
                    {"name": "Current Innings Overs", "value": "2"},
                ],
            },
            "scoregrid": {
                "bat_now": "A (V)",
                "inns_now": 1,
                "overs": {"inns1": [
                    {"ball": "2.30023"},
                    {"ball": "2.40024"},
                ]},
            },
        }, fixture)
        self.assertEqual("2.4", updated["over"])
        self.assertEqual("2.4", updated["team_scores"]["team1"]["overs"])

    def test_sixth_ball_identifier_rolls_into_next_over(self):
        fixture = normalize_fixture({
            "match_id": "sixth-ball-rollover",
            "match_name": "QUANTUM: A (V) v B (V), Fast 5 Match 2",
        })
        updated = normalize_event({
            "event": {"score": [
                {"ball": "0.60006", "result": "6 runs", "runs": 6},
            ]}
        }, fixture)
        self.assertEqual(6, updated["runs"])
        self.assertEqual("1.0", updated["over"])

    def test_scoregrid_over_number_and_ball_number_fields_are_combined(self):
        fixture = normalize_fixture({
            "match_id": "split-over-fields",
            "match_name": "QUANTUM: A (V) v B (V), Fast 5 Match 2",
        })
        updated = normalize_event({
            "msg_type": "scoregrid",
            "scoregrid": {
                "bat_now": "A (V)",
                "inns_now": 1,
                "overs": {"inns1": [
                    {"over_number": 2, "ball_number": 4},
                ]},
            },
        }, fixture)
        self.assertEqual("2.4", updated["over"])

    def test_scoregrid_channel_updates_over_from_ball_identifier(self):
        fixture = normalize_fixture({
            "match_id": "scoregrid-over",
            "match_name": "QUANTUM: Pakistan (V) v New Zealand (V), Fast 5 International Match 95",
        })
        first = normalize_event({
            "event": {
                "scoreline": "Pakistan (V) are 45 for 4, from 4.3 overs",
                "scoreboard": [
                    {"name": "Current Batting Team", "value": "Pakistan (V)"},
                    {"name": "Current Innings", "value": "1"},
                    {"name": "Current Innings Runs", "value": "45"},
                    {"name": "Current Innings Wickets", "value": "4"},
                    {"name": "Current Innings Overs", "value": "4.3"},
                    {"name": "batting.1", "value": "Pakistan (V)"},
                ],
            }
        }, fixture)
        updated = normalize_event({
            "msg_type": "scoregrid",
            "scoregrid": {
                "bat_now": "Pakistan (V)",
                "inns_now": 1,
                "overs": {"inns1": [{"ball": "4.40044"}]},
            },
        }, first)

        self.assertEqual("4.4", updated["over"])
        self.assertEqual(45, updated["runs"])

    def test_completed_innings_integer_overs_render_with_zero_ball_suffix(self):
        fixture = normalize_fixture({
            "match_id": "completed-over-format",
            "match_name": "QUANTUM: Delhi Women (V) v Bengaluru Women (V), WPL Virtual Match 4",
        })
        updated = normalize_event({
            "event": {
                "scoreline": "Bengaluru Women (V) are 29 for 1, from 1.1 overs",
                "scoreboard": [
                    {"name": "Current Batting Team", "value": "Bengaluru Women (V)"},
                    {"name": "Current Innings", "value": "2"},
                    {"name": "Current Innings Runs", "value": "29"},
                    {"name": "Current Innings Wickets", "value": "1"},
                    {"name": "Current Innings Overs", "value": "1.1"},
                    {"name": "runs.1", "value": "182"},
                    {"name": "wkts.1", "value": "4"},
                    {"name": "overs.1", "value": "20"},
                    {"name": "batting.1", "value": "Delhi Women (V)"},
                    {"name": "runs.2", "value": "29"},
                    {"name": "wkts.2", "value": "1"},
                    {"name": "overs.2", "value": "1.1"},
                    {"name": "batting.2", "value": "Bengaluru Women (V)"},
                ],
            }
        }, fixture)
        self.assertEqual("20.0", updated["score1"]["overs"])
        self.assertEqual("1.1", updated["score2"]["overs"])
        self.assertEqual("20.0", updated["team_scores"]["team1"]["overs"])
        self.assertEqual("1.1", updated["team_scores"]["team2"]["overs"])

    def test_completed_short_format_innings_integer_overs_render_as_decimal(self):
        fixture = normalize_fixture({
            "match_id": "completed-five-over",
            "match_name": "QUANTUM: Aus Legends (V) v NZ Legends (V), Fast 5 Match 2",
        })
        updated = normalize_event({
            "event": {"scoreboard": [
                {"name": "Current Batting Team", "value": "NZ Legends (V)"},
                {"name": "Current Innings", "value": "2"},
                {"name": "Current Innings Runs", "value": "39"},
                {"name": "Current Innings Wickets", "value": "2"},
                {"name": "Current Innings Overs", "value": "4.2"},
                {"name": "runs.1", "value": "48"},
                {"name": "wkts.1", "value": "3"},
                {"name": "overs.1", "value": "5"},
                {"name": "batting.1", "value": "Aus Legends (V)"},
                {"name": "runs.2", "value": "39"},
                {"name": "wkts.2", "value": "2"},
                {"name": "overs.2", "value": "4.2"},
                {"name": "batting.2", "value": "NZ Legends (V)"},
            ]}
        }, fixture)
        self.assertEqual("5.0", updated["team_scores"]["team1"]["overs"])
        self.assertEqual("4.2", updated["team_scores"]["team2"]["overs"])

    def test_recent_fixture_window(self):
        now = datetime(2026, 11, 30, 14, 40, tzinfo=timezone.utc)
        recent = {"status": "Match in Progress - Ball in Progress", "started_at": "2026-11-30T13:55:00Z"}
        stale = {"status": "Match in Progress - Match Stable", "started_at": "2026-10-07T00:47:00Z"}
        complete = {"status": "Match Complete", "started_at": "2026-11-30T14:00:00Z"}
        self.assertTrue(is_current_live_fixture(recent, now))
        self.assertFalse(is_current_live_fixture(stale, now))
        self.assertFalse(is_current_live_fixture(complete, now))

    def test_model_prediction_for_all_six_slots_when_weights_are_installed(self):
        if not predictor.loaded:
            self.skipTest("Local model ZIP has not been extracted into live_dashboard/models")
        for fmt, overs_text in ((1, "0.2"), (5, "2.2"), (20, "8.2")):
            for innings in ("1", "2"):
                match = {
                    "format_overs": fmt, "team1": "A", "team2": "B",
                    "innings": innings, "runs": 12 if innings == "1" else 37,
                    "wickets": 1 if innings == "1" else 2, "overs_text": overs_text,
                    "target": None if innings == "1" else 121,
                    "first_batting_team": "A",
                    "current_batting_team": "A" if innings == "1" else "B",
                    "last_balls": [],
                }
                prediction = predictor.predict(match)
                self.assertTrue(prediction and prediction.get("available"), (fmt, innings, prediction))
                probabilities = prediction["team_probabilities"]
                self.assertAlmostEqual(100.0, sum(probabilities.values()), delta=0.2)

    def test_model_optional(self):
        self.assertIsInstance(predictor.loaded, bool)
        self.assertTrue(predictor.path.is_absolute())

    def test_prediction_handles_ball_rows_without_wicket_flags(self):
        class FakeModel:
            def predict_proba(self, frame):
                return [[0.4, 0.6]]

        local = MultiFormatPredictor.__new__(MultiFormatPredictor)
        local.bundle = {
            "formats": {
                "1": {
                    "1": {
                        "model": FakeModel(),
                        "features": ["innings_number", "format_overs", "last6_wickets"],
                        "model_name": "test-model",
                    }
                }
            }
        }
        result = local.predict({
            "format_overs": 1,
            "team_a": "A",
            "team_b": "B",
            "innings": "1",
            "runs": 3,
            "wickets": 1,
            "overs_text": "0.2",
            "first_batting_team": "A",
            "current_batting_team": "A",
            "last_balls": [
                {"runs": 1},
                {"runs": 0, "is_wicket": None},
            ],
        })
        self.assertTrue(result and result.get("available"), result)
        self.assertEqual(60.0, result["win_a"])
        self.assertEqual(40.0, result["win_b"])



class FixtureRequestTests(unittest.IsolatedAsyncioTestCase):
    async def test_fixture_list_uses_post_and_provider_page_shape(self):
        start = datetime.now(timezone.utc).isoformat()
        raw = {
            "match_id": "fresh-fixture",
            "match_name": "QUANTUM: A (V) v B (V), Fast 5 Match 2",
            "status": "Match in Progress - Ball in Progress",
            "match_start": start,
        }
        class FakeResponse:
            def raise_for_status(self): pass
            def json(self):
                return {"data": {"matches": [raw], "totals": {"total_pages": 1}}}
        class FakeClient:
            calls = []
            async def post(self, url, json, headers):
                self.calls.append((url, json, headers))
                return FakeResponse()
        client = FakeClient()
        matches = await fetch_live_fixtures(client)
        self.assertEqual(["fresh-fixture"], [x["id"] for x in matches])
        self.assertEqual(1, len(client.calls))
        url, body, headers = client.calls[0]
        self.assertEqual("QUANTUM", body["match_type"])
        self.assertEqual("true", body["match_in_progress"])
        self.assertEqual(1, body["page"])
        self.assertIn("Origin", headers)

if __name__ == "__main__":
    unittest.main()
