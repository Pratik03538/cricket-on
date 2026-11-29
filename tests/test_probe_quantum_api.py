import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from probe_quantum_api import extract_match_id, redact, summarize


class QuantumProbeHelpersTest(unittest.TestCase):
    def test_summary_finds_fixture_array(self):
        payload = {
            "data": {
                "matches": [
                    {"match_id": "123QUANTUM2026", "home_team": "A", "status": "Complete"},
                    {"match_id": "456QUANTUM2026", "home_team": "B", "status": "Live"},
                ]
            }
        }
        result = summarize(payload)
        self.assertEqual(result["fixture_array_path"], "$.data.matches")
        self.assertEqual(result["fixture_count"], 2)
        self.assertEqual(result["sample"][0]["match_id"], "123QUANTUM2026")

    def test_extracts_common_id_fields(self):
        self.assertEqual(extract_match_id({"fixtureId": 123}), "123")
        self.assertEqual(extract_match_id({"id": "M-1"}), "M-1")
        self.assertIsNone(extract_match_id({"title": "No id"}))

    def test_redacts_sensitive_json_keys(self):
        self.assertEqual(
            redact({"match_id": "M1", "access_token": "secret"}),
            {"match_id": "M1", "access_token": "[REDACTED]"},
        )


if __name__ == "__main__":
    unittest.main()
