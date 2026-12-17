"""Learning loop: pull each posted video's numbers and feed the winners back into new scripts.

`python -m agent stats` fetches views, likes, comments, shares and saves per platform through
Ayrshare's analytics API and stores them in each job. performance_summary() then tells the script
writer which hooks, angles and stories worked best on YOUR audience, and which flopped.

The analytics request/response shape follows Ayrshare's API; check it on the first real run.
Numbers are read defensively because each platform reports different fields.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import requests

from .settings import Settings

API = "https://api.ayrshare.com/api"
METRICS = ("views", "likes", "comments", "shares", "saves")
# Names platforms use for each metric (matched case-insensitively anywhere in the response).
ALIASES = {
    "views": {"views", "viewcount", "videoviews", "plays", "playcount", "impressioncount", "reach"},
    "likes": {"likes", "likecount", "reactions", "favoritecount"},
    "comments": {"comments", "commentcount", "commentscount", "replycount"},
    "shares": {"shares", "sharecount", "sharescount", "retweetcount", "reposts"},
    "saves": {"saves", "saved", "savecount", "bookmarks"},
}
# Shares and saves signal "worth spreading" far more than a passing view.
WEIGHTS = {"views": 1, "likes": 3, "comments": 8, "shares": 20, "saves": 15}


def score(metrics: dict) -> float:
    return sum(WEIGHTS[m] * float(metrics.get(m, 0) or 0) for m in METRICS)


def _post_id(publish_result: dict) -> str | None:
    if not isinstance(publish_result, dict):
        return None
    if publish_result.get("id"):
        return publish_result["id"]
    for p in publish_result.get("posts", []) or []:
        if isinstance(p, dict) and p.get("id"):
            return p["id"]
    return None


def _extract(obj, found: dict) -> None:
    """Walk a platform's analytics blob and add up recognised metric fields."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            key = k.lower().replace("_", "")
            for metric, names in ALIASES.items():
                if key in names and isinstance(v, (int, float)) and not isinstance(v, bool):
                    found[metric] = max(found.get(metric, 0), v)
            _extract(v, found)
    elif isinstance(obj, list):
        for item in obj:
            _extract(item, found)


def fetch_job_stats(state: dict, settings: Settings) -> dict | None:
    """Return {"platforms": {name: metrics}, "total": metrics, "score": n, "fetched_at": iso}."""
    if state.get("status") not in {"published", "scheduled"}:
        return None
    platforms = state.get("platforms") or settings.platforms
    if settings.dry_run:
        seed = int(hashlib.sha1(state["id"].encode()).hexdigest(), 16)
        per = {p: {m: (seed >> (i * 7 + j)) % (5000 if m == "views" else 200)
                   for j, m in enumerate(METRICS)} for i, p in enumerate(platforms)}
    else:
        post_id = _post_id(state.get("publish_result") or {})
        if not post_id:
            return None
        r = requests.post(f"{API}/analytics/post",
                          headers={"Authorization": f"Bearer {settings.env('AYRSHARE_API_KEY')}"},
                          json={"id": post_id, "platforms": platforms}, timeout=60)
        r.raise_for_status()
        data = r.json()
        per = {}
        for p in platforms:
            found: dict = {}
            _extract(data.get(p, {}), found)
            per[p] = {m: found.get(m, 0) for m in METRICS}
    total = {m: sum(v.get(m, 0) for v in per.values()) for m in METRICS}
    return {"platforms": per, "total": total, "score": score(total),
            "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}


def refresh_all(settings: Settings) -> list[dict]:
    """Fetch stats for every posted job; returns the leaderboard, best first."""
    for f in settings.jobs_dir.glob("*/job.json"):
        state = json.loads(f.read_text())
        stats = fetch_job_stats(state, settings)
        if stats:
            state["stats"] = stats
            f.write_text(json.dumps(state, indent=2, ensure_ascii=False))
    return leaderboard(settings)


def leaderboard(settings: Settings) -> list[dict]:
    rows = []
    for f in settings.jobs_dir.glob("*/job.json"):
        state = json.loads(f.read_text())
        if not state.get("stats"):
            continue
        plan = _read_plan(f.parent)
        rows.append({
            "id": state["id"], "pillar": state.get("pillar"),
            "angle": plan.get("angle"), "title": plan.get("title"), "hook": plan.get("hook"),
            "wow_moment": plan.get("wow_moment"), "story_source": plan.get("story_source"),
            "total": state["stats"]["total"], "score": state["stats"]["score"],
        })
    return sorted(rows, key=lambda r: r["score"], reverse=True)


def performance_summary(settings: Settings, top: int = 3, bottom: int = 2) -> str:
    rows = leaderboard(settings)
    if len(rows) < 3:
        return "(not enough posted videos with data yet - follow the rules above)"
    fmt = lambda r: (f"- [{r['pillar']} / {r['angle']}] \"{r['title']}\" | hook: \"{r['hook']}\" | "
                     f"wow: {r['wow_moment']} | " + ", ".join(f"{m} {r['total'][m]}" for m in METRICS))
    best = "\n".join(fmt(r) for r in rows[:top])
    worst = "\n".join(fmt(r) for r in rows[-bottom:]) if len(rows) > top else "(none yet)"
    return f"Best performers:\n{best}\n\nWeakest performers:\n{worst}"


def _read_plan(job_dir: Path) -> dict:
    try:
        return json.loads((job_dir / "plan.json").read_text())
    except FileNotFoundError:
        return {}
