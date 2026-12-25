import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import make_clip as mc
import sources as src

R = {"clip_only": True, "why_not": "", "required_in_description": ["#BrandPartner"], "forbidden_phrases": ["free next week", "ad"],
     "disclosure": "", "on_screen_end_text": "", "min_seconds": 0, "max_seconds": 0, "needs_human": []}
CFG = {"min_clip_seconds": 15, "max_clip_seconds": 50}


class Clip(unittest.TestCase):
    def test_fit_uses_whole_lines(self):
        lines = [{"start": i * 6, "end": i * 6 + 5} for i in range(20)]
        self.assertEqual(mc.fit(lines, 3, 3, 15, 50), (6, 23))
        a, b = mc.fit(lines, 0, 19, 15, 50)
        self.assertLessEqual(b - a, 50)
        self.assertEqual(mc.fit(lines, 0, 0, 15, 50), (0, 17))

    def test_tighten_skips_filler_and_dead_air(self):
        words = [{"text": t, "start": i, "end": i + 0.5} for i, t in enumerate(["before.", "So,", "um", "nobody", "believed", "it.", "Next"])]
        start, end = mc.tighten(words, 1, 5.5, 2)
        self.assertAlmostEqual(start, 2.92)
        self.assertAlmostEqual(end, 5.62)
        self.assertAlmostEqual(mc.tighten(words, 1, 5.5, 4)[0], 0.92)  # too short without the filler, so keep it

    def test_ending_must_be_allowed(self):
        from unittest import mock
        lines = [{"start": i * 6, "end": i * 6 + 5, "text": "x"} for i in range(20)]
        with mock.patch.object(mc, "ask", lambda *a: {"finish": "x", "last_line": 5}):
            self.assertEqual(mc.pick_ending(CFG, "idea", lines, 1, 3, 20, 58), 5)
        with mock.patch.object(mc, "ask", lambda *a: {"finish": "x", "last_line": 19}):
            self.assertEqual(mc.pick_ending(CFG, "idea", lines, 1, 3, 20, 58), 3)

    def test_peaks(self):
        heat = [{"start_time": i * 10, "end_time": i * 10 + 10, "value": v} for i, v in enumerate([1, .1, .2, .9, .8, .1, .1, .1, .1, .1, .1, .7])]
        self.assertEqual(mc.top_peaks(heat, 120, 2), [35, 115])
        self.assertEqual(mc.most_replayed(600, "1:05, 20:00", ""), ([65], "the times you gave"))

    def test_limits(self):
        self.assertEqual(mc.limits(CFG, R), (15, 50))
        self.assertEqual(mc.limits(CFG, {**R, "min_seconds": 61}), (61, 81))
        self.assertEqual(mc.limits(CFG, {**R, "max_seconds": 10}), (5, 10))
        self.assertEqual(mc.limits({"min_clip_seconds": 30, "max_clip_seconds": 58}, {**R, "min_seconds": 15, "max_seconds": 30}), (15, 30))

    def test_description_and_checks(self):
        d = mc.describe("Fun moment.", R, "Paid partnership with X")
        self.assertTrue(d.startswith("Paid partnership") and d.endswith("#BrandPartner"))
        ok = {"seconds": 30, "width": 1080, "height": 1920, "audio": True}
        self.assertEqual(mc.problems(ok, R, [d, "a bad day"], 15, 50), [])
        self.assertEqual(len(mc.problems(ok, R, ["It is FREE next week!"], 15, 50)), 1)
        self.assertEqual(len(mc.problems({**ok, "seconds": 70}, R, [], 15, 50)), 1)

    def test_subtitles_cannot_be_injected(self):
        s = mc.subtitles([{"text": "{\\b1}hi", "start": 1, "end": 2}], 0, 5, "a{\\p1}b", "Ad", "")
        self.assertNotIn("\\p1", s)
        self.assertNotIn("\\b1", s)

    def test_moments_never_overlap(self):
        from unittest import mock
        words = [{"text": "word.", "start": i * 5, "end": i * 5 + 4.9} for i in range(60)]
        moments = [{"idea": "a", "first_line": 0, "last_line": 5, "score": 90}, {"idea": "b", "first_line": 3, "last_line": 8, "score": 85},
                   {"idea": "c", "first_line": 20, "last_line": 25, "score": 80}, {"idea": "weak", "first_line": 40, "last_line": 45, "score": 20}]
        cfg = {"max_ai_windows": 6, "min_score_for_extra_clips": 60}
        with mock.patch.object(mc, "probe", lambda v: {"seconds": 300, "audio": True, "width": 9}), \
                mock.patch.object(mc, "transcribe", lambda v, c: words), mock.patch.object(mc, "pick_moments", lambda *a: moments), \
                mock.patch.object(mc, "pick_ending", lambda c, i, ln, f, last, *a: last), \
                mock.patch.object(mc, "write_words", lambda *a: {"hook": "h", "title": "t", "description": "d"}), \
                mock.patch.dict(os.environ, {"PEAKS": "", "YOUTUBE_URL": ""}):
            got = [p[2]["idea"] for p in mc.choose(cfg, "v", mc.NO_RULES, "", 15, 58, 3, True)]
        self.assertEqual(got, ["a", "c"])

    def test_only_replayed_parts(self):
        from unittest import mock
        picked = lambda a, b: ({"seconds": 150}, [], {"idea": "x"}, a, b, "why", "said")
        parts = [("p0", 100, 60, "why", ""), ("p1", 130, 60, "why", ""), ("p2", 900, 60, "why", "")]
        with mock.patch.object(mc, "replayed_parts", lambda *a: parts), \
                mock.patch.object(mc, "choose", lambda *a, **k: iter([picked(40, 70)])), \
                mock.patch.object(src, "save", side_effect=AssertionError("must not download everything")):
            got = [(v, o + s) for v, o, _, _, _, s, *_ in mc.clips_from({}, {}, {}, "", 15, 58, 3, True, [])]
        self.assertEqual(got, [("p0", 140), ("p1", 170), ("p2", 940)])

    def test_knows_when_trying_again_is_pointless(self):
        for trouble, final in ((["it is private"], True), (["its owner turned off downloading"], True), (["no connection"], False),
                               (["Google says too many people downloaded it today"], False)):
            with self.assertRaises(SystemExit) as stop:
                mc.give_up("No.", trouble)
            self.assertEqual(str(stop.exception).startswith("CAN'T DO"), final)

    def test_refusals_are_explained(self):
        self.assertIn("24 hours", src.why_refused("<p>Too many users have viewed or downloaded this file recently.</p>"))
        self.assertIn("private", src.why_refused("<p>You need access</p>"))

    def test_merge_rules_keeps_strictest(self):
        m = mc.merge_rules([{**mc.NO_RULES, "max_seconds": 60, "forbidden_phrases": ["free"], "brand": "X"},
                            {**mc.NO_RULES, "max_seconds": 30, "min_seconds": 10, "clip_only": False, "forbidden_phrases": ["Free", "win"]}])
        self.assertEqual((m["max_seconds"], m["min_seconds"], m["clip_only"], m["forbidden_phrases"], m["brand"]), (30, 10, False, ["free", "win"], "X"))
        self.assertEqual(mc.NO_RULES["forbidden_phrases"], [])

    def test_pieces_lose_nothing(self):
        text = "line one\n" * 3000 + "x" * 20000
        parts = mc.pieces(text)
        self.assertEqual("".join(parts), text)
        self.assertTrue(all(len(p.encode()) <= 9000 for p in parts))

    def test_sorting_is_checked(self):
        items = [src.item("rules", "guidelines", text="Do this"), src.item("a.mp4", "all"), src.item("ex.mp4", "examples"), src.item("logo.png", "all")]
        footage, examples = src.sort_items(items, {"footage": [0, 3, 1, 99], "examples": [2]})
        self.assertEqual([i["name"] for i in footage + examples], ["a.mp4", "ex.mp4"])
        self.assertEqual([i["name"] for i in src.sort_items(items, {"footage": [], "examples": [2]})[0]], ["a.mp4"])

    def test_library_with_a_folder_per_person(self):
        from unittest import mock
        doc = "application/vnd.google-apps.document"
        files = [("1", "START HERE - how to use this library", doc, ()), ("2", "Danny Dunk - START HERE", doc, ("Danny",)),
                 ("3", "Danny Dunk TRANSCRIPT", doc, ("Danny",)), ("4", "Danny Dunk full episode", "video/mp4", ("Danny",)),
                 ("5", "GZ - START HERE", doc, ("GZ",)), ("6", "GZ v1.0 master", "video/quicktime", ("GZ",)), ("7", "Watermark", "image/png", ())]
        with mock.patch.object(src, "list_folder", lambda k: files):
            items = src.open_link("https://drive.google.com/drive/folders/abcdefghijklmnop", "all", 0)
        self.assertEqual([i["id"] for i in items if i["video"]], ["4", "6"])  # by file type, not by name
        danny = next(i for i in items if i["id"] == "4")
        self.assertEqual([i["id"] for i in items if i["document"] and src.belongs(i, danny)], ["1", "2"])  # no transcript, not GZ's
        asked = []
        rules = {**mc.NO_RULES, "brand": "The Gap King", "watermark": "required"}
        with mock.patch.object(src, "google_doc", lambda k: f"doc {k}"), mock.patch.dict(os.environ, {"EXTRA_RULES": ""}), \
                mock.patch.object(mc, "read_rules", lambda c, p, extra: asked.append(extra) or rules), \
                mock.patch.object(src, "drive_file", side_effect=src.Unreadable("it is private")):
            plan = mc.plan_for({**CFG, "clips_per_campaign": 3}, None, items, danny, [], {})
        self.assertEqual(asked, ["doc 1\n\ndoc 2"])
        self.assertTrue(any("watermark" in h for h in plan["hold"]))
        self.assertEqual(plan["disclosure"], "Paid partnership with The Gap King")


if __name__ == "__main__":
    unittest.main()
