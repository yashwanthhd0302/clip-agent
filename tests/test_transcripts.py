import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import sources as src
import transcripts


class Transcripts(unittest.TestCase):
    def test_times_in_different_styles(self):
        srt = "\n".join(f"{n}\n00:{n:02}:00,000 --> 00:{n:02}:05,000\nLine number {n}.\n" for n in range(20))
        plain = "\n".join(f"[{n}:00] Speaker: line {n}. And more." for n in range(20))
        for text in (srt, plain):
            lines, exact = transcripts.read(text, 1200)
            self.assertTrue(exact)
            self.assertNotIn("-->", " ".join(x["text"] for x in lines))
            self.assertAlmostEqual(next(x["start"] for x in lines if "7" in x["text"]), 420, delta=1)

    def test_estimates_without_times(self):
        lines, exact = transcripts.read("One short sentence. " * 100 + "We met at 7:30 that day. " + "Another one here. " * 100, 600)
        self.assertFalse(exact)
        self.assertAlmostEqual(next(x["start"] for x in lines if "We met" in x["text"]), 315, delta=20)

    def test_only_the_right_persons_transcript(self):
        make = lambda name, folder, mime="": src.item(name, "x", name, mime=mime, folder=folder)
        doc = "application/vnd.google-apps.document"
        danny, gz = make("Danny full", (0, "Danny"), "video/mp4"), make("GZ master", (0,), "video/mp4")
        items = [danny, gz, make("Danny TRANSCRIPT", (0, "Danny"), doc), make("GZ transcript", (0,), doc), make("Billy transcript", (0,), doc)]
        self.assertEqual(transcripts.find(items, danny)["name"], "Danny TRANSCRIPT")
        self.assertEqual(transcripts.find([danny, gz, items[4], items[2]], gz)["name"], "Billy transcript")  # the only one beside the only video
        other = make("Reezy master", (0,), "video/mp4")
        self.assertIsNone(transcripts.find(items + [other], other))


if __name__ == "__main__":
    unittest.main()
