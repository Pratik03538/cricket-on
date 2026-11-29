import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from collect_authorized_api import get_path, make_api_url, redact, safe_filename


class CollectorHelpersTest(unittest.TestCase):
    def test_get_nested_object_path(self):
        payload = {"data": {"matches": [{"id": 12}]}}
        self.assertEqual(get_path(payload, "data.matches.0.id"), 12)

    def test_get_root_path(self):
        payload = [{"id": 1}]
        self.assertEqual(get_path(payload, "$"), payload)

    def test_api_url_same_origin(self):
        self.assertEqual(
            make_api_url("https://api.example.test", "/v1/matches"),
            "https://api.example.test/v1/matches",
        )

    def test_reject_http_base(self):
        with self.assertRaises(ValueError):
            make_api_url("http://api.example.test", "/v1/matches")

    def test_reject_absolute_path(self):
        with self.assertRaises(ValueError):
            make_api_url("https://api.example.test", "https://evil.example/x")

    def test_reject_path_traversal(self):
        with self.assertRaises(ValueError):
            make_api_url("https://api.example.test", "/v1/../private")

    def test_redacts_secret_fields(self):
        self.assertEqual(
            redact({"name": "A", "access_token": "secret"}),
            {"name": "A", "access_token": "[REDACTED]"},
        )

    def test_safe_filename(self):
        name = safe_filename("../../match 1/2")
        self.assertNotIn("/", name)
        self.assertTrue(name.endswith(".json"))


if __name__ == "__main__":
    unittest.main()
