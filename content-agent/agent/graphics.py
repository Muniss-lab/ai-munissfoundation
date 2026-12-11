"""Animated motion graphics laid over the video ("stickers"), in the brand colours.

Each graphic is a dict on the final timeline:
  {"start": 3.2, "end": 5.0, "kind": "emoji", "text": "🏖️", "x": 0.8, "y": 0.3, "anim": "pop"}

kinds
  emoji        a big emoji icon                       text = the emoji
  pill         rounded label (emerald, gold edge)     text; "style": "gold" | "red" | "white" swaps colours
  stamp        tilted rubber stamp with a border      text; "style": "red" (default) | "green"
  counter      number that rolls up                   "from", "to", "prefix", "suffix", "decimals"
  circle       a gold ring that draws itself on       "w", "h" in frame fractions
  arrow        a curved gold arrow that draws on      "flip": true points the other way
  burst        starburst sticker with text            text
  lower_third  name strip that slides in              text = "Name|Title"
  checklist    ticks appearing one by one             text = "Line 1|Line 2|Line 3"
anim (entrances; all leave with a quick fade)
  pop          grows from small, overshoots, settles   (default)
  left/right   slides in from that side
  drop         falls in from above with a bounce
  spin         spins in while growing
x, y are the centre as fractions of the frame. "size" scales the graphic (1 = default).
Every graphic floats gently while it is on screen, so nothing sits dead still.
"""
from __future__ import annotations

import math
from pathlib import Path

from . import effects
from .settings import Settings

EMOJI_FONT = "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf"
SOUND = {"emoji": "pop", "pill": "pop", "stamp": "hit", "counter": "countup", "circle": "zip",
         "arrow": "swoosh", "burst": "pop", "lower_third": "whoosh", "checklist": "tick"}
FPS = 30


def _rgb(settings: Settings, name: str) -> tuple[int, int, int]:
    c = effects.brand(settings)[name][2:]
    return tuple(int(c[k:k + 2], 16) for k in (0, 2, 4))


def _font(size: int, black: bool = True):
    from PIL import ImageFont

    return ImageFont.truetype(effects.BADGE_FONT if black else effects.TITLE_FONT, size)


