import os
import sys
import unittest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import youtube


class Upload(unittest.TestCase):
    def test_details(self):
        d = youtube.details({"title": "a <b> " + "x" * 200, "description": "é" * 5000, "paid": True})
        self.assertNotIn("publishAt", d["status"])
        at = datetime(2026, 12, 26, 8, 0, tzinfo=timezone(timedelta(hours=-5)))
        self.assertEqual(youtube.details({"title": "a", "description": "b", "paid": True}, at)["status"],
                         {"privacyStatus": "private", "selfDeclaredMadeForKids": False, "publishAt": "2026-12-26T13:00:00Z"})
        self.assertEqual(d["status"]["privacyStatus"], "private")
        self.assertTrue(d["paidProductPlacementDetails"]["hasPaidProductPlacement"])
        self.assertLessEqual(len(d["snippet"]["title"]), 100)
        self.assertLessEqual(len(d["snippet"]["description"].encode()), 4900)
        self.assertNotIn("<", d["snippet"]["title"])


if __name__ == "__main__":
    unittest.main()
