"""Uses a transcript the campaign supplies, so the bot listens only to the parts it wants to cut."""
import re

import sources

STAMP = re.compile(r"(?<![\d:])(?:(\d{1,2}):)?(\d{1,2}):(\d\d)(?:[.,]\d{1,3})?(?![\d:])")


def words_of(name):
    return {w for w in re.findall(r"\w{3,}", name.lower())} - {"transcript", "master", "full", "final", "video", "mp4", "mov", "txt", "episode"}


def find(items, f):
    """The transcript that goes with this video, or None. Never a guess between several people."""
    same = [i for i in items if not i["video"] and not i["image"] and i["folder"] == f["folder"] and sources.TRANSCRIPT.search(i["name"])]
    named = [i for i in same if words_of(i["name"]) & words_of(f["name"])]
    if len(named) == 1:
        return named[0]
    videos = [i for i in items if i["video"] and i["folder"] == f["folder"]]
    return same[0] if len(same) == 1 and len(videos) == 1 else None


def spread(text, start, end):
    """Split text into short lines and share the time between them by length."""
    parts, total, at = re.findall(r"[^.?!\n]+[.?!]*", text), max(1, len(text)), 0
    lines = []
    for p in parts:
        if p.strip():
            lines.append({"start": start + (end - start) * at / total, "end": start + (end - start) * (at + len(p)) / total, "text": " ".join(p.split())})
        at += len(p)
    return lines


def read(text, seconds):
    """Lines with times, and whether the times are exact. Without usable times they are estimated from the position in the text."""
    text = re.sub(r"-->\s*[\d:.,]+", "", text)  # the end time in subtitle files
    text = re.sub(r"(?m)^\s*\d+\s*$", "", text)  # and the line numbers
    found = [(int(m[1] or 0) * 3600 + int(m[2]) * 60 + int(m[3]), m.start(), m.end()) for m in STAMP.finditer(text)]
    rising = sum(b[0] >= a[0] for a, b in zip(found, found[1:]))
    if len(found) >= max(5, seconds / 300) and rising >= 0.95 * (len(found) - 1) and seconds * 0.5 < found[-1][0] <= seconds + 30:
        lines = []
        for n, (at, _, after) in enumerate(found):
            until, stop = (found[n + 1][0], found[n + 1][1]) if n + 1 < len(found) else (seconds, len(text))
            lines += spread(text[after:stop].strip(" []()-\n\t"), at, max(at + 1, until))
        return lines, True
    return spread(STAMP.sub("", text), 0, seconds), False
