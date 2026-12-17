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
  breaking     TV-style BREAKING banner with a ticker text = "Headline|ticker text"
  alert        flashing red ⚠ ALERT banner            text
  symbol       bold symbol in a coloured disc         text = one of ₹ ✓ ✗ ! ? ↑ ↓ % → ★ + − (or any glyph)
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
# Layered cinematic sound per graphic: (sound, seconds from the graphic's start). Negative times
# lead in (a whoosh that arrives as the graphic does).
SOUND = {
    "emoji": [("swipe_soft", -0.08), ("pop", 0.0), ("shimmer", 0.12)],
    "pill": [("swipe_soft", -0.1), ("pop", 0.05)],
    "stamp": [("rev_short", -0.45), ("slam", 0.0), ("bass_hit", 0.0)],
    "counter": [("riser1", -0.2), ("countup", 0.0), ("number_land", 0.85), ("coin", 0.9)],
    "circle": [("marker", 0.0), ("shimmer", 0.35)],
    "arrow": [("swoosh", -0.05), ("marker", 0.05)],
    "burst": [("rev_short", -0.4), ("appear", 0.0), ("bass_hit", 0.0), ("shimmer", 0.15)],
    "lower_third": [("whoosh", -0.1), ("sting_min", 0.1)],
    "checklist": [("swipe_soft", -0.1), ("tick", 0.15), ("tick", 0.55), ("tick", 0.95), ("success", 1.2)],
    "breaking": [("rev_long", -1.6), ("news_hit", 0.0), ("braam", 0.0), ("news_sting", 0.03), ("ticker", 0.45)],
    "alert": [("rev_short", -0.4), ("alert", 0.0), ("bass_hit", 0.0)],
    "symbol": [("materialise", -0.05), ("pop", 0.0)],
}
SYMBOL_SOUND = {"✓": "right", "✗": "wrong", "!": "alert", "↓": "wrong", "↑": "right", "₹": "coin"}
SYMBOL_COLOUR = {"✓": "emerald", "✗": "red", "!": "red", "↓": "red", "−": "red", "↑": "emerald", "→": "emerald",
                 "+": "emerald"}  # everything else: gold
SYMBOL_FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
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


