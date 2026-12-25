"""Works out what each link from a campaign is: rules, footage, or something to ignore.

Plain code opens the links and lists the files. The AI only sorts that list, and code
checks its answer: footage must be a video, and rules must have readable text.
"""
import html
import io
import re
import shutil
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

VIDEO_TYPES = {".mp4", ".mov", ".mkv", ".webm", ".m4v", ".ogv", ".avi", ".mxf", ".mts", ".m2ts", ".wmv", ".mpg", ".mpeg", ".3gp"}
IMAGE_TYPES = {".png", ".webp", ".jpg", ".jpeg"}
TRANSCRIPT = re.compile(r"transcript|subtitle|captions?\b|\.(?:srt|vtt)$", re.I)
TEXT_TYPES = {".txt", ".md", ".pdf", ".docx", ".csv", ""}  # no ending: usually a Google Doc
YOUTUBE = re.compile(r"https?://(?:(?:www|m)\.)?(?:youtube\.com|youtu\.be)/")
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


def item(name, where, key="", url="", text="", mime="", folder=()):
    """One file. `folder` is its place, as (link number, folder, subfolder...). Names often have no ending like .mp4,
    so Google's own file type decides when there is one."""
    kind = Path(name).suffix.lower()
    video = mime.startswith("video/") or kind in VIDEO_TYPES
    image = mime.startswith("image/") or kind in IMAGE_TYPES
    paper = bool(text) or mime in ("application/vnd.google-apps.document", "application/pdf", "text/plain") or (
        not video and not image and (kind in TEXT_TYPES if not mime else kind in TEXT_TYPES - {""}))
    return {"name": name, "where": where, "id": key, "url": url, "text": text.strip(), "mime": mime, "folder": tuple(folder),
            "video": video, "image": image, "document": paper and not video and not TRANSCRIPT.search(name)}


def read_file(i):
    """The text of a small document. Raises Unreadable, because an unread rule must never go unnoticed."""
    if i["text"] or not i["document"]:
        return i["text"]
    try:
        if i["mime"] == "application/vnd.google-apps.document" or not (i["mime"] or Path(i["name"]).suffix):
            i["text"] = google_doc(i["id"]).strip()
        else:
            with drive_file(i["id"]) as r:
                i["text"] = to_text(r.read(20 << 20), i["name"]).strip()
    except Unreadable:
        raise
    except Exception:
        raise Unreadable("I couldn't read it")
    return i["text"]


def openable(url):
    """Links in documents worth following: places that hand out files. Never an ordinary website."""
    parts = urllib.parse.urlparse(url)
    host = (parts.hostname or "").lower()
    return parts.scheme == "https" and (host in ("drive.google.com", "docs.google.com") or host.endswith("dropbox.com")
                                        or Path(parts.path).suffix.lower() in VIDEO_TYPES)


def links_in(i):
    """Addresses in a document, also those hidden behind words in a Google Doc."""
    found = re.findall(r"https://[^\s<>\"')\]]+", i["text"])
    if i["mime"] == "application/vnd.google-apps.document" or i["name"] == "Google document":
        try:
            page = get(f"https://docs.google.com/document/d/{i['id']}/export?format=html").decode("utf-8", "replace")
        except Unreadable:
            page = ""
        for link in re.findall(r'href="(https?://[^"]+)"', page):
            link = html.unescape(link)
            inner = urllib.parse.parse_qs(urllib.parse.urlparse(link).query).get("q") if "google.com/url?" in link else None
            found.append(inner[0] if inner else link)
    return list(dict.fromkeys(u.rstrip(".,") for u in found))


def list_folder(key):
    """Every file in a shared Drive folder and its subfolders, as (id, name, file type, path)."""
    from gdown.download import _get_session
    from gdown.download_folder import _download_and_parse_google_drive_link
    session = _get_session(proxy=None, use_cookies=False, user_agent=AGENT)
    session = session[0] if isinstance(session, tuple) else session
    ok, top = _download_and_parse_google_drive_link(session, "https://drive.google.com/drive/folders/" + key, quiet=True, remaining_ok=True)
    if not ok or top is None:
        raise Unreadable("the folder isn't shared with anyone who has the link")
    found = []

    def walk(folder, path):
        for f in folder.children:
            if f.is_folder():
                walk(f, path + (f.name,))
            else:
                found.append((f.id, f.name, f.type or "", path))
    walk(top, ())
    return found


def belongs(i, f):
    """Whether a file is about this video: from another link, or in the video's folder or one above it."""
    return i["folder"][:1] != f["folder"][:1] or i["folder"] == f["folder"][:len(i["folder"])]


def open_link(url, note="", number=0):
    """All files behind one link. `note` is the words next to the link in the message."""
    parts = urllib.parse.urlparse(url)
    host = (parts.hostname or "").lower()
    where = note or host
    doc = re.search(r"/(document|spreadsheets|presentation)/(?:u/\d/)?d/([\w-]{20,})", parts.path)
    if host == "docs.google.com" and doc:
        return [item("Google " + doc.group(1), where, doc.group(2), url, google_doc(doc.group(2), doc.group(1)), folder=(number,))]
    if host == "drive.google.com":
        folder = re.search(r"/folders/([\w-]{10,})", parts.path)
        if folder:
            return [item(name, "/".join((where, *path)), i, mime=mime, folder=(number, *path))
                    for i, name, mime, path in list_folder(folder.group(1))]
        key = re.search(r"/d/([\w-]{10,})", parts.path) or re.search(r"[?&]id=([\w-]{10,})", url)
        if not key:
            raise Unreadable("I don't know this kind of Drive link")
        return [item(drive_name(key.group(1)), where, key.group(1), folder=(number,))]
    if not url.startswith("https://"):
        raise Unreadable("only https links work")
    if host.endswith("dropbox.com"):  # dl=1 is Dropbox's own direct download
        url = re.sub(r"([?&])dl=0", r"\1dl=1", url) if "dl=" in url else url + ("&" if parts.query else "?") + "dl=1"
    name = urllib.parse.unquote(Path(parts.path).name)
    if Path(name).suffix.lower() in VIDEO_TYPES:
        return [item(name, where, url=url, folder=(number,))]
    page = get(url, 2 << 20)
    text = to_text(page, name)
    if not text:  # a web page: keep its words
        text = re.sub(r"\s+", " ", re.sub(r"(?s)<(script|style).*?</\1>|<[^>]+>", " ", page.decode("utf-8", "replace")))
        if len(text.strip()) < 300 or re.search(r"enable javascript|javascript (?:is )?(?:required|disabled)|log ?in to continue", text[:2000], re.I):
            raise Unreadable("this kind of page only opens in a browser")
    return [item(name or host, where, url=url, text=text, folder=(number,))]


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
    path = folder / ("source" + (Path(i["name"]).suffix.lower() if Path(i["name"]).suffix.lower() in VIDEO_TYPES else ".mp4"))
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
    """Turn the AI's numbers into videos, dropping anything that isn't one."""
    pick = lambda key: [items[n] for n in dict.fromkeys(answer[key]) if 0 <= n < len(items) and items[n]["video"]]
    examples = pick("examples")
    footage = [i for i in pick("footage") if i not in examples]
    return footage or [i for i in items if i["video"] and i not in examples], examples
