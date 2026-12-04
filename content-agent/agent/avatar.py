"""Step 3: HeyGen renders your avatar (trained on your footage) speaking each scene.

One HeyGen video per scene, so the editor knows exactly where each scene starts and ends and
can cut to B-roll or a screen recording in between.

Request shapes follow HeyGen's v2 video generation API; check them against HeyGen's current
docs before the first real run.
"""
from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

from .media import download, estimate_seconds, run_ffmpeg
from .models import Expression, Scene, VideoPlan, Visual
from .settings import Settings

API = "https://api.heygen.com"
UPLOAD = "https://upload.heygen.com"

# HeyGen voice "emotion" presets (used only when HeyGen speaks with its own cloned voice).
EMOTION = {
    Expression.neutral: "Broadcaster",
    Expression.calm: "Soothing",
    Expression.serious: "Serious",
    Expression.friendly: "Friendly",
    Expression.empathetic: "Soothing",
    Expression.excited: "Excited",
}


def needs_avatar(scene: Scene, settings: Settings) -> bool:
    """B-roll scenes only need your voice; skip paying for avatar video when audio comes from ElevenLabs."""
    return not (scene.visual == Visual.broll and settings.voice_provider == "elevenlabs")


def resolve_look(settings: Settings, name: str | None) -> dict:
    """Which HeyGen look to use: {"name", "id", "type"} where type is "avatar" or "talking_photo".

    Looks are listed under avatar.looks in config.yaml (find their IDs with `python -m agent looks`).
    Without a name, avatar.default_look is used, then HEYGEN_AVATAR_ID from .env.
    """
    looks = settings.raw.get("avatar", {}).get("looks", {}) or {}
    name = name or settings.raw.get("avatar", {}).get("default_look")
    if name:
        if name not in looks:
            raise RuntimeError(f"No look named '{name}' in config.yaml avatar.looks ({', '.join(looks) or 'none set'})")
        look = looks[name]
        return {"name": name, "id": look["id"], "type": look.get("type", "avatar")}
    return {"name": "default", "id": settings.env("HEYGEN_AVATAR_ID"),
            "type": settings.env("HEYGEN_AVATAR_TYPE", required=False) or "avatar"}


def character_for(look: dict) -> dict:
    if look["type"] == "talking_photo":
        return {"type": "talking_photo", "talking_photo_id": look["id"]}
    return {"type": "avatar", "avatar_id": look["id"], "avatar_style": "normal"}


