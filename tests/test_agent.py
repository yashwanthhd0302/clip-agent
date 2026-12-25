import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import agent
import make_clip as mc
import sources as src

DOC = "application/vnd.google-apps.document"
EMPTY = {"footage": [], "examples": [], "watermark": -1, "wishes": "", "blocker": "", "moments": []}


def step(action, number=0, page=1, notes="n", **plan):
    return action, {"notes": notes, **({**EMPTY, **plan} if action == "finish" else {"number": number, "page": page})}


class Agent(unittest.TestCase):
    def explore(self, items, steps):
        self.seen = []
        todo = iter(steps)
        with mock.patch.object(mc, "ask", lambda c, s, user, schema, tools=None: self.seen.append(user) or (next(todo) if tools else next(todo)[1])):
            return agent.explore({"agent_turns": 7}, items, ["https://drive.google.com/drive/folders/x"], "msg", None)

    def test_follows_a_link_hidden_in_a_document(self):
        items = [src.item("Start here", "all", "d1", mime=DOC, folder=(0, "Danny"))]
        hidden = "https://drive.google.com/drive/folders/hiddenfolder123"
        steps = [step("read_document", 0), step("open_link", 1), step("check_video", 1), step("finish", footage=[1, 0, 99], watermark=2,
                 moments=[{"file": 1, "time": "12:34"}, {"file": 1, "time": "soon"}], wishes="hopeful")]
        with mock.patch.object(src, "google_doc", lambda k: f"Danny's footage: {hidden} Watch https://youtu.be/abc\n4:10 the comeback story"), \
                mock.patch.object(src, "links_in", lambda i: [hidden, "https://youtu.be/abc", "https://evil.example/x"]), \
                mock.patch.object(src, "list_folder", lambda k: [("v", "Danny full", "video/mp4", ()), ("w", "Watermark", "image/png", ())]), \
                mock.patch.object(src, "remote", lambda i: "https://x"), \
                mock.patch.object(mc, "probe", lambda u: {"seconds": 600, "width": 1920, "height": 1080, "audio": True}):
            plan = self.explore(items, steps)
        self.assertEqual([i["id"] for i in plan["footage"]], ["v"])  # never the document or a number that doesn't exist
        self.assertEqual((plan["footage"][0]["moments"], plan["watermark"]["id"], plan["youtube"]), (["12:34"], "w", ["https://youtu.be/abc"]))
        self.assertTrue(src.belongs(items[0], plan["footage"][0]))  # Danny's rules still apply to it
        self.assertNotIn("evil.example", "".join(self.seen))
        self.assertIn("10.0 minutes", self.seen[-1])
        self.assertIn("4:10 the comeback story", self.seen[-1])
        self.assertIn("NOT OPENED from Start here: Danny's footage:", self.seen[1])

    def test_survives_mistakes_and_running_out_of_turns(self):
        items = [src.item("a.mp4", "all", "a", folder=(0,))]
        plan = self.explore(items, [step("open_link", 50), step("open_link", 50), step("read_document", 0)] + [step("dance"), ("check_video", {}), step("check_video", 7), ("finish", {"footage": "all", "moments": [3]})])
        self.assertEqual([i["id"] for i in plan["footage"]], ["a"])

    def test_never_cuts_sample_clips(self):
        items = [src.item("Danny master", "all", "a", mime="video/mp4"), src.item("viral one", "WINNING CLIP last month", "b", mime="video/mp4"),
                 src.item("other", "all", "c", mime="video/mp4")]
        plan = self.explore(items, [step("finish", footage=[1, 0])])
        self.assertEqual(([i["id"] for i in plan["footage"]], [i["id"] for i in plan["examples"]]), (["a"], ["b"]))

    def test_prompt_fits_the_minute_limit(self):
        items = [src.item(f"A rather long file name number {n}", "library/some folder", str(n), mime="video/mp4", folder=(0,)) for n in range(400)]
        s = agent.Scout({}, items, ["https://drive.google.com/x"] * 20, "m" * 5000, {"title": "t" * 80, "own_text": "o" * 5000})
        s.notes, s.paper = "n" * 9000, "p" * 9000
        with mock.patch.object(mc, "ask", lambda c, system, user, schema, tools=None: len((system + user + mc.json.dumps(tools)).encode())):
            self.assertLess(s.step(5, "r" * 9000) // 3 + 1500, 6500)

    def test_clip_maker_falls_back_when_the_agent_fails(self):
        two = [src.item("a.mp4", "x", "a"), src.item("b.mp4", "x", "b")]
        with mock.patch.object(mc, "open_all", lambda *a: (two, [])), mock.patch.object(agent, "explore", side_effect=SystemExit("Groq error 400")), \
                mock.patch.object(mc, "sort_links", lambda *a: (two, [])):
            self.assertEqual(mc.investigate({}, ["l"], "", None)["footage"], two)
        with mock.patch.object(mc, "open_all", lambda *a: (two, [])), \
                mock.patch.object(agent, "explore", side_effect=SystemExit("Groq's daily limit is used up.")), self.assertRaises(SystemExit):
            mc.investigate({}, ["l"], "", None)


if __name__ == "__main__":
    unittest.main()
