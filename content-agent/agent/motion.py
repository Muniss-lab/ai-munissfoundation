"""Motion graphics in the explainer style: big keyword overlays, items that pop in above your head,
and full-screen "ring" scenes (a glowing gold circle with a number or word inside).

Overlays are dicts placed on the final timeline (seconds):
  {"start": 6.1, "end": 7.9, "text": "expensive job", "style": "emphasis"}   big gold italic word
  {"start": 9.5, "end": 12.0, "text": "₹5 Cr", "style": "top", "slot": 0, "slots": 2}
                                                       item above the head, slot 0 of 2 (left/right)
"""
from __future__ import annotations

import subprocess
from pathlib import Path

from . import effects
from .settings import Settings

EMPHASIS_FONT = "/usr/share/fonts/truetype/freefont/FreeSerifBoldItalic.ttf"


def overlay_filters(overlays: list[dict], settings: Settings, W: int, H: int, work: Path) -> str:
    """drawtext filters (comma-prefixed) for all overlays; each fades in and rises a little."""
    brand = effects.brand(settings)
    out = ""
    for k, o in enumerate(overlays):
        f = work / f"overlay_{k:02d}.txt"
        f.write_text(o["text"])
        s, e = float(o["start"]), float(o["end"])
        fade = f"alpha='min(1,(t-{s})/0.25)*min(1,({e}-t)/0.2)'"
        rise = f"30*max(0,1-(t-{s})/0.3)"
        common = f":textfile={f.resolve()}:expansion=none:enable='between(t,{s},{e})':{fade}"
        if o.get("style") == "emphasis":
            size = int(min(W * 0.17, W * 0.9 / max(1, len(o["text"]) * 0.42)))
            out += (f",drawtext=fontfile={EMPHASIS_FONT}{common}:fontsize={size}:fontcolor={brand['gold']}"
                    f":shadowcolor=black@0.6:shadowx=0:shadowy={size // 18}"
                    f":x=(w-text_w)/2:y='h*0.79+{rise}'")
        else:  # "top": item above the head, spread across slots
            n, slot = int(o.get("slots", 1)), int(o.get("slot", 0))
            size = int(W * 0.085)
            cx = f"w*{(slot + 0.5) / n:.4f}"
            out += (f",drawtext=fontfile={effects.TITLE_FONT}{common}:fontsize={size}:fontcolor={brand['gold']}"
                    f":borderw={max(2, size // 20)}:bordercolor={brand['dark']}"
                    f":x={cx}-text_w/2:y='h*0.13+{rise}'")
    return out


def ring_scene(text: str, label: str, secs: float, out: Path, settings: Settings,
               W: int = 1080, H: int = 1920) -> Path:
    """Full-screen black scene: a small label at the top, a glowing gold ring that scales in, and big
    text inside it. Used like B-roll (your voice continues underneath)."""
    from PIL import Image, ImageDraw, ImageFilter

    gold = "#" + effects.brand(settings)["gold"][2:]
    size = int(W * 0.74)
    ring = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(ring)
    pad, width = size // 14, max(6, size // 90)
    d.ellipse([pad, pad, size - pad, size - pad], outline=gold, width=width)
    glow = ring.filter(ImageFilter.GaussianBlur(size // 40))
    img = Image.alpha_composite(Image.alpha_composite(glow, glow), ring)
    png = out.with_suffix(".ring.png")
    img.save(png)

    txt, lab = out.with_suffix(".text.txt"), out.with_suffix(".label.txt")
    txt.write_text(text)
    lab.write_text(label)
    ts = int(min(W * 0.2, size * 0.8 / max(1, len(text) * 0.55)))
    ease = "(1-pow(1-min(1,t/0.45),3))"  # ease-out over 0.45 s
    graph = (
        f"[1:v]format=rgba,scale=w='trunc({size}*(0.6+0.4*{ease})/2)*2':h=-2:eval=frame[r];"
        f"[0:v][r]overlay=x=(W-w)/2:y=(H-h)/2:eval=frame,"
        f"drawtext=fontfile={effects.TITLE_FONT}:textfile={txt.resolve()}:expansion=none:fontsize={ts}"
        f":fontcolor=white:x=(w-text_w)/2:y=(h-text_h)/2:alpha='min(1,max(0,(t-0.3)/0.3))',"
        f"drawtext=fontfile={effects.TITLE_FONT}:textfile={lab.resolve()}:expansion=none:fontsize={int(W * 0.045)}"
        f":fontcolor=white:x=(w-text_w)/2:y=h*0.17:alpha='min(1,t/0.3)'[v]"
    )
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=black:s={W}x{H}:d={secs:.2f}:r=30",
                    "-loop", "1", "-i", str(png), "-filter_complex", graph, "-map", "[v]", "-t", f"{secs:.2f}",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(out)], check=True)
    return out
