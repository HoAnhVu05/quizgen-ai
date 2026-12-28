import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "services" / "exam-service" / "src"))

from moodle_client import MoodleBridgeError, _raise_if_moodle_exception, validate_moodle_url


class TestMoodleClient(unittest.TestCase):
    def test_validate_moodle_url_accepts_valid_urls(self):
        self.assertEqual(validate_moodle_url("https://courses.ut.edu.vn/"), "https://courses.ut.edu.vn")
        with patch.dict(os.environ, {"ENVIRONMENT": "development"}):
            self.assertEqual(validate_moodle_url("http://localhost:8088/moodle/"), "http://localhost:8088/moodle")

    def test_validate_moodle_url_blocks_ssrf_and_bad_schemes(self):
        with self.assertRaises(MoodleBridgeError):
            validate_moodle_url("ftp://courses.ut.edu.vn")
        with self.assertRaises(MoodleBridgeError):
            validate_moodle_url("http://169.254.169.254/latest/meta-data")
        with self.assertRaises(MoodleBridgeError):
            validate_moodle_url("https://user:pass@courses.ut.edu.vn")

    def test_validate_moodle_url_blocks_internal_in_production(self):
        with patch.dict(os.environ, {"ENVIRONMENT": "production"}):
            self.assertEqual(validate_moodle_url("https://courses.ut.edu.vn"), "https://courses.ut.edu.vn")
            for blocked in [
                "http://localhost:8088",
                "http://127.0.0.1:8088",
                "http://192.168.1.10:8080",
                "http://10.0.0.5",
                "http://quizgen-moodle-app:8080",
                "http://moodle.internal",
            ]:
                with self.assertRaises(MoodleBridgeError):
                    validate_moodle_url(blocked)

    def test_moodle_exception_mapping(self):
        with self.assertRaises(MoodleBridgeError) as ctx:
            _raise_if_moodle_exception({"exception": "moodle_exception", "errorcode": "invalidtoken"})
        self.assertEqual(ctx.exception.status_code, 401)
        self.assertEqual(ctx.exception.error_code, "invalidtoken")


if __name__ == "__main__":
    unittest.main()
