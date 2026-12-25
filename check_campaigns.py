"""Find open pay-per-view campaigns on Content Rewards' public pages.

Reads the sitemap, opens the most recently changed campaign pages, and keeps
those that pay per 1,000 views and need no link clicks or signups.
Exits with an error if the site can't be read, so GitHub marks the run failed.
"""
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import urllib.robotparser
from html.parser import HTMLParser

SITE = "https://contentrewards.com"
AGENT = "clip-agent/0.1 (+https://github.com/yashwanthhd0302/clip-agent)"
CLOSED = {"paused", "ended", "completed", "closed", "expired", "draft", "archived", "finished"}

# Any of these in the rules means more than plain views is needed: skip.
LINK_RULES = [
    r"link in (?:your |the )?(?:bio|description|caption|comments?)",
    r"(?:pinned?|first) comment[^.]{0,40}\blink\b",
    r"(?:include|add|put|place|use) (?:your |the |a |this )?(?:tracking |unique |custom )?(?:link|url)\b",
    r"\b(?:affiliate|referral|tracking) (?:link|code)",
    r"\bper (?:click|sign-?up|install|lead|sale|conversion)\b",
    r"\bcost per (?:click|action|install)\b",
]
# Things a clip cut from existing footage by someone outside the US can't satisfy.
CANT_DO = {
    "only for one country": r"must (?:live|reside|be (?:based|located)) in|only (?:for|open to) (?:clippers|creators)[^.]{0,30}\b(?:in|from)\b"
                            r"|\b(?:US|USA|UK)[ -](?:based )?(?:creators|clippers|residents) only|post from a US",
    "needs filming or a slideshow": r"\bslide ?shows?\b|your (?:own )?face|on camera|film yourself|record yourself|screen recording of"
                                    r"|split-screen|walkthrough|talking[- ]head|react(?:ion)? to|your first-ever|add your own (?:reaction|commentary)",
    "other language": r"\b(?:German|French|Spanish|Italian|Dutch|Arabic|Portuguese|Polish) only\b|solo en espa|solo in italiano|enlace|vind je|poste les",
}
FOOTAGE = (r"\bclip (?:the|real|high|any|his|her|their|our|funn|best|sega|dana)|\bclips? (?:from|of)\b|\bcut\b|turn [^.]{0,80} into [^.]{0,40}(?:clip|short|video)"
           r"|\bfootage\b|google drive|dropbox|content (?:folder|library|bank)|assets folder|\bpodcast|\blivestream|\bepisodes?\b|\binterviews?\b")
# These don't rule a campaign out, but a person should see them.
WARNINGS = {
    "some rules hidden until you join": r"(?:Content|Creator) requirements \d+ (?:rules?|requirements?) Visible once you join",
    "pay depends on viewers' country": r"varies by audience country",
    "audience country rule": r"tier[ -]?(?:1|one)\b|\d+\s*% [^.]{0,60}(?:audience|viewers|views)[^.]{0,40}(?:US|USA|UK|United States)\b",
    "needs demographics proof": r"demo(?:graphics?)? (?:verification|proof|screenshot)|proof of demographics|analytics screenshot",
    "minimum engagement": r"\d(?:\.\d+)?\s*% engagement|engagement rate",
    "needs approval to join": r"\bapply to join\b|application required|requires? (?:an )?application",
}


class Text(HTMLParser):
    """Collect visible text and meta descriptions."""

    def __init__(self):
        super().__init__()
        self.skip, self.in_title = 0, False
        self.title, self.meta, self.parts = "", "", []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in ("script", "style", "noscript"):
            self.skip += 1
        elif tag == "title":
            self.in_title = True
        elif tag == "meta" and attrs.get("name") == "description":
            self.meta = attrs.get("content") or ""

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript"):
            self.skip = max(0, self.skip - 1)
        elif tag == "title":
            self.in_title = False

    def handle_data(self, data):
        if self.skip:
            return
        if self.in_title:
            self.title += data
        elif data.strip():
            self.parts.append(data.strip())


def money(text):
    return float(text.replace(",", ""))


def clean(text):
    # Drop the invisible direction marks the site puts around amounts.
    return re.sub(r"\s+", " ", re.sub(r"[\u200e\u200f\u2066-\u2069]", " ", text)).strip()


