"""Upload a finished clip to the owner's YouTube channel. Always private unless told otherwise."""
import json
import os
import urllib.error
import urllib.parse
import urllib.request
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


def details(clip, privacy):
    clean = lambda t: t.replace("<", "").replace(">", "").strip()  # YouTube refuses these two characters
    return {"snippet": {"title": clean(clip["title"])[:100], "categoryId": "24",
                        "description": clean(clip["description"]).encode()[:4900].decode("utf-8", "ignore")},
            "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False},
            "paidProductPlacementDetails": {"hasPaidProductPlacement": bool(clip["paid"])}}


def upload(video, clip, privacy="private"):
    """Returns the new video's id and the privacy YouTube actually gave it."""
    data = Path(video).read_bytes()
    head = {"Authorization": "Bearer " + access_token()}
    where = send(urllib.request.Request(UPLOAD, json.dumps(details(clip, privacy)).encode(), {
        **head, "Content-Type": "application/json; charset=UTF-8", "X-Upload-Content-Type": "video/mp4",
        "X-Upload-Content-Length": str(len(data))}), 60)[0]["Location"]
    reply = json.loads(send(urllib.request.Request(where, data, {**head, "Content-Type": "video/mp4"}, method="PUT"))[1])
    return reply["id"], reply["status"]["privacyStatus"]
