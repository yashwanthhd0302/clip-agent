"""Works out what each link from a campaign is: rules, footage, or something to ignore.

Plain code opens the links and lists the files. The AI only sorts that list, and code
checks its answer: footage must be a video, and rules must have readable text.
"""
import io
import re
import shutil
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

VIDEO_TYPES = {".mp4", ".mov", ".mkv", ".webm", ".m4v", ".ogv", ".avi", ".mxf", ".mts", ".m2ts", ".wmv", ".mpg", ".mpeg", ".3gp"}
TEXT_TYPES = {".txt", ".md", ".pdf", ".docx", ".csv", ""}  # no ending: usually a Google Doc
AGENT = "Mozilla/5.0 (compatible; clip-agent/0.1)"


class Unreadable(Exception):
    pass


def get(url, limit=20 << 20):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": AGENT}), timeout=60) as r:
            if "accounts.google.com" in r.url:
                raise Unreadable("it isn't shared with anyone who has the link")
            return r.read(limit)
    except urllib.error.HTTPError as e:
        raise Unreadable("it isn't shared with anyone who has the link" if e.code in (401, 403, 404) else f"error {e.code}")
    except urllib.error.URLError:
        raise Unreadable("no connection")


def to_text(data, name):
    kind = Path(name).suffix.lower()
    if data[:4] == b"%PDF" or kind == ".pdf":
        from pypdf import PdfReader
        return "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(data)).pages[:30])
    if kind == ".docx":
        xml = zipfile.ZipFile(io.BytesIO(data)).read("word/document.xml").decode("utf-8", "replace")
        return re.sub(r"<[^>]+>", "", re.sub(r"</w:p>", "\n", xml))
    text = data.decode("utf-8", "replace")
    return "" if "<html" in text[:2000].lower() or "\0" in text[:2000] else text


def google_doc(key, kind="document"):
    style = {"document": "export?format=txt", "spreadsheets": "export?format=csv", "presentation": "export/txt"}[kind]
    return to_text(get(f"https://docs.google.com/{kind}/d/{key}/{style}"), "x.txt")


def drive_name(key):
    page = get(f"https://drive.google.com/file/d/{key}/view", 1 << 20).decode("utf-8", "replace")
    title = re.search(r"<title>(.*?)(?: - Google Drive)?</title>", page, re.S)
    return title.group(1).strip() if title else ""


def item(name, where, key="", url="", text=""):
    return {"name": name, "where": where, "id": key, "url": url, "text": text.strip(),
            "video": Path(name).suffix.lower() in VIDEO_TYPES}


def read_file(i):
    """Fill in the text of a small document, if it is one."""
    if i["video"] or i["text"] or Path(i["name"]).suffix.lower() not in TEXT_TYPES:
        return i
    try:
        if Path(i["name"]).suffix:
            with drive_file(i["id"]) as r:
                i["text"] = to_text(r.read(20 << 20), i["name"]).strip()
        else:
            i["text"] = google_doc(i["id"]).strip()
    except Exception:  # an image, a shortcut or a private file: it stays a name only
        pass
    return i


def open_link(url, note=""):
    """All files behind one link. `note` is the words next to the link in the message."""
    parts = urllib.parse.urlparse(url)
    host = (parts.hostname or "").lower()
    where = note or host
    doc = re.search(r"/(document|spreadsheets|presentation)/(?:u/\d/)?d/([\w-]{20,})", parts.path)
    if host == "docs.google.com" and doc:
        return [item("Google " + doc.group(1), where, doc.group(2), url, google_doc(doc.group(2), doc.group(1)))]
    if host == "drive.google.com":
        folder = re.search(r"/folders/([\w-]{10,})", parts.path)
        if folder:
            import gdown
            files = gdown.download_folder(id=folder.group(1), quiet=True, skip_download=True, remaining_ok=True, use_cookies=False)
            if files is None:
                raise Unreadable("the folder isn't shared with anyone who has the link")
            found = [item(Path(f.path).name, f"{where}/{Path(f.path).parent}", f.id) for f in files]
            papers = [i for i in found if not i["video"]][:15]
            return [read_file(i) if i in papers else i for i in found]
        key = re.search(r"/d/([\w-]{10,})", parts.path) or re.search(r"[?&]id=([\w-]{10,})", url)
        if not key:
            raise Unreadable("I don't know this kind of Drive link")
        i = item(drive_name(key.group(1)), where, key.group(1))
        return [read_file(i)]
    if not url.startswith("https://"):
        raise Unreadable("only https links work")
    if host.endswith("dropbox.com"):  # dl=1 is Dropbox's own direct download
        url = re.sub(r"([?&])dl=0", r"\1dl=1", url) if "dl=" in url else url + ("&" if parts.query else "?") + "dl=1"
    name = urllib.parse.unquote(Path(parts.path).name)
    if Path(name).suffix.lower() in VIDEO_TYPES:
        return [item(name, where, url=url)]
    page = get(url, 2 << 20)
    text = to_text(page, name)
    if not text:  # a web page: keep its words
        text = re.sub(r"\s+", " ", re.sub(r"(?s)<(script|style).*?</\1>|<[^>]+>", " ", page.decode("utf-8", "replace")))
        if len(text.strip()) < 300 or re.search(r"enable javascript|javascript (?:is )?(?:required|disabled)|log ?in to continue", text[:2000], re.I):
            raise Unreadable("this kind of page only opens in a browser")
    return [item(name or host, where, url=url, text=text)]