def parse(page, url, platform="YouTube"):
    """Return campaign details, or None if this doesn't look like a campaign page."""
    p = Text()
    p.feed(page)
    body, meta = clean(" ".join(p.parts)), clean(p.meta)
    status = re.search(r"Status: ([A-Za-z ]+?)\.", body)
    platforms = re.search(r"Platforms: ([^.]+)\.", body)
    if not status:
        return None
    amount = r"\$([\d,]+(?:\.\d+)?)"
    # Best source is the platform's own row; the summary line may give a range, so take its low end.
    row = re.search(re.escape(platform) + r" Per 1K views " + amount + r"(?: Min payout " + amount + ")?", body)
    rate = row or re.search(amount + r"(?:\s*[\u2013-]\s*\$[\d,.]+)? per 1,000 views", meta + " " + body)
    left = re.search(amount + r" of \$[\d,.]+ budget left", body) or re.search(amount + r"\s*remaining", body)
    total = re.search(r" of " + amount + r" budget left", body)
    crowd = re.search(r"Launched (today|yesterday|.{1,20}? ago) .{0,60}?([\d.,]+)(K?) CPM", body)
    # The campaign's own words, without the site's menus or the leaderboard.
    own = re.search(r"Status: [^.]+\.(.*?)(?:Top clippers|$)", body)
    return {
        "title": clean(p.title),
        "budget_total": money(total.group(1)) if total else None,
        "creators": round(money(crowd.group(2)) * (1000 if crowd.group(3) else 1)) if crowd else None,
        "launched": crowd.group(1) if crowd else None,
        "has_files": bool(re.search(r"Reference materials \d+ files?", body)),
        "own_text": own.group(1) if own else body,
        "url": url,
        "status": status.group(1),
        "platforms": [x.strip() for x in platforms.group(1).split(",")] if platforms else [],
        "rate_per_1k": money(rate.group(1)) if rate else None,
        "min_payout": money(row.group(2)) if row and row.group(2) else None,
        "budget_left": money(left.group(1)) if left else None,
        "warnings": [n for n, rx in WARNINGS.items() if re.search(rx, body, re.I)],
        "link_rule": next((m.group(0) for rx in LINK_RULES if (m := re.search(rx, body, re.I))), None),
        "text": body,
    }


def reject_reason(c, cfg):
    """Why this campaign doesn't fit, or None if it does."""
    if c["status"].lower() in CLOSED:
        return "not open"
    if c["rate_per_1k"] is None:
        return "not pay-per-view"
    if cfg["platform"].lower() not in [x.lower() for x in c["platforms"]]:
        return "wrong platform"
    if c["rate_per_1k"] < cfg["min_rate_per_1k_usd"]:
        return "rate too low"
    if c["budget_left"] is None:
        return "budget unknown"
    if c["budget_left"] < cfg["min_budget_left_usd"]:
        return "budget nearly gone"
    if re.search(r"\b(?:UGC|Music) Campaign", c["title"], re.I):
        return "UGC or music, not clipping"
    if c["link_rule"]:
        return "needs a link, clicks or signups"
    own = c["title"] + " " + c["own_text"]
    for why, rx in CANT_DO.items():
        if re.search(rx, own, re.I):
            return why
    if re.search(r"\b(?:" + "|".join(cfg["skip_topics"]) + r")\b", own, re.I):
        return "topic you skip"
    if not c["has_files"] and not re.search(r"google drive|dropbox|drive (?:in|link|folder)", own, re.I):
        return "no files to clip from"
    if not re.search(FOOTAGE, own, re.I):
        return "doesn't mention footage to clip"
    if c["budget_total"] and c["budget_left"] / c["budget_total"] < cfg["min_budget_left_share"]:
        return "budget nearly gone"
    if c["creators"] is not None and c["creators"] > cfg["max_creators"]:
        return "too many creators"
    months = re.match(r"(\d+|a|an) (month|year)", c["launched"] or "")
    if months and (months.group(2) == "year" or (months.group(1).isdigit() and int(months.group(1)) > cfg["max_age_months"])):
        return "too old"
    if views_to_get_paid(c) > cfg["max_views_before_first_payout"]:
        return "minimum payout too high"
    return None


def views_to_get_paid(c):
    return round(1000 * (c["min_payout"] or 0) / c["rate_per_1k"])


