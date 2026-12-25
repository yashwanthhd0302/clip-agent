"""Upload a finished clip to the owner's YouTube channel, always as private.
With a time, YouTube itself makes it public then."""
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import timezone
from pathlib import Path

UPLOAD = ("https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&notifySubscribers=false"
          "&part=snippet,status,paidProductPlacementDetails")


class UploadFailed(Exception):
    pass


def send(request, timeout=600):
    try:
        with urllib.request.urlopen(request, timeout=timeout) as r:
            return r.headers, r.read()
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read())
        except ValueError:
            body = {}
        problem = body.get("error", {})
        if problem == "invalid_grant":
            raise UploadFailed("your YouTube sign-in has expired. Run youtube_signin.py again and update YOUTUBE_REFRESH_TOKEN")
        why = problem.get("message", "") if isinstance(problem, dict) else body.get("error_description", problem)
        raise UploadFailed(f"YouTube said {e.code}: {why[:300]}")
    except urllib.error.URLError:
        raise UploadFailed("no connection to YouTube")


def access_token():
    body = urllib.parse.urlencode({
        "client_id": os.environ["YOUTUBE_CLIENT_ID"].strip(), "client_secret": os.environ["YOUTUBE_CLIENT_SECRET"].strip(),
        "refresh_token": os.environ["YOUTUBE_REFRESH_TOKEN"].strip(), "grant_type": "refresh_token"}).encode()
    return json.loads(send(urllib.request.Request("https://oauth2.googleapis.com/token", body), 30)[1])["access_token"]


def details(clip, publish_at=None):
    clean = lambda t: t.replace("<", "").replace(">", "").strip()  # YouTube refuses these two characters
    return {"snippet": {"title": clean(clip["title"])[:100], "categoryId": "24",
                        "description": clean(clip["description"]).encode()[:4900].decode("utf-8", "ignore")},
            "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": False,
                       **({"publishAt": publish_at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")} if publish_at else {})},
            "paidProductPlacementDetails": {"hasPaidProductPlacement": bool(clip["paid"])}}


def is_public(key):
    """Whether a stranger can see the video. None if YouTube couldn't be asked."""
    link = urllib.parse.quote(f"https://www.youtube.com/watch?v={key}", safe="")
    try:
        with urllib.request.urlopen(f"https://www.youtube.com/oembed?url={link}&format=json", timeout=30):
            return True
    except urllib.error.HTTPError as e:
        return False if e.code in (400, 401, 403, 404) else None
    except urllib.error.URLError:
        return None


def upload(video, clip, publish_at=None):
    """Returns the new video's id, and whether YouTube accepted the publishing time."""
    data = Path(video).read_bytes()
    head = {"Authorization": "Bearer " + access_token()}
    where = send(urllib.request.Request(UPLOAD, json.dumps(details(clip, publish_at)).encode(), {
        **head, "Content-Type": "application/json; charset=UTF-8", "X-Upload-Content-Type": "video/mp4",
        "X-Upload-Content-Length": str(len(data))}), 60)[0]["Location"]
    reply = json.loads(send(urllib.request.Request(where, data, {**head, "Content-Type": "video/mp4"}, method="PUT"))[1])
    return reply["id"], bool(reply.get("status", {}).get("publishAt"))