def _shadow(img, radius: int = 10, alpha: int = 110):
    """Soft drop shadow under an RGBA image (returns a new, slightly larger image)."""
    from PIL import Image, ImageFilter

    pad = radius * 3
    out = Image.new("RGBA", (img.width + 2 * pad, img.height + 2 * pad), (0, 0, 0, 0))
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    sh.putalpha(img.getchannel("A").point(lambda a: a * alpha // 255))
    out.alpha_composite(sh.filter(ImageFilter.GaussianBlur(radius)), (pad, pad + radius // 2))
    out.alpha_composite(img, (pad, pad))
    return out


def emoji_png(char: str, px: int):
    from PIL import Image, ImageDraw, ImageFont

    font = ImageFont.truetype(EMOJI_FONT, 109)
    img = Image.new("RGBA", (160, 160), (0, 0, 0, 0))
    ImageDraw.Draw(img).text((80, 80), char, font=font, embedded_color=True, anchor="mm")
    img = img.crop(img.getbbox() or (0, 0, 160, 160)).resize((px, px), Image.LANCZOS)
    return _shadow(img, max(4, px // 14))


def pill_png(text: str, px: int, settings: Settings, style: str = ""):
    from PIL import Image, ImageDraw

    fill, edge, ink = {"gold": ("gold", "white", "dark"), "red": ("red", "gold", "white"),
                       "white": ("white", "emerald", "dark")}.get(style, ("emerald", "gold", "white"))
    fill, edge, ink = _rgb(settings, fill), _rgb(settings, edge), _rgb(settings, ink)
    font = _font(px)
    box = font.getbbox(text)
    tw, th = box[2] - box[0], box[3] - box[1]
    w, h = tw + px * 2, int(th + px * 1.1)
    img = Image.new("RGBA", (w + 8, h + 8), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, w + 7, h + 7], radius=(h + 8) // 2, fill=edge + (255,))
    d.rounded_rectangle([4, 4, w + 3, h + 3], radius=h // 2, fill=fill + (255,))
    d.text(((w + 8) / 2, (h + 8) / 2), text, font=font, fill=ink + (255,), anchor="mm")
    return _shadow(img)


def stamp_png(text: str, px: int, settings: Settings, style: str = "red"):
    from PIL import Image, ImageDraw

    col = _rgb(settings, "red" if style != "green" else "emerald")
    font = _font(px)
    box = font.getbbox(text)
    w, h = box[2] - box[0] + px, box[3] - box[1] + int(px * 0.9)
    img = Image.new("RGBA", (w + 20, h + 20), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([4, 4, w + 15, h + 15], radius=px // 4, outline=col + (255,), width=max(5, px // 9))
    d.text(((w + 20) / 2, (h + 20) / 2), text, font=font, fill=col + (255,), anchor="mm")
    return img.rotate(-8, expand=True, resample=Image.BICUBIC)


def burst_png(text: str, px: int, settings: Settings):
    from PIL import Image, ImageDraw

    r = px
    img = Image.new("RGBA", (2 * r + 20, 2 * r + 20), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = r + 10
    pts = [(c + (r if k % 2 == 0 else r * 0.74) * math.cos(math.pi * k / 12),
            c + (r if k % 2 == 0 else r * 0.74) * math.sin(math.pi * k / 12)) for k in range(24)]
    d.polygon(pts, fill=_rgb(settings, "gold") + (255,), outline=_rgb(settings, "white") + (255,))
    size = int(r * 1.3 / max(1, len(text) * 0.6))
    d.text((c, c), text, font=_font(min(size, int(r * 0.6))), fill=_rgb(settings, "dark") + (255,), anchor="mm")
    return _shadow(img.rotate(10, resample=Image.BICUBIC))


def lower_third_png(text: str, W: int, settings: Settings):
    from PIL import Image, ImageDraw

    name, _, title = text.partition("|")
    w, h = int(W * 0.8), int(W * 0.16)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 14, h], fill=_rgb(settings, "gold") + (255,))
    d.rectangle([14, 0, w, int(h * 0.58)], fill=_rgb(settings, "emerald") + (240,))
    d.rectangle([14, int(h * 0.58), int(w * 0.82), h], fill=_rgb(settings, "white") + (245,))
    d.text((40, int(h * 0.29)), name, font=_font(int(h * 0.3)), fill=(255, 255, 255, 255), anchor="lm")
    d.text((40, int(h * 0.79)), title, font=_font(int(h * 0.19), black=False),
           fill=_rgb(settings, "dark") + (255,), anchor="lm")
    return _shadow(img)


# ---- graphics that animate inside themselves: rendered as numbered PNG frames ----

def counter_frames(o: dict, folder: Path, px: int, settings: Settings, secs: float) -> int:
    from PIL import Image, ImageDraw

    a, b = float(o.get("from", 0)), float(o.get("to", 100))
    dec, pre, suf = int(o.get("decimals", 0)), o.get("prefix", ""), o.get("suffix", "")
    font = _font(px)
    longest = f"{pre}{max(abs(a), abs(b)):,.{dec}f}{suf}"
    box = font.getbbox(longest)
    w, h = box[2] - box[0] + px, box[3] - box[1] + px
    gold, dark = _rgb(settings, "gold"), (120, 92, 20)
    n = max(1, int(secs * FPS))
    roll = min(n, int(0.9 * FPS))
    for k in range(n):
        e = 1 - (1 - min(1, k / roll)) ** 3
        val = a + (b - a) * e
        txt = f"{pre}{val:,.{dec}f}{suf}"
        img = Image.new("RGBA", (w, h + px // 8), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        for z in range(px // 12, 0, -1):  # 3D side
            d.text((w / 2, h / 2 + z), txt, font=font, fill=dark + (255,), anchor="mm")
        d.text((w / 2, h / 2), txt, font=font, fill=(255, 216, 74, 255), anchor="mm",
               stroke_width=max(1, px // 45), stroke_fill=(255, 243, 196, 255))
        _shadow(img, 8).save(folder / f"{k:04d}.png")
    return n


def circle_frames(o: dict, folder: Path, W: int, H: int, settings: Settings, secs: float) -> int:
    from PIL import Image, ImageDraw

    w, h = int(W * float(o.get("w", 0.5))), int(H * float(o.get("h", 0.12)))
    gold = _rgb(settings, "gold")
    n = max(1, int(secs * FPS))
    for k in range(n):
        e = 1 - (1 - min(1, k / (0.45 * FPS))) ** 2
        img = Image.new("RGBA", (w + 24, h + 24), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.arc([12, 12, w + 12, h + 12], start=-100, end=-100 + 370 * e, fill=gold + (255,), width=9)
        img.save(folder / f"{k:04d}.png")
    return n


def arrow_frames(o: dict, folder: Path, px: int, settings: Settings, secs: float) -> int:
    from PIL import Image, ImageDraw

    gold = _rgb(settings, "gold")
    n = max(1, int(secs * FPS))
    size = px * 3
    pts = [(size * 0.1 + size * 0.75 * u, size * 0.75 - size * 0.55 * math.sin(math.pi * u * 0.8))
           for u in [j / 40 for j in range(41)]]
    for k in range(n):
        e = min(1, k / (0.35 * FPS))
        m = max(2, int(len(pts) * e))
        img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.line(pts[:m], fill=gold + (255,), width=max(8, px // 7), joint="curve")
        if e >= 1:
            (x1, y1), (x0, y0) = pts[-1], pts[-4]
            ang = math.atan2(y1 - y0, x1 - x0)
            head = [(x1 + px * 0.45 * math.cos(ang), y1 + px * 0.45 * math.sin(ang)),
                    (x1 + px * 0.35 * math.cos(ang + 2.4), y1 + px * 0.35 * math.sin(ang + 2.4)),
                    (x1 + px * 0.35 * math.cos(ang - 2.4), y1 + px * 0.35 * math.sin(ang - 2.4))]
            d.polygon(head, fill=gold + (255,))
        if o.get("flip"):
            img = img.transpose(Image.FLIP_LEFT_RIGHT)
        _shadow(img, 6).save(folder / f"{k:04d}.png")
    return n


def checklist_frames(o: dict, folder: Path, W: int, settings: Settings, secs: float) -> int:
    from PIL import Image, ImageDraw

    lines = o["text"].split("|")
    px = int(W * 0.05)
    font = _font(px, black=False)
    w = int(W * 0.78)
    row = int(px * 1.9)
    h = row * len(lines) + px
    n = max(1, int(secs * FPS))
    step = max(1, int(min(secs - 0.3, 0.45 * len(lines)) * FPS / len(lines)))
    em, gold = _rgb(settings, "emerald"), _rgb(settings, "gold")
    for k in range(n):
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle([0, 0, w - 1, h - 1], radius=28, fill=(255, 255, 255, 240), outline=gold + (255,), width=4)
        for j, line in enumerate(lines):
            y = px // 2 + row * j + row // 2
            shown = k >= j * step
            d.rounded_rectangle([px // 2, y - px * 0.6, px // 2 + px * 1.2, y + px * 0.6], radius=10,
                                fill=(em + (255,)) if shown else (230, 230, 230, 255))
            if shown:
                d.line([(px * 0.75, y), (px * 1.05, y + px * 0.3), (px * 1.55, y - px * 0.35)], fill=(255, 255, 255, 255),
                       width=max(4, px // 8))
            d.text((px * 2.2, y), line, font=font, fill=(20, 40, 30, 255 if shown else 110), anchor="lm")
        _shadow(img).save(folder / f"{k:04d}.png")
    return n


def build(items: list[dict], settings: Settings, W: int, H: int, work: Path,
          first_input: int) -> tuple[list[str], list[str], str]:
    """Inputs, filter lines and the final video label for all graphics.
    The caller feeds its video into the label [gin] and reads the result from the returned label."""
    folder = work / "graphics"
    folder.mkdir(parents=True, exist_ok=True)
    inputs, lines = [], []
    src = "[gin]"
    for k, o in enumerate(items):
        s, e = float(o["start"]), float(o["end"])
        secs = max(0.4, e - s)
        kind, scale = o.get("kind", "emoji"), float(o.get("size", 1))
        if kind in ("counter", "circle", "arrow", "checklist"):
            sub = folder / f"g{k:02d}"
            sub.mkdir(exist_ok=True)
            if kind == "counter":
                counter_frames(o, sub, int(W * 0.13 * scale), settings, secs)
            elif kind == "circle":
                circle_frames(o, sub, W, H, settings, secs)
            elif kind == "arrow":
                arrow_frames(o, sub, int(W * 0.09 * scale), settings, secs)
            else:
                checklist_frames(o, sub, W, settings, secs)
            inputs += ["-framerate", str(FPS), "-i", str(sub / "%04d.png")]
        else:
            png = folder / f"g{k:02d}.png"
            if kind == "emoji":
                img = emoji_png(o["text"], int(W * 0.2 * scale))
            elif kind == "pill":
                img = pill_png(o["text"], int(W * 0.052 * scale), settings, o.get("style", ""))
            elif kind == "stamp":
                img = stamp_png(o["text"], int(W * 0.085 * scale), settings, o.get("style", "red"))
            elif kind == "burst":
                img = burst_png(o["text"], int(W * 0.13 * scale), settings)
            else:
                img = lower_third_png(o["text"], W, settings)
            img.save(png)
            inputs += ["-loop", "1", "-t", f"{secs:.3f}", "-framerate", str(FPS), "-i", str(png)]
        idx = first_input + sum(1 for x in inputs if x == "-i") - 1
        anim = o.get("anim", "slide_left" if kind == "lower_third" else "stamp" if kind == "stamp" else "pop")
        x, y = float(o.get("x", 0.5)) * W, float(o.get("y", 0.3)) * H
        S = "1"
        if anim == "pop":
            S = "if(lt(t,0.16),0.3+0.85*t/0.16,if(lt(t,0.28),1.15-0.15*(t-0.16)/0.12,1))"
        elif anim == "stamp":
            S = "if(lt(t,0.12),2.2-1.3*t/0.12,if(lt(t,0.22),0.9+0.1*(t-0.12)/0.1,1))"
        elif anim == "spin":
            S = "min(1,0.2+0.8*t/0.3)"
        lab = f"g{k}"
        chain = f"[{idx}:v]format=rgba"
        if anim == "spin":  # rotate at full size first, so the canvas fits the whole graphic
            chain += ",rotate=a='(1-min(1,t/0.3))*2*PI':c=none:ow=hypot(iw\\,ih):oh=ow"
        if S != "1":
            chain += f",scale=w='max(2,trunc(iw*{S}/2)*2)':h='max(2,trunc(ih*{S}/2)*2)':eval=frame"
        chain += f",fade=t=out:st={max(0.0, secs - 0.15):.3f}:d=0.15:alpha=1,setpts=PTS-STARTPTS+{s:.3f}/TB[{lab}]"
        lines.append(chain)
        lt = f"(t-{s:.3f})"
        ease = f"(1-pow(1-min(1,{lt}/0.28),3))"
        ox = {"left": f"(0-(1-{ease})*{W * 0.7:.0f})", "slide_left": f"(0-(1-{ease})*{W:.0f})",
              "right": f"(1-{ease})*{W * 0.7:.0f}"}.get(anim, "0")
        oy = (f"(0-(1-{ease})*{H * 0.35:.0f}-abs(sin({lt}*9))*{H * 0.03:.0f}*max(0,1-{lt}/0.6)*gt({lt},0.2))"
              if anim == "drop" else "0")
        float_y = f"+6*sin({lt}*2.6)"
        xx = f"{x:.0f}-w/2{'+' + ox if ox != '0' else ''}"
        yy = f"{y:.0f}-h/2{'+' + oy if oy != '0' else ''}{float_y}"
        out = f"[go{k}]"
        lines.append(f"{src}[{lab}]overlay=x='{xx}':y='{yy}':eval=frame:eof_action=pass:"
                     f"enable='between(t,{s:.3f},{e:.3f})'{out}")
        src = out
    return inputs, lines, src


def sound_events(items: list[dict]) -> list[tuple[str, float]]:
    """One sound per graphic as it appears (an item's own "sound" wins; "sound": "" for silence)."""
    return [(o.get("sound", SOUND.get(o.get("kind", "emoji"), "pop")), float(o["start"]))
            for o in items if o.get("sound", SOUND.get(o.get("kind", "emoji"), "pop"))]
