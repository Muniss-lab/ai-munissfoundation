"""B-roll: free stock video for scenes with visual=broll, from Pixabay (PIXABAY_API_KEY) or Pexels.

Your own B-roll also works: put clips in assets/broll/ and name the file after the search words
(e.g. assets/broll/library.mp4); a local file whose name matches a query word is used first.
"""
from __future__ import annotations

from pathlib import Path

import requests

from .media import download, run_ffmpeg
from .settings import Settings

VIDEO_EXT = {".mp4", ".mov", ".mkv", ".webm"}


def fetch_broll(query: str, settings: Settings, dest: Path, min_seconds: float) -> Path:
    local = _local_match(query, settings)
    if local:
        return local
    if settings.dry_run:
        label = f"B-ROLL - {query}".replace(":", "").replace("'", "")
        run_ffmpeg(["-f", "lavfi", "-i", f"color=c=0x5a3d2b:s=1280x720:d={min_seconds + 1:.2f}:r=30",
                    "-vf", f"drawtext=text='{label}':fontcolor=white:fontsize=48:x=(w-text_w)/2:y=(h-text_h)/2",
                    "-c:v", "libx264", "-crf", "14", "-pix_fmt", "yuv420p", str(dest)])
        return dest
    if settings.env("PIXABAY_API_KEY", required=False):
        return _pixabay(query, settings, dest, min_seconds)
    return _pexels(query, settings, dest, min_seconds)


def _local_match(query: str, settings: Settings) -> Path | None:
    folder = settings.assets_dir / "broll"
    if not folder.exists():
        return None
    words = {w.lower() for w in query.split()}
    for p in sorted(folder.iterdir()):
        if p.suffix.lower() in VIDEO_EXT and any(w in p.stem.lower() for w in words):
            return p
    return None


def _pexels(query: str, settings: Settings, dest: Path, min_seconds: float) -> Path:
    vertical = settings.video.get("orientation", "vertical") != "horizontal"
    r = requests.get(
        "https://api.pexels.com/videos/search",
        headers={"Authorization": settings.env("PEXELS_API_KEY", required=False) or "set-by-network-secret"},
        params={"query": query, "per_page": 10, "orientation": "portrait" if vertical else "landscape"},
        timeout=30,
    )
    r.raise_for_status()
    videos = r.json().get("videos", [])
    if not videos:
        raise RuntimeError(f"No Pexels B-roll found for '{query}'. Edit the plan's broll_query.")
    # Prefer clips long enough to cover the scene; then pick an HD (not 4K) file.
    videos.sort(key=lambda v: (v.get("duration", 0) < min_seconds, -v.get("duration", 0)))
    files = [f for f in videos[0]["video_files"] if f.get("file_type") == "video/mp4"]
    files.sort(key=lambda f: abs((f.get("height") or 0) - (1920 if vertical else 1080)))
    return download(files[0]["link"], dest)


def _pixabay(query: str, settings: Settings, dest: Path, min_seconds: float) -> Path:
    """Pixabay free video API. It has no orientation filter; the editor crops to fit the frame."""
    r = requests.get(
        "https://pixabay.com/api/videos/",
        params={"key": settings.env("PIXABAY_API_KEY"), "q": query[:100], "per_page": 20,
                "safesearch": "true"},
        timeout=30,
    )
    r.raise_for_status()
    hits = r.json().get("hits", [])
    if not hits and len(query.split()) > 2:
        # Long queries often match nothing; retry with the first two words.
        return _pixabay(" ".join(query.split()[:2]), settings, dest, min_seconds)
    if not hits:
        raise RuntimeError(f"No Pixabay B-roll found for '{query}'. Edit the plan's broll_query.")

    words = {w.lower() for w in query.split()}

    def score(item: tuple[int, dict]) -> tuple:
        rank, h = item  # Pixabay returns the most relevant clips first
        tag_words = {w for t in h.get("tags", "").lower().split(",") for w in t.split()}
        relevance = len(words & tag_words)  # how many search words the clip is actually tagged with
        return (-relevance, h.get("duration", 0) < min_seconds, rank)

    best = min(enumerate(hits), key=score)[1]["videos"]
    # Prefer the 1080p "large" file, then smaller ones (some clips have no large version).
    for size in ("large", "medium", "small"):
        url = (best.get(size) or {}).get("url")
        if url:
            return download(url, dest)
    raise RuntimeError(f"Pixabay returned no downloadable file for '{query}'.")
