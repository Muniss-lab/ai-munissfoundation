"""Upload a Short straight to YouTube with the Data API (no scheduler limits).

Reads YT_CLIENT_ID, YT_CLIENT_SECRET and YT_REFRESH_TOKEN from the environment.
Usage: python -m agent.youtube_upload VIDEO.mp4 meta.json
meta.json: {"title": ..., "description": ..., "tags": [...], "privacy": "public",
            "pinned_comment": "...optional...", "thumbnail": "...optional .jpg/.png path..."}
Prints the video id. Videos from an unaudited API project stay private until
Google approves the project.
"""
import json, os, sys, urllib.parse, urllib.request

TOKEN_URL = "https://oauth2.googleapis.com/token"
UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status"


def access_token() -> str:
    body = urllib.parse.urlencode({
        "client_id": os.environ["YT_CLIENT_ID"],
        "client_secret": os.environ["YT_CLIENT_SECRET"],
        "refresh_token": os.environ["YT_REFRESH_TOKEN"],
        "grant_type": "refresh_token"}).encode()
    with urllib.request.urlopen(urllib.request.Request(TOKEN_URL, data=body)) as r:
        return json.load(r)["access_token"]


def upload(video: str, meta: dict) -> str:
    tok = access_token()
    size = os.path.getsize(video)
    body = {"snippet": {"title": meta["title"][:100], "description": meta.get("description", ""),
                        "tags": meta.get("tags", []), "categoryId": meta.get("categoryId", "27")},
            "status": {"privacyStatus": meta.get("privacy", "public"), "selfDeclaredMadeForKids": False,
                       "containsSyntheticMedia": bool(meta.get("synthetic", True))}}
    req = urllib.request.Request(UPLOAD_URL, data=json.dumps(body).encode(), method="POST", headers={
        "Authorization": f"Bearer {tok}", "Content-Type": "application/json; charset=UTF-8",
        "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(size)})
    with urllib.request.urlopen(req) as r:
        loc = r.headers["Location"]
    with open(video, "rb") as f:
        put = urllib.request.Request(loc, data=f.read(), method="PUT", headers={
            "Authorization": f"Bearer {tok}", "Content-Type": "video/mp4"})
    with urllib.request.urlopen(put) as r:
        vid = json.load(r)["id"]
    if meta.get("thumbnail"):  # JPG/PNG under 2 MB; needs a verified channel
        with open(meta["thumbnail"], "rb") as f:
            treq = urllib.request.Request(
                f"https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={vid}", data=f.read(),
                method="POST", headers={"Authorization": f"Bearer {tok}",
                                        "Content-Type": "image/png" if meta["thumbnail"].endswith(".png") else "image/jpeg"})
        try:
            urllib.request.urlopen(treq).read()
        except Exception as e:
            print("thumbnail failed:", e, file=sys.stderr)
    if meta.get("pinned_comment"):
        c = {"snippet": {"videoId": vid, "topLevelComment": {"snippet": {"textOriginal": meta["pinned_comment"]}}}}
        creq = urllib.request.Request("https://www.googleapis.com/youtube/v3/commentThreads?part=snippet",
                                      data=json.dumps(c).encode(), method="POST",
                                      headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json"})
        try:
            urllib.request.urlopen(creq).read()
        except Exception as e:  # comment is optional; the API cannot pin, the owner pins in the app
            print("comment failed:", e, file=sys.stderr)
    return vid


if __name__ == "__main__":
    print(upload(sys.argv[1], json.load(open(sys.argv[2]))))
