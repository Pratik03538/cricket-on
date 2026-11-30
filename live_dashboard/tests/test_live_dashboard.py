import unittest
from app import normalize_fixture, normalize_event, preview_matches, predictor

class Tests(unittest.TestCase):
    def test_preview_formats(self):
        self.assertEqual({1,5,20}, {x["overs"] for x in preview_matches()})
    def test_fixture(self):
        row = normalize_fixture({"match_id":42,"team1":"A","team2":"B","format":"5 overs"})
        self.assertEqual(("42",5,"A"), (row["id"],row["overs"],row["team_a"]))
        self.assertEqual("5", str(row["format_overs"]))
    def test_scoreboard(self):
        row = normalize_event({"scoreboard":[{"name":"Runs","value":72},{"name":"Wickets","value":3}],"over":"8.2"})
        self.assertEqual("72/3",row["score"])
        self.assertEqual(72,row["runs"])
        self.assertEqual(3,row["wickets"])
        self.assertEqual("8.2",row["overs_text"])
    def test_target_sets_second_innings(self):
        row = normalize_event({"scoreline":"40/2","over":"4.1","target":101})
        self.assertEqual("2",row["innings"])
    def test_last_ball_capture(self):
        row = normalize_event({"scoreline":"41/2","over":"4.2","last_ball_runs":1,"ball_id":"b-42"})
        self.assertEqual(1,row["ball_event"]["runs"])
        self.assertEqual("b-42",row["ball_event"]["event_id"])
    def test_model_status_is_boolean(self):
        self.assertIsInstance(predictor.loaded,bool)

if __name__ == "__main__":
    unittest.main()
