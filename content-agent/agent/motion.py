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


def glow_title_png(text: str, out: Path, settings: Settings, W: int = 1080, colour: str | None = None) -> Path:
    """A neon-style title (big uppercase text with a soft coloured glow) as a transparent PNG."""
    from PIL import Image, ImageDraw, ImageFilter, ImageFont

    colour = colour or "#" + effects.brand(settings)["gold"][2:]
    text = text.upper()
    size = int(min(W * 0.16, W * 0.88 / max(1, len(text) * 0.62)))
    font = ImageFont.truetype(effects.BADGE_FONT, size)
    box = ImageDraw.Draw(Image.new("L", (1, 1))).textbbox((0, 0), text, font=font)
    pad = size // 2
    w, h = box[2] - box[0] + 2 * pad, box[3] - box[1] + 2 * pad
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(glow).text((pad - box[0], pad - box[1]), text, font=font, fill=colour)
    glow = glow.filter(ImageFilter.GaussianBlur(size // 6))
    img = Image.alpha_composite(img, glow)
    img = Image.alpha_composite(img, glow)  # stronger glow
    ImageDraw.Draw(img).text((pad - box[0], pad - box[1]), text, font=font, fill="#FFF6D6",
                             stroke_width=max(1, size // 40), stroke_fill=colour)
    img.save(out)
    return out


def image_scene(image: Path, secs: float, out: Path, settings: Settings, move: str = "in",
                title: str | None = None, W: int = 1080, H: int = 1920) -> Path:
    """Documentary-style shot from a still image: slow zoom or pan (Ken Burns), warm film grade,
    grain and vignette, and an optional glowing title that fades and grows in. Used like B-roll."""
    frames = max(1, int(secs * 30))
    # Work at 2x size so the slow move is smooth (no jitter), then scale down.
    z = {"in": "1+0.12*on/{n}", "out": "1.12-0.12*on/{n}"}.get(move, "1.10").format(n=frames)
    x = {"left": "(iw-iw/zoom)*(1-on/{n})", "right": "(iw-iw/zoom)*on/{n}"}.get(move, "(iw-iw/zoom)/2").format(n=frames)
    graph = (
        f"[0:v]scale={W * 2}:{H * 2}:force_original_aspect_ratio=increase:flags=lanczos,crop={W * 2}:{H * 2},"
        f"unsharp=5:5:0.6,zoompan=z='{z}':x='{x}':y='(ih-ih/zoom)/2':d={frames}:s={W}x{H}:fps=30,"
        "eq=contrast=1.08:saturation=1.08:gamma=0.97,colorbalance=rs=0.04:gs=0.01:bs=-0.04:rh=0.03:bh=-0.03,"
        "noise=alls=7:allf=t,vignette=PI/4.5,setsar=1"
    )
    inputs = ["-loop", "1", "-i", str(image)]
    if title:
        png = glow_title_png(title, out.with_suffix(".title.png"), settings, W)
        inputs += ["-loop", "1", "-i", str(png)]
        grow = "(0.85+0.15*min(1,t/0.5))"
        graph += (f"[bg];[1:v]format=rgba,scale=w='trunc(iw*{grow}/2)*2':h=-2:eval=frame,"
                  f"fade=t=in:st=0.15:d=0.4:alpha=1[t];[bg][t]overlay=x=(W-w)/2:y=H*0.53-h/2:eval=frame[v]")
    else:
        graph += "[v]"
    subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", graph, "-map", "[v]",
                    "-t", f"{secs:.2f}", "-r", "30", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(out)], check=True)
    return out