def why_refused(page):
    """Google answers with a web page instead of the file. Say what it means."""
    text = re.sub(r"\s+", " ", re.sub(r"(?s)<(script|style).*?</\1>|<[^>]+>", " ", page))
    if re.search(r"too many users|quota|download limit|try .{0,20}again later", text, re.I):
        return "Google says too many people downloaded it today. Try again in about 24 hours"
    if re.search(r"sign in|need access|request access|permission", text, re.I):
        return "it is private. The campaign has to share it with anyone who has the link"
    if re.search(r"can.t (?:view or )?download|disabled|owner", text, re.I):
        return "its owner turned off downloading"
    return "Google wouldn't let me download it"


def drive_file(key):
    """Open a shared Drive file. confirm=t is what the 'too large to scan, download anyway' button sends."""
    url = f"https://drive.usercontent.google.com/download?id={key}&export=download&confirm=t"
    try:
        r = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": AGENT}), timeout=120)
    except urllib.error.HTTPError as e:
        raise Unreadable({404: "it no longer exists or is private", 403: "it is private, or its owner turned off downloading",
                          401: "it is private"}.get(e.code, f"Google answered with error {e.code}"))
    except urllib.error.URLError:
        raise Unreadable("no connection to Google Drive")
    if "text/html" in r.headers.get("Content-Type", ""):
        with r:
            raise Unreadable("it is private" if "accounts.google.com" in r.url else why_refused(r.read(1 << 20).decode("utf-8", "replace")))
    return r


def remote(i):
    """An address ffmpeg can jump around in, or "" if this server only sends whole files."""
    url = f"https://drive.usercontent.google.com/download?id={i['id']}&export=download&confirm=t" if i["id"] else i["url"]
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": AGENT, "Range": "bytes=0-99"}), timeout=60) as r:
            if "text/html" in r.headers.get("Content-Type", ""):
                raise Unreadable("it is private" if "accounts.google.com" in r.url else why_refused(r.read(1 << 20).decode("utf-8", "replace")))
            return url if r.status == 206 else ""
    except urllib.error.URLError:  # save() will say what is wrong
        return ""


def save(i, folder, tell=lambda done, size: None):
    """Download one video. `tell` hears about progress every half gigabyte."""
    folder.mkdir(exist_ok=True)
    for old in folder.iterdir():
        old.unlink()
    path = folder / ("source" + (Path(i["name"]).suffix.lower() or ".mp4"))
    source = drive_file(i["id"]) if i["id"] else urllib.request.urlopen(
        urllib.request.Request(i["url"], headers={"User-Agent": AGENT}), timeout=60)
    with source as r, open(path, "wb") as f:
        size = int(r.headers.get("Content-Length") or 0)
        room = shutil.disk_usage(folder).free - (2 << 30)
        if size > room:
            raise Unreadable(f"it is {size / 1e9:.0f} GB, and there is only room for {max(room, 0) / 1e9:.0f} GB")
        done = told = 0
        while chunk := r.read(4 << 20):
            done += len(chunk)
            if done - told > 5e8:
                told = done
                tell(done, size)
            if done > room:
                raise Unreadable("it is too big")
            f.write(chunk)
    if size and done < size:
        raise Unreadable("the download broke off partway")
    return path


def sort_items(items, answer):
    """Turn the AI's numbers into items, dropping anything that can't be what it says."""
    pick = lambda key: [items[n] for n in dict.fromkeys(answer[key]) if 0 <= n < len(items)]
    examples = [i for i in pick("examples") if i["video"]]
    footage = [i for i in pick("footage") if i["video"] and i not in examples]
    if not footage:
        footage = [i for i in items if i["video"] and i not in examples]
    # Every readable document counts as rules. The AI has no say: missing a rule can cost the payout.
    rules = [i for i in items if i["text"] and not i["video"]]
    return rules, footage, examples
