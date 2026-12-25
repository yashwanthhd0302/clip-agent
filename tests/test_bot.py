import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot
import make_clip as mc

PAGE = bot.cc.SITE + "/c/campaigns/e2b071b6-96a0-4fa8-8f9a-23df436d9016"
DRIVE = "https://drive.google.com/file/d/abc/view"


class Bot(unittest.TestCase):
    def test_rules_are_not_commands(self):
        self.assertEqual([bot.command_in(t) for t in ("Stop", "skip this one", "/Go", "Stop scrolling hooks work best here", "Google")],
                         ["stop", "skip", "go", "", ""])

    def test_reads_reply(self):
        j = bot.read_request({"message_id": 5, "text": DRIVE + "\nNo swearing", "reply_to_message": {"text": "Demo\n" + PAGE}})
        self.assertEqual((j["campaign"], j["links"], j["rules"]), (PAGE, [DRIVE], "No swearing"))
        j = bot.read_request({"message_id": 5, "text": f"{PAGE} https://youtu.be/abc {DRIVE} peak 12:34, 1:02:03\nTag @x at 5:30"})
        self.assertEqual((j["links"], j["youtube"], j["peaks"], j["rules"]), ([DRIVE], "https://youtu.be/abc", "12:34, 1:02:03", "Tag @x at 5:30"))
        self.assertEqual(bot.read_request({"message_id": 5, "text": PAGE + " https://youtu.be/abc"})["links"], [])
        self.assertEqual(bot.read_request({"message_id": 5, "text": f"{PAGE} {DRIVE} tag https://www.instagram.com/brand"})["links"], [DRIVE])
        self.assertIsNone(bot.read_request({"message_id": 5, "text": "hi"}))
        self.assertEqual(bot.read_request({"message_id": 5, "text": DRIVE}), "which")
        j = bot.read_request({"message_id": 5, "text": f"Rules {DRIVE}1\nAll content", "reply_to_message": {"text": PAGE},
                              "entities": [{"type": "text_link", "url": DRIVE + "2"}, {"type": "bold"}]})
        self.assertEqual(j["links"], [DRIVE + "1", DRIVE + "2"])

    def test_retry_reuses_old_links(self):
        j = bot.read_request({"message_id": 9, "text": "Retry", "reply_to_message": {"message_id": 5, "text": DRIVE}}, "u1")
        self.assertEqual((j["links"], j["message"], j["campaign"]), ([DRIVE], 9, "u1"))
        self.assertIsNone(bot.read_request({"message_id": 9, "text": "retry"}, "u1"))

    def test_ignores_strangers(self):
        sent = []
        text = PAGE + " " + DRIVE
        ups = [{"update_id": 1, "message": {"message_id": 1, "chat": {"id": 999}, "text": text}},
               {"update_id": 2, "message": {"message_id": 2, "chat": {"id": 42}, "text": text}}]
        here = os.getcwd()
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"TELEGRAM_CHAT_ID": "42"}, clear=False), \
                mock.patch.object(bot, "call", lambda m, **k: sent.append((m, k)) or ups):
            os.environ.pop("GITHUB_OUTPUT", None)
            os.chdir(d)
            try:
                bot.fetch()
                with open("jobs.json") as f:
                    self.assertEqual([j["message"] for j in json.load(f)], [2])
            finally:
                os.chdir(here)
        self.assertTrue(all(k.get("chat_id", 42) == 42 for _, k in sent))
        self.assertIn(("getUpdates", {"offset": 3, "limit": 1}), sent)


