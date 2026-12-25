import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import youtube


class Upload(unittest.TestCase):
    def test_details(self):
        d = youtube.details({"title": "a <b> " + "x" * 200, "description": "é" * 5000, "paid": True}, "private")
        self.assertEqual(d["status"]["privacyStatus"], "private")
        self.assertTrue(d["paidProductPlacementDetails"]["hasPaidProductPlacement"])
        self.assertLessEqual(len(d["snippet"]["title"]), 100)
        self.assertLessEqual(len(d["snippet"]["description"].encode()), 4900)
        self.assertNotIn("<", d["snippet"]["title"])


if __name__ == "__main__":
    unittest.main()