def value(c):
    """Rough money per creator: pay rate times budget left, shared by how crowded it is."""
    return c["rate_per_1k"] * min(c["budget_left"], 10000) / ((c["creators"] or 0) + 10)


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": AGENT})
    for wait in (5, 20, 60, None):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code not in (500, 502, 503, 504) or wait is None:
                raise
        time.sleep(wait)


def campaign_urls(sitemap):
    found = []
    for block in re.findall(r"<url>(.*?)</url>", sitemap, re.S):
        loc = re.search(r"<loc>\s*(.*?)\s*</loc>", block, re.S)
        mod = re.search(r"<lastmod>\s*(.*?)\s*</lastmod>", block, re.S)
        if loc and re.fullmatch(re.escape(SITE) + r"/c/campaigns/[0-9a-f-]{36}", html.unescape(loc.group(1))):
            found.append((mod.group(1) if mod else "", html.unescape(loc.group(1))))
    return [u for _, u in sorted(found, reverse=True)]


def cell(text):
    return re.sub(r"[\[\]<>`]", "", text).replace("|", "/")


def report(kept, reasons, checked, unread):
    lines = [f"# {len(kept)} matching campaigns", "",
             f"Checked {checked} campaign pages; {unread} could not be read.", ""]
    if kept:
        lines += ["| Campaign | Per 1K views | Views before first payout | Budget left | Creators | Watch out for |", "|---|---|---|---|---|---|"]
        lines += [f"| [{cell(c['title'])}]({c['url']}) | ${c['rate_per_1k']:.2f} | {views_to_get_paid(c):,} | ${c['budget_left']:,.0f} "
                  f"| {'?' if c['creators'] is None else c['creators']} | {', '.join(c['warnings']) or '-'} |" for c in kept]
    lines += ["", "Skipped:"] + [f"- {k}: {v}" for k, v in sorted(reasons.items(), key=lambda x: -x[1])]
    return "\n".join(lines) + "\n"


def main():
    with open("config.json") as f:
        cfg = json.load(f)
    robots_txt, sitemap = fetch(SITE + "/robots.txt"), fetch(SITE + "/sitemap.xml")
    if "<sitemapindex" in sitemap:  # the list is split across several files
        parts = re.findall(r"<loc>\s*(" + re.escape(SITE) + r"/[^<\s]+)", sitemap)
        sitemap = "".join(fetch(u) for u in parts if "campaign" in u) or sitemap
    robots = urllib.robotparser.RobotFileParser()
    robots.parse(robots_txt.splitlines())
    listed = campaign_urls(sitemap)
    urls = [u for u in listed if robots.can_fetch(AGENT, u)]
    if not urls:
        print(f"Sitemap: {len(sitemap)} characters, {sitemap.count('<loc>')} links, {len(listed)} campaigns")
        print("Sitemap start:", sitemap[:1500])
        print("robots.txt start:", robots_txt[:1500])
        sys.exit("No readable campaign pages in the sitemap: the site has changed or disallows this.")
    print("Campaigns listed:", len(urls))
    urls = urls[:cfg["max_pages_per_run"]]
    kept, reasons, statuses, unread = [], {}, {}, 0
    for url in urls:
        time.sleep(cfg["delay_seconds"])
        try:
            page = fetch(url)
            c = parse(page, url, cfg["platform"])
            if c is None and not unread:
                print("First unreadable page:", url, clean(re.sub(r"<[^>]+>", " ", page))[:1500])
        except urllib.error.HTTPError as e:
            if e.code in (403, 429):
                sys.exit(f"The site refused the request (HTTP {e.code}). Stopping.")
            c = None
        except OSError:
            c = None
        if c is None:
            unread += 1
            continue
        statuses[c["status"]] = statuses.get(c["status"], 0) + 1
        why = reject_reason(c, cfg)
        if why:
            reasons[why] = reasons.get(why, 0) + 1
        else:
            kept.append(c)
    kept.sort(key=value, reverse=True)
    with open("campaigns.json", "w") as f:
        json.dump(kept, f, indent=2)
    out = report(kept, reasons, len(urls), unread)
    with open("CAMPAIGNS.md", "w") as f:
        f.write(time.strftime("Last checked: %Y-%m-%d %H:%M UTC\n\n", time.gmtime()) + out)
    print(out)
    print("Statuses seen:", statuses)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            f.write(out)
    if unread * 2 > len(urls):
        sys.exit("Most pages could not be read: the page layout has probably changed.")


if __name__ == "__main__":
    main()