def symbol_png(char: str, px: int, settings: Settings):
    from PIL import Image, ImageDraw, ImageFont

    fill = _rgb(settings, SYMBOL_COLOUR.get(char, "gold"))
    ink = (255, 255, 255) if SYMBOL_COLOUR.get(char, "gold") != "gold" else _rgb(settings, "dark")
    img = Image.new("RGBA", (px + 16, px + 16), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse([0, 0, px + 15, px + 15], fill=(255, 255, 255, 255))
    d.ellipse([7, 7, px + 8, px + 8], fill=fill + (255,))
    font = ImageFont.truetype(effects.BADGE_FONT if char in "₹%!?" else SYMBOL_FONT, int(px * 0.62))
    d.text(((px + 16) / 2, (px + 16) / 2 + px * 0.02), char, font=font, fill=ink + (255,), anchor="mm")
    return _shadow(img, max(6, px // 12))


def breaking_frames(o: dict, folder: Path, W: int, settings: Settings, secs: float) -> int:
    """BREAKING banner: red block (blinking dot) and a white headline bar slide in; under them an
    emerald strip with a gold ticker that scrolls."""
    from PIL import Image, ImageDraw

    head, _, ticker = o["text"].partition("|")
    ticker = (ticker or head).upper()
    red, em, gold, dark = (_rgb(settings, c) for c in ("red", "emerald", "gold", "dark"))
    w, h1, h2 = W, int(W * 0.11), int(W * 0.065)
    f_tag, f_head, f_tick = _font(int(h1 * 0.42)), _font(int(h1 * 0.36)), _font(int(h2 * 0.55), black=False)
    tag = "BREAKING"
    tag_w = int(f_tag.getlength(tag) + h1 * 0.9)
    while f_head.getlength(head) > w - tag_w - 60 and f_head.size > 20:  # fit the headline
        f_head = _font(f_head.size - 2)
    tick_txt = f"   {ticker}   •" * 6
    tick_len = f_tick.getlength(f"   {ticker}   •")
    n = max(1, int(secs * FPS))
    for k in range(n):
        t = k / FPS
        e = 1 - (1 - min(1, t / 0.25)) ** 3
        img = Image.new("RGBA", (w, h1 + h2), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        bar_x = int(-w + (w + tag_w - 10) * min(1, max(0, (t - 0.08) / 0.3)) ** 0.5)
        d.rectangle([bar_x, 0, bar_x + w, h1], fill=(255, 255, 255, 250))  # headline bar
        d.text((bar_x + 26, h1 / 2), head, font=f_head, fill=dark + (255,), anchor="lm")
        x0 = int(-tag_w + tag_w * e)
        d.rectangle([x0, 0, x0 + tag_w, h1], fill=red + (255,))
        if (k // 8) % 2 == 0:
            d.ellipse([x0 + h1 * 0.18, h1 * 0.4, x0 + h1 * 0.38, h1 * 0.6], fill=(255, 255, 255, 255))
        d.text((x0 + h1 * 0.48, h1 / 2), tag, font=f_tag, fill=(255, 255, 255, 255), anchor="lm")
        if t > 0.2:
            d.rectangle([0, h1, w, h1 + h2], fill=em + (245,))
            d.rectangle([0, h1, w, h1 + 4], fill=gold + (255,))
            off = (t - 0.2) * W * 0.35 % tick_len
            d.text((-off, h1 + h2 / 2), tick_txt, font=f_tick, fill=gold + (255,), anchor="lm")
        _shadow(img, 8).save(folder / f"{k:04d}.png")
    return n


def alert_frames(o: dict, folder: Path, W: int, settings: Settings, secs: float) -> int:
    """Red alert banner with a flashing gold edge and a warning sign."""
    from PIL import Image, ImageDraw, ImageFont

    red, gold = _rgb(settings, "red"), _rgb(settings, "gold")
    w, h = int(W * 0.9), int(W * 0.15)
    font = _font(int(h * 0.3))
    sym = ImageFont.truetype(SYMBOL_FONT, int(h * 0.55))
    n = max(1, int(secs * FPS))
    for k in range(n):
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        on = (k // 6) % 2 == 0
        d.rounded_rectangle([0, 0, w - 1, h - 1], radius=18, fill=(gold if on else (255, 255, 255)) + (255,))
        d.rounded_rectangle([7, 7, w - 8, h - 8], radius=14, fill=red + (255,))
        d.text((h * 0.55, h / 2), "⚠", font=sym, fill=(255, 255, 255, 255), anchor="mm")
        d.text((h * 1.05, h / 2), o["text"].upper(), font=font, fill=(255, 255, 255, 255), anchor="lm")
        _shadow(img).save(folder / f"{k:04d}.png")
    return n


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
        if kind in ("counter", "circle", "arrow", "checklist", "breaking", "alert"):
            sub = folder / f"g{k:02d}"
            sub.mkdir(exist_ok=True)
            if kind == "counter":
                counter_frames(o, sub, int(W * 0.13 * scale), settings, secs)
            elif kind == "circle":
                circle_frames(o, sub, W, H, settings, secs)
            elif kind == "arrow":
                arrow_frames(o, sub, int(W * 0.09 * scale), settings, secs)
            elif kind == "breaking":
                breaking_frames(o, sub, W, settings, secs)
            elif kind == "alert":
                alert_frames(o, sub, W, settings, secs)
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
            elif kind == "symbol":
                img = symbol_png(o["text"], int(W * 0.15 * scale), settings)
            elif kind == "burst":
                img = burst_png(o["text"], int(W * 0.13 * scale), settings)
            else:
                img = lower_third_png(o["text"], W, settings)
            img.save(png)
            inputs += ["-loop", "1", "-t", f"{secs:.3f}", "-framerate", str(FPS), "-i", str(png)]
        idx = first_input + sum(1 for x in inputs if x == "-i") - 1
        anim = o.get("anim", {"lower_third": "slide_left", "stamp": "stamp", "breaking": "none",
                              "alert": "drop"}.get(kind, "pop"))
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
        float_y = "" if kind == "breaking" else f"+6*sin({lt}*2.6)"
        xx = f"{x:.0f}-w/2{'+' + ox if ox != '0' else ''}"
        yy = f"{y:.0f}-h/2{'+' + oy if oy != '0' else ''}{float_y}"
        out = f"[go{k}]"
        lines.append(f"{src}[{lab}]overlay=x='{xx}':y='{yy}':eval=frame:eof_action=pass:"
                     f"enable='between(t,{s:.3f},{e:.3f})'{out}")
        src = out
    return inputs, lines, src


def sound_events(items: list[dict]) -> list[tuple[str, float, float]]:
    """The layered sounds of each graphic, panned to where it sits on screen (left/right).
    An item's own "sound" (a name or a list of names, "" for silence) replaces the layers."""
    out = []
    for o in items:
        kind, s = o.get("kind", "emoji"), float(o["start"])
        pan = round((float(o.get("x", 0.5)) - 0.5) * 1.4, 2)
        if "sound" in o:
            own = o["sound"]
            layers = [(n, 0.0) for n in ([own] if isinstance(own, str) else own) if n]
        else:
            layers = list(SOUND.get(kind, [("pop", 0.0)]))
            if kind == "symbol" and o.get("text") in SYMBOL_SOUND:
                layers.append((SYMBOL_SOUND[o["text"]], 0.02))
        for name, dt in layers:
            out.append((name, round(max(0.0, s + dt), 3), pan))
    return out