def render_scenes(plan: VideoPlan, settings: Settings, out_dir: Path,
                  audio: list[Path] | None, look_name: str | None = None) -> list[Path | None]:
    """Returns one mp4 per scene (or None where no avatar is needed)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    w, h = _dimension(settings)
    look = None if settings.dry_run else resolve_look(settings, look_name)

    def one(i: int) -> Path | None:
        scene = plan.scenes[i]
        if not needs_avatar(scene, settings):
            return None
        dest = out_dir / f"scene_{i:02d}.mp4"
        if settings.dry_run:
            _dry_run_clip(scene, audio[i] if audio else None, dest, w, h)
            return dest
        video_id = _submit(scene, settings, audio[i] if audio else None, w, h,
                           title=f"{plan.title} #{i+1}", character=character_for(look))
        url = _wait(video_id, settings)
        return download(url, dest)

    with ThreadPoolExecutor(max_workers=4) as pool:
        return list(pool.map(one, range(len(plan.scenes))))


def _dimension(settings: Settings) -> tuple[int, int]:
    if settings.video.get("orientation", "vertical") == "horizontal":
        return 1920, 1080
    return 1080, 1920


def _headers(settings: Settings) -> dict:
    # If the key is stored as a network secret in the cloud environment, the proxy replaces this
    # placeholder with the real key; locally, put HEYGEN_API_KEY in .env.
    return {"X-Api-Key": settings.env("HEYGEN_API_KEY", required=False) or "set-by-network-secret"}


def list_looks_and_voices(settings: Settings) -> dict:
    """Your HeyGen avatars/looks and voices, straight from the API (for filling in config.yaml)."""
    out = {"looks": [], "voices": []}
    r = requests.get(f"{API}/v2/avatars", headers=_headers(settings), timeout=60)
    if r.status_code in (401, 403):
        raise RuntimeError("HeyGen refused the API key. Check the key in .env or the environment's network secrets.")
    r.raise_for_status()
    data = r.json().get("data", {})
    for a in data.get("avatars", []) or []:
        out["looks"].append({"name": a.get("avatar_name"), "id": a.get("avatar_id"), "type": "avatar"})
    for t in data.get("talking_photos", []) or []:
        out["looks"].append({"name": t.get("talking_photo_name"), "id": t.get("talking_photo_id"),
                             "type": "talking_photo"})
    r = requests.get(f"{API}/v2/voices", headers=_headers(settings), timeout=60)
    r.raise_for_status()
    for v in r.json().get("data", {}).get("voices", []) or []:
        out["voices"].append({"name": v.get("name"), "id": v.get("voice_id"), "language": v.get("language")})
    return out


def _submit(scene: Scene, settings: Settings, audio_path: Path | None, w: int, h: int, title: str,
            character: dict) -> str:
    if audio_path is not None:  # your ElevenLabs voice
        voice = {"type": "audio", "audio_asset_id": _upload_audio(audio_path, settings)}
    else:  # HeyGen's clone of your voice
        voice = {
            "type": "text",
            "input_text": scene.text,
            "voice_id": settings.env("HEYGEN_VOICE_ID"),
            "emotion": EMOTION[scene.expression],
        }
    body = {
        "title": title[:100],
        "caption": False,  # captions are added by our editor
        "dimension": {"width": w, "height": h},
        "video_inputs": [{"character": character, "voice": voice}],
    }
    bg = settings.video.get("avatar_background_color")
    if bg:
        body["video_inputs"][0]["background"] = {"type": "color", "value": bg}
    r = requests.post(f"{API}/v2/video/generate", headers=_headers(settings), json=body, timeout=60)
    r.raise_for_status()
    data = r.json()
    if data.get("error"):
        raise RuntimeError(f"HeyGen rejected the request: {data['error']}")
    return data["data"]["video_id"]


def _upload_audio(path: Path, settings: Settings) -> str:
    r = requests.post(
        f"{UPLOAD}/v1/asset",
        headers={**_headers(settings), "Content-Type": "audio/mpeg"},
        data=path.read_bytes(),
        timeout=120,
    )
    r.raise_for_status()
    return r.json()["data"]["id"]


def _wait(video_id: str, settings: Settings, timeout_s: int = 1800) -> str:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        r = requests.get(f"{API}/v1/video_status.get", params={"video_id": video_id},
                         headers=_headers(settings), timeout=30)
        r.raise_for_status()
        data = r.json()["data"]
        if data["status"] == "completed":
            return data["video_url"]
        if data["status"] == "failed":
            raise RuntimeError(f"HeyGen video {video_id} failed: {data.get('error')}")
        time.sleep(15)
    raise TimeoutError(f"HeyGen video {video_id} did not finish in {timeout_s // 60} minutes")


def _dry_run_clip(scene: Scene, audio: Path | None, dest: Path, w: int, h: int) -> None:
    """Stand-in for the avatar: a coloured card saying which expression would be used."""
    secs = estimate_seconds(scene.text)
    label = f"YOUR AVATAR - {scene.expression.value}".replace(":", "")
    audio_in = ["-i", str(audio)] if audio else ["-f", "lavfi", "-i", f"sine=frequency=330:duration={secs:.2f}"]
    run_ffmpeg([
        "-f", "lavfi", "-i", f"color=c=0x2d3a4a:s={w}x{h}:d={secs:.2f}:r=30",
        *audio_in,
        "-vf", f"drawtext=text='{label}':fontcolor=white:fontsize={w // 20}:x=(w-text_w)/2:y=(h-text_h)/2",
        "-af", "volume=0.05" if not audio else "anull",
        "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(dest),
    ])
