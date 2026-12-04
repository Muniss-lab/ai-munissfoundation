"""Generated "AI screens": animated, unbranded app screens rendered to MP4 for screen scenes.

Types (spec JSON "type"):
  chat     - an AI assistant chatting with a lead     {"messages": [{"from": "lead"|"ai", "text": ...}]}
  calendar - a meeting being booked by the AI         {"day": "Tue", "hour": "11:00", "with": ..., "title": ...}
  report   - an AI daily report, numbers counting up  {"kpis": [{"label", "value"}], "lines": [...]}

The result lands in assets/screen/<name>.mp4, where scripts can use it like any screen recording.
Every generated screen is marked "ILLUSTRATIVE DEMO". Requires Node.js and Playwright
(`cd screens && npm install && npx playwright install chromium`).
"""
from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from .settings import ROOT, Settings

RENDERER = ROOT / "screens" / "render.mjs"


def generate(spec: dict, name: str, settings: Settings) -> Path:
    if not shutil.which("node"):
        raise RuntimeError("Node.js is needed to generate AI screens (https://nodejs.org).")
    out = settings.assets_dir / "screen" / (name if name.endswith(".mp4") else f"{name}.mp4")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(spec, f, ensure_ascii=False)
    proc = subprocess.run(["node", str(RENDERER), f.name, str(out)], capture_output=True, text=True,
                          cwd=RENDERER.parent)
    Path(f.name).unlink(missing_ok=True)
    if proc.returncode != 0:
        raise RuntimeError(f"Screen generation failed: {proc.stderr.strip()[-1500:]}")
    return out
