import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import check_campaigns as cc

CFG = {"platform": "YouTube", "min_rate_per_1k_usd": 0.5, "min_budget_left_usd": 100,
       "max_pages_per_run": 9, "min_budget_left_share": 0.3, "max_creators": 100,
       "max_age_months": 3, "max_views_before_first_payout": 5000, "skip_topics": ["casino"], "delay_seconds": 0}
URL = cc.SITE + "/c/campaigns/e2b071b6-96a0-4fa8-8f9a-23df436d9016"


def page(status="Active", pay="$2.00 per 1,000 views", left="$4,200", rules="Post clips from the show.", plat="TikTok, YouTube"):
    return (f'<title>Demo Campaign</title><meta name="description" content="Demo. {status}. {pay}.">'
            f"<script>link in bio</script><p>Demo pays creators {pay}. Platforms: {plat}. Status: {status}.</p>"
            f"<b>Budget</b> $800 / $5,000\u2066{left}\u2069 remaining. Reference materials 2 files<p>Clip the footage. {rules}</p>")


class Check(unittest.TestCase):
    def why(self, **k):
        return cc.reject_reason(cc.parse(page(**k), URL), CFG)

    def test_filter(self):
        self.assertIsNone(self.why())
        self.assertEqual(self.why(status="Paused"), "not open")
        self.assertEqual(self.why(pay="$50 per video"), "not pay-per-view")
        self.assertEqual(self.why(left="$0"), "budget nearly gone")
        self.assertEqual(self.why(plat="TikTok"), "wrong platform")
        self.assertEqual(self.why(pay="$0.20 per 1,000 views"), "rate too low")
        for r in ("Put the link in your bio", "Add your tracking link", "Paid per signup"):
            self.assertEqual(self.why(rules=r), "needs a link, clicks or signups", r)
        self.assertEqual(self.why(rules="You must live in the US."), "only for one country")
        self.assertEqual(self.why(rules="Your face on camera."), "needs filming or a slideshow")
        self.assertEqual(self.why(rules="A new casino."), "topic you skip")
        self.assertIsNone(self.why(rules="Download footage from the Drive link. Caption must include #BrandPartner."))

    def test_skips_ugc(self):
        c = cc.parse(page().replace("Demo Campaign", "Demo UGC Campaign: $2.00"), URL)
        self.assertEqual(cc.reject_reason(c, CFG), "UGC or music, not clipping")

    def test_warning(self):
        c = cc.parse(page(rules="At least 40% of the audience must be in Tier 1 countries."), URL)
        self.assertEqual(c["warnings"], ["audience country rule"])

    def test_newer_layout(self):
        c = cc.parse("<title>x</title><p>A pays creators $0.25\u2013$1.00 per 1,000 views; varies by platform. Platforms: TikTok, YouTube. "
                     "$4,461.43 of $4,500.00 budget left. Status: Accepting clips. TikTok Per 1K views $1.00 Min payout $1.00 "
                     "YouTube Per 1K views $0.25 Min payout $5.00 Max payout $35.00 "
                     "Content requirements 2 rules Visible once you join</p>", URL)
        self.assertEqual((c["rate_per_1k"], c["min_payout"], c["budget_left"]), (0.25, 5.0, 4461.43))
        self.assertEqual(c["warnings"], ["some rules hidden until you join"])

    def test_unreadable(self):
        self.assertIsNone(cc.parse("<title>Something else</title>", URL))

    def run_main(self, body):
        site = {"/robots.txt": "User-agent: *\nDisallow: /api/",
                "/sitemap.xml": f"<sitemapindex><loc>{cc.SITE}/sitemap-campaigns.xml</loc></sitemapindex>",
                "/sitemap-campaigns.xml": f"<url><loc>{URL}</loc><lastmod>2026-12-01</lastmod></url>"}
        here = os.getcwd()
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            os.chdir(d)
            try:
                json.dump(CFG, open("config.json", "w"))
                with mock.patch.object(cc, "fetch", lambda u: site.get(u[len(cc.SITE):], body)):
                    cc.main()
                return json.load(open("campaigns.json"))
            finally:
                os.chdir(here)

    def test_whole_run(self):
        self.assertEqual(len(self.run_main(page())), 1)
        with self.assertRaises(SystemExit):
            self.run_main("<p>new layout</p>")


if __name__ == "__main__":
    unittest.main()
