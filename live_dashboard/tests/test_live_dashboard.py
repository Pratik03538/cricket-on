import unittest
from app import normalize_fixture, normalize_event, preview_matches

class Tests(unittest.TestCase):
    def test_preview_formats(self):
        self.assertEqual({1,5,20}, {x["overs"] for x in preview_matches()})
    def test_fixture(self):
        row = normalize_fixture({"match_id":42,"team1":"A","team2":"B","format":"5 overs"})
        self.assertEqual(("42",5,"A"), (row["id"],row["overs"],row["team_a"]))
    def test_scoreboard(self):
        row = normalize_event({"scoreboard":[{"name":"Runs","value":72},{"name":"Wickets","value":3}],"over":"8.2"})
        self.assertEqual("72/3",row["score"])
        self.assertEqual("8.2",row["over"])

if __name__ == "__main__":
    unittest.main()