class Queue(unittest.TestCase):
    def setUp(self):
        self.here, self.dir = os.getcwd(), tempfile.TemporaryDirectory()
        os.chdir(self.dir.name)
        self.sent = []
        self.updates = []
        self.old = {}
        for p in (mock.patch.object(bot, "say", lambda t, **k: self.sent.append(t)),
                  mock.patch.object(bot, "call", lambda m, **k: self.updates),
                  mock.patch.dict(os.environ, {"TELEGRAM_CHAT_ID": "42"})):
            p.start()
            self.addCleanup(p.stop)
        os.environ.pop("GITHUB_OUTPUT", None)

    def tearDown(self):
        os.chdir(self.here)
        self.dir.cleanup()

    def write(self, name, data):
        with open(name, "w") as f:
            json.dump(data, f)

    def message(self, *texts):
        """Send messages. The bot can read them back later, as it does by forwarding."""
        base = max(self.old, default=0) + 1
        for i, t in enumerate(texts):
            self.old[base + i] = {"message_id": base + i, "chat": {"id": 42}, "text": t}
        ups = [{"update_id": i, "message": self.old[i]} for i in range(base, base + len(texts))]
        with mock.patch.object(bot, "call", lambda m, **k: self.old[k["message_id"]] if m == "forwardMessage" else ups):
            bot.fetch()
        with open("jobs.json") as f:
            return json.load(f)

    def fill(self):
        base = {"title": "T: $1", "own_text": "x", "rate_per_1k": 2, "min_payout": 1, "budget_left": 900, "creators": 3, "warnings": []}
        self.write("campaigns.json", [{**base, "url": f"u{i}"} for i in range(5)])
        self.write("config.json", {"clip": {}, "looking_for": "podcasts", "min_fit": 7})
        scores = [(8, "anywhere"), (2, "anywhere"), (10, "other country"), (9, "US or UK"), (7, "anywhere")]
        reply = {"campaigns": [{"number": i, "fit": f, "why": "w", "viewers": v} for i, (f, v) in enumerate(scores)] + [
            {"number": 77, "fit": 10, "why": "made up", "viewers": "anywhere"}]}
        with mock.patch.object(mc, "ask", lambda *a: reply):
            bot.queue()

    def test_one_at_a_time(self):
        self.fill()
        self.assertEqual([c["url"] for c in bot.load(bot.QUEUE, {})["queue"]], ["u3", "u0", "u4"])
        bot.send_next()
        bot.send_next()
        self.assertEqual(len(self.sent), 1)  # it waits for an answer
        self.assertIn("u3", self.sent[0])
        self.assertEqual(self.message(DRIVE + "1"), [])  # it waits for Go
        jobs = self.message(DRIVE + "2", "go")
        self.assertEqual([(j["campaign"], j["links"]) for j in jobs], [("u3", [DRIVE + "1", DRIVE + "2"])])
        bot.send_next()
        self.assertEqual(bot.progress()["current"], "u3")  # not finished until the clip is made
        self.message("Skip this one")
        bot.send_next()
        self.assertEqual(bot.progress()["current"], "u0")
        self.message("skip")
        bot.send_next()
        self.message("skip")
        bot.send_next()
        bot.send_next()
        self.assertEqual(sum("all the good campaigns" in t for t in self.sent), 1)

    def test_collects_until_go(self):
        self.fill()
        bot.send_next()
        self.assertEqual(self.message(DRIVE), [])
        self.assertEqual(self.message("Brief: clips must feel honest and hopeful.", "Content requirements: never mention prices at all."), [])
        self.assertIn("3 messages", self.sent[-1])
        jobs = self.message("Go")
        self.assertEqual([(j["campaign"], j["links"]) for j in jobs], [("u3", [DRIVE])])
        self.assertIn("honest", jobs[0]["rules"])
        self.assertIn("never mention prices", jobs[0]["rules"])
        self.assertEqual(len(self.message("Retry")), 1)
        self.message("Clear")
        self.assertEqual(self.message("Go"), [])
        self.assertEqual(self.message("Brief: only text and no footage link here."), [])
        self.assertEqual(self.message("go"), [])
        self.assertIn("no footage link", self.sent[-1])
        self.message("skip")
        self.assertEqual(bot.progress()["link_messages"], [])

    def test_parked_campaign_comes_back(self):
        from datetime import datetime, timedelta, timezone
        self.fill()
        bot.send_next()
        self.message(DRIVE)
        state, now = bot.progress(), datetime.now(timezone.utc)
        self.assertTrue(bot.park(state, "u3", now - timedelta(hours=26)))
        bot.save(state)
        bot.send_next()
        self.assertEqual(bot.progress()["current"], "u0")  # moved on
        old = {"message_id": 50, "chat": {"id": 42}, "text": DRIVE}
        for expected in (1, 0):  # once, not again on the next check
            with mock.patch.object(bot, "call", lambda m, **k: old if m == "forwardMessage" else []):
                bot.fetch()
            with open("jobs.json") as f:
                jobs = json.load(f)
            self.assertEqual(len(jobs), expected)
            self.assertTrue(all(j["campaign"] == "u3" for j in jobs))
        state = bot.progress()
        self.assertTrue(bot.park(state, "u3") and bot.park(state, "u3"))
        self.assertFalse(bot.park(state, "u3"))  # gives up after three tries
        self.assertEqual(state["current"], "u0")

    def test_stop_while_running(self):
        with open("make_clip.py", "w") as f:
            f.write("import time; time.sleep(60)")
        stop = [{"update_id": 8, "message": {"message_id": 8, "chat": {"id": 42}, "text": "stop"}}]
        with mock.patch.object(bot, "call", lambda m, **k: stop if m == "getUpdates" else None):
            self.assertEqual(bot.run_with_status(dict(os.environ), bot.progress()), "stopped")
        self.sent.clear()
        self.updates = stop
        bot.fetch()  # the same Stop must not be answered twice
        self.assertEqual(self.sent, [])

    def test_stop_cancels_links_sent_before_it(self):
        self.fill()
        bot.send_next()
        self.assertEqual(self.message(DRIVE, "Go", "Stop"), [])

    def test_slots_are_spread_out(self):
        from datetime import datetime, timezone
        cfg, state = {"post_times_us_eastern": ["08:00", "13:00", "19:00"], "hours_to_check": 3}, {}
        now = datetime(2026, 12, 25, 6, 0, tzinfo=timezone.utc)
        got = [bot.next_slot(state, cfg, now).strftime("%d %H") for _ in range(4)]
        self.assertEqual(got, ["25 08", "25 13", "25 19", "26 08"])

    def test_schedules_and_reminds(self):
        from datetime import datetime, timedelta, timezone
        from pathlib import Path
        cfg = {"post_times_us_eastern": ["08:00"], "hours_to_check": 3, "auto_schedule": True, "owner_timezone": "Asia/Kolkata"}
        os.makedirs("out/1")
        asked = []
        upload = lambda video, facts, at: asked.append(at) or ("vid", at is not None)
        with mock.patch.dict(os.environ, {"YOUTUBE_REFRESH_TOKEN": "x"}), mock.patch.object(bot.youtube, "upload", upload):
            state = bot.progress()
            self.write("out/1/details.json", {"problems": [], "hold": []})
            self.assertIn("goes public by itself", bot.put_on_youtube(Path("out/1"), state, cfg, "u3")[0])
            self.assertGreater(asked[0], datetime.now(timezone.utc) + timedelta(hours=3))
            self.write("out/1/details.json", {"problems": [], "hold": ["I couldn't open the rules"]})
            self.assertIn("PRIVATE", bot.put_on_youtube(Path("out/1"), state, cfg, "u3")[0])
            self.assertIsNone(asked[1])
        self.assertEqual(len(state["scheduled"]), 1)
        bot.save(state)
        with mock.patch.object(bot.youtube, "is_public", lambda k: True):
            bot.tell_published()
            self.assertEqual(self.sent, [])  # not yet
            state["scheduled"][0]["at"] = (datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat()
            bot.save(state)
            bot.tell_published()
            bot.tell_published()
        self.assertEqual(len(self.sent), 1)
        self.assertIn("shorts/vid", self.sent[0])

    def test_telegram_trouble_never_loses_clips(self):
        self.fill()
        bot.send_next()
        cfg = {"post_times_us_eastern": ["08:00", "13:00"], "hours_to_check": 3, "auto_schedule": True, "owner_timezone": "Asia/Kolkata"}
        self.write("config.json", cfg)
        self.message(DRIVE, "Go")

        def maker(env, state):
            for n in "12":
                os.makedirs(f"out/{n}")
                self.write(f"out/{n}/details.json", {"title": "t", "hook": "h", "problems": [], "hold": []})
                for name in ("report.md", "clip.mp4"):
                    with open(f"out/{n}/{name}", "w") as f:
                        f.write("x")
            return ""

        def broken(*a, **k):
            raise SystemExit("Telegram is down")
        done = []
        with mock.patch.object(bot, "run_with_status", maker), mock.patch.object(bot, "say", broken), \
                mock.patch.dict(os.environ, {"YOUTUBE_REFRESH_TOKEN": "x"}), \
                mock.patch.object(bot.youtube, "upload", lambda v, f, at: done.append(at) or (f"v{len(done)}", True)):
            bot.work()
        self.assertEqual(len(done), 2)
        state = bot.progress()
        self.assertEqual((state["current"], state["done"], [v["id"] for v in state["scheduled"]]), ("", ["u3"], ["v1", "v2"]))

    def test_ai_limit_keeps_the_same_campaign(self):
        from datetime import datetime, timedelta, timezone
        self.fill()
        bot.send_next()
        self.write("config.json", {"owner_timezone": "Asia/Kolkata"})
        self.message(DRIVE, "Go")
        with mock.patch.object(bot, "run_with_status", lambda e, s: "Groq's daily limit is used up. Minutes to wait: 15"):
            bot.work()
        self.sent.clear()
        bot.send_next()
        self.assertEqual((bot.progress()["current"], self.sent), ("u3", []))  # no new campaign
        self.assertEqual(self.message(), [])  # not yet
        state = bot.progress()
        state["resume"] = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
        bot.save(state)
        self.assertEqual([j["campaign"] for j in self.message()], ["u3"])  # carries on without a word from the owner
        self.assertEqual(self.message(), [])

    def test_moves_on_when_it_cannot_do_a_campaign(self):
        self.fill()
        bot.send_next()
        self.assertEqual(self.message("Source clip: https://www.instagram.com/reel/abc and https://youtu.be/x", "Go"), [])
        self.assertIn("Instagram and YouTube", self.sent[-1])
        bot.send_next()
        self.assertEqual(bot.progress()["current"], "u0")
        self.write("config.json", {"owner_timezone": "Asia/Kolkata"})
        self.message(DRIVE, "Go")
        with mock.patch.object(bot, "run_with_status", lambda e, s: "The AI had a problem"):
            bot.work()
        self.assertEqual(bot.progress()["current"], "u0")  # a passing problem: stay
        with mock.patch.object(bot, "run_with_status", lambda e, s: "CAN'T DO: it is private"):
            bot.work()
        self.assertIn("I can't do this campaign: it is private", self.sent[-1])
        bot.send_next()
        self.assertEqual(bot.progress()["current"], "u4")

    def test_forgotten_link_is_not_a_reason_to_move_on(self):
        self.fill()
        bot.send_next()
        self.message("Brief: clips must feel honest and hopeful.", "Go")
        self.assertEqual(bot.progress()["current"], "u3")
        self.assertIn("no footage link", self.sent[-1])

    def test_closed_campaign_moves_on(self):
        self.fill()
        bot.send_next()
        q = bot.load(bot.QUEUE, {})
        self.write("queue.json", {**q, "queue": q["queue"][1:]})
        bot.send_next()
        self.assertEqual(bot.progress()["current"], "u0")


class Models(unittest.TestCase):
    def test_switches_model_when_one_is_used_up(self):
        import io
        import urllib.error
        used = []

        def groq(req, timeout=0):
            model = json.loads(req.data)["model"]
            used.append(model)
            if model != "c":
                raise urllib.error.HTTPError("u", 429, "", {"retry-after": "7200" if model == "a" else "3600"}, io.BytesIO(b"daily"))
            return io.BytesIO(json.dumps({"usage": {"total_tokens": 5}, "choices": [{"message": {"content": "{}"}}]}).encode())
        cfg = {"ai_model": "a", "backup_models": ["b", "c"], "groq_requests_per_minute": 8, "groq_tokens_per_minute": 7500}
        with mock.patch.object(mc.urllib.request, "urlopen", groq), mock.patch.dict(os.environ, {"GROQ_API_KEY": "x"}), \
                mock.patch.dict(mc.SPENT, {}, clear=True), mock.patch.dict(mc.PACES, {}, clear=True):
            self.assertEqual(mc.ask(cfg, "s", "u", {}), {})
            self.assertEqual(mc.ask(cfg, "s", "u", {}), {})
            self.assertEqual(used, ["a", "b", "c", "c"])
            with self.assertRaisesRegex(SystemExit, "Minutes to wait: 61"):
                mc.ask({**cfg, "backup_models": ["b"]}, "s", "u", {})


class Pace(unittest.TestCase):
    def test_never_over_a_minute(self):
        t = [0.0]
        p = mc.Pace(8, 7500, clock=lambda: t[0], sleep=lambda s: t.__setitem__(0, t[0] + s))
        log = []
        for need, real in [(6000, 5000), (6000, 2000), (3500, 900)] * 6:
            p.wait(need)
            p.used(real)
            log.append((t[0], real))
            t[0] += 3
        for at, _ in log:
            minute = [n for x, n in log if at <= x < at + 60]
            self.assertLessEqual(sum(minute), 7500)
            self.assertLessEqual(len(minute), 8)


if __name__ == "__main__":
    unittest.main()
