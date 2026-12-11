"""Step 5: post (or schedule) the approved video through Ayrshare.

Ayrshare is one API in front of YouTube, Instagram, Facebook, LinkedIn, TikTok and X: you link your
social accounts once in the Ayrshare dashboard and this agent never sees those passwords.

Request shapes follow Ayrshare's API; check them against Ayrshare's current docs before the first
real post.
"""
from __future__ import annotations

import json
from pathlib import Path

import requests

from .models import VideoPlan
from .settings import Settings

API = "https://api.ayrshare.com/api"


def publish(plan: VideoPlan, video: Path, settings: Settings, work: Path,
            platforms: list[str] | None = None, schedule_iso: str | None = None) -> dict:
    platforms = platforms or settings.platforms
    if not platforms:
        raise RuntimeError("No platforms set. Add them under publishing.platforms in config.yaml.")

    text = plan.caption.strip() + "\n\n" + " ".join(plan.hashtags)
    credit = settings.video.get("music_credit") if settings.video.get("music") else None
    if credit:
        text += "\n\n" + credit
    payload: dict = {
        "post": text,
        "platforms": platforms,
        "isVideo": True,
        "youTubeOptions": {
            "title": plan.title[:100],
            "visibility": settings.raw.get("publishing", {}).get("youtube_visibility", "public"),
            "shorts": settings.video.get("orientation", "vertical") != "horizontal",
        },
    }
    if schedule_iso:
        payload["scheduleDate"] = schedule_iso

    if settings.dry_run:
        payload["mediaUrls"] = [f"(dry run) {video.name}"]
        (work / "publish_request.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False))
        return {"status": "dry_run", "would_post_to": platforms, "request": str(work / "publish_request.json")}

    headers = {"Authorization": f"Bearer {settings.env('AYRSHARE_API_KEY')}"}
    payload["mediaUrls"] = [_upload(video, headers)]
    r = requests.post(f"{API}/post", headers=headers, json=payload, timeout=300)
    result = r.json()
    (work / "publish_result.json").write_text(json.dumps(result, indent=2))
    if r.status_code >= 400 or result.get("status") == "error":
        raise RuntimeError(f"Ayrshare could not post: {json.dumps(result)[:1500]}")
    return result


def _upload(video: Path, headers: dict) -> str:
    """Get a signed upload URL from Ayrshare, upload the file, return its public URL."""
    r = requests.get(f"{API}/media/uploadUrl", headers=headers,
                     params={"fileName": video.name, "contentType": "mp4"}, timeout=60)
    r.raise_for_status()
    info = r.json()
    with open(video, "rb") as f:
        put = requests.put(info["uploadUrl"], data=f, headers={"Content-Type": "video/mp4"}, timeout=1800)
    put.raise_for_status()
    return info["accessUrl"]
