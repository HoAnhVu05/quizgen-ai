import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "services" / "exam-service" / "src"))

from moodle_client import MoodleBridgeError, _raise_if_moodle_exception, validate_moodle_url


class TestMoodleClient(unittest.TestCase):
    def test_validate_moodle_url_accepts_valid_urls(self):
        self.assertEqual(validate_moodle_url("https://courses.ut.edu.vn/"), "https://courses.ut.edu.vn")
        self.assertEqual(validate_moodle_url("http://localhost:8088/moodle/"), "http://localhost:8088/moodle")

    def test_validate_moodle_url_blocks_ssrf_and_bad_schemes(self):
        with self.assertRaises(MoodleBridgeError):
            validate_moodle_url("ftp://courses.ut.edu.vn")
        with self.assertRaises(MoodleBridgeError):
            validate_moodle_url("http://169.254.169.254/latest/meta-data")
        with self.assertRaises(MoodleBridgeError):
            validate_moodle_url("https://user:pass@courses.ut.edu.vn")

    def test_moodle_exception_mapping(self):
        with self.assertRaises(MoodleBridgeError) as ctx:
            _raise_if_moodle_exception({"exception": "moodle_exception", "errorcode": "invalidtoken"})
        self.assertEqual(ctx.exception.status_code, 401)
        self.assertEqual(ctx.exception.error_code, "invalidtoken")


if __name__ == "__main__":
    unittest.main()
