"""Editing style for short videos. Settings live in config.yaml under video.effects.

The default is a clean, premium look (like well-edited coaching Shorts): steady cuts, a modern bold
caption font with coloured keywords, a step badge that stays on screen through each point, and soft
music under the voice. Zoom punches, flashes, pop-in text and a progress bar can be switched on for a
louder style.

Sound effects play only from real files you add to assets/sfx/ (whoosh, pop, impact, ding; .wav,
.mp3 or .m4a), e.g. free ones from pixabay.com/sound-effects. Set sfx_generated: true to use basic
FFmpeg-made sounds instead (they sound cheap; testing only).
"""
from __future__ import annotations

import re
from pathlib import Path

from .media import run_ffmpeg
from .settings import Settings

BRAND = {  # Muniss brand: white, emerald green and gold, with a little red
    "white": "#FFFFFF",
    "emerald": "#047857",
    "gold": "#D4AF37",
    "red": "#C8102E",
    "dark": "#022C22",   # very dark emerald, behind screens and graphics
}

# Warning words shown in red in captions (the "little red"): losses, mistakes, stops.
RED_WORDS = {"stop", "stops", "stopped", "lost", "lose", "losing", "loss", "fail", "failed", "failure",
             "never", "mistake", "mistakes", "wrong", "competitor", "competitors", "expensive", "stuck",
             "waste", "wasted", "problem", "dead", "late", "missed", "burnout"}

FONTS = "/usr/share/fonts/opentype/inter"
TITLE_FONT = f"{FONTS}/InterDisplay-ExtraBold.otf"
BADGE_FONT = f"{FONTS}/InterDisplay-Black.otf"
CAPTION_FONT = "Inter Display ExtraBold"

DEFAULTS = {
    "zoom_punch": 0,        # louder style: each cut starts zoomed in and settles (e.g. 0.08)
    "flash": False,         # louder style: short white flash on each cut
    "headline_pop": False,  # louder style: headlines pop in; default is a soft fade and slide
    "caption_pop": False,   # louder style: caption groups pop in; default is a quick fade
    "highlight_color": BRAND["gold"],  # numbers, money and keywords in captions
    "warning_color": BRAND["red"],     # loss / mistake words in captions
    "sfx": True,            # whoosh on cuts, pop on headlines, impact on the hook, ding at the end
    "sfx_generated": False, # True: use FFmpeg-made sounds when you have no files in assets/sfx/
    "sfx_volume": 0.5,
    "music_duck": True,     # music dips automatically while you speak
    "progress_bar": False,  # thin bar at the top that fills as the video plays
    "progress_color": BRAND["gold"],
    # Cinematic finish
    "grade": True,          # film look on your footage: contrast, warm highlights, cool shadows, grain, vignette
    "transition": "zoomblur",  # every cut: zoom + motion blur + light flash ("zoomblur") or "none"
    "shake": True,          # camera shake when a big number / ring scene lands
    "glow_color": BRAND["gold"],  # outline glow around you when you are cut out over a background
    "light_leak": True,     # warm orange/pink light wash across every cut, like film light leaks
    "footer_text": "",      # brand bar along the bottom, e.g. "Authored by <your name>"; empty = no bar
    "footer_right": "",     # right-hand text in the bar, e.g. your company name
}

SFX = {
    # name: (lavfi source, seconds)
    "whoosh": ("anoisesrc=d=0.5:c=pink:a=0.8,highpass=f=400,lowpass=f=5000,"
               "afade=t=in:d=0.3:curve=exp,afade=t=out:st=0.3:d=0.2", 0.5),
    "pop": ("aevalsrc='0.9*sin(2*PI*(1200-7000*t)*t)*exp(-35*t)':d=0.12:s=48000", 0.12),
    "impact": ("aevalsrc='sin(2*PI*(110-150*t)*t)*exp(-5*t)+0.3*sin(2*PI*55*t)*exp(-4*t)':d=0.8:s=48000",
               0.8),
    "ding": ("aevalsrc='0.5*sin(2*PI*1320*t)*exp(-4*t)+0.25*sin(2*PI*2640*t)*exp(-6*t)':d=1.0:s=48000", 1.0),
}

# Free sound-effect pack from Mixkit (mixkit.co, free for commercial use, no credit needed).
# `python -m agent sfx` downloads these into assets/sfx/.
MIXKIT_PACK = {
    "click": 1133,   # camera shutter click: photos and images appearing
    "whoosh": 1492,  # cinematic whoosh fast transition: cuts
    "pop": 2357,     # explainer light pop: headlines and badges
    "impact": 2908,  # big cinematic impact: the hook
    "riser": 790,    # cinematic trailer riser: build-up before the wow moment
    "ding": 3116,    # uplifting bells: the ending
    "typing": 1386,  # keyboard typing: lists and screens
}


def download_sfx_pack(settings: Settings) -> list[Path]:
    import requests

    folder = settings.assets_dir / "sfx"
    folder.mkdir(parents=True, exist_ok=True)
    saved = []
    for name, sid in MIXKIT_PACK.items():
        dest = folder / f"{name}.mp3"
        if not dest.exists():
            r = requests.get(f"https://assets.mixkit.co/active_storage/sfx/{sid}/{sid}-preview.mp3", timeout=60)
            r.raise_for_status()
            dest.write_bytes(r.content)
        saved.append(dest)
    return saved


NUMBER_WORDS = {
    "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve",
    "fifteen", "twenty", "thirty", "forty", "fifty", "hundred", "thousand", "lakh", "lakhs", "crore",
    "crores", "percent", "half", "double", "triple", "zero", "minutes", "hours", "days",
}


def config(settings: Settings) -> dict:
    return {**DEFAULTS, **(settings.video.get("effects") or {})}


def brand(settings: Settings) -> dict:
    """Brand colours from config.yaml video.brand, as FFmpeg 0xRRGGBB values."""
    colours = {**BRAND, **(settings.video.get("brand") or {})}
    return {k: "0x" + v.lstrip("#") for k, v in colours.items()}


def warning(word: str) -> bool:
    return re.sub(r"[^\w']", "", word).lower() in RED_WORDS


# --- video -------------------------------------------------------------------------------------
def entry(settings: Settings, W: int, H: int) -> str:
    """Filters added to the start of every segment: zoom punch that settles, and a white flash."""
    fx = config(settings)
    out = ""
    z = float(fx.get("zoom_punch") or 0)
    if z > 0:
        k = f"(1+{z}*max(0,1-t/0.35))"
        out += (f",scale=w='trunc({W}*{k}/2)*2':h='trunc({H}*{k}/2)*2':eval=frame,"
                f"crop={W}:{H},setsar=1")
    if fx.get("flash"):
        out += ",fade=t=in:st=0:d=0.12:color=white"
    return out


def grade(settings: Settings) -> str:
    """Cinematic colour grade for phone footage (comma-prefixed filters), or '' if switched off."""
    if not config(settings).get("grade"):
        return ""
    return (",eq=contrast=1.09:saturation=1.12:gamma=0.97,"
            "colorbalance=rs=-0.03:bs=0.04:rm=0.02:bm=-0.01:rh=0.05:gh=0.01:bh=-0.05,"
            "vignette=PI/5,noise=alls=5:allf=t")


def transition(settings: Settings, d: float, W: int, H: int) -> str:
    """Zoom-blur transition built into each segment (comma-prefixed): it starts pushed in, blurred and
    bright, and settles in 0.2 s; it ends by pushing in again with blur. Two segments back to back read
    as one fast 'whip' between shots. The timeline does not change, so captions stay in sync."""
    if config(settings).get("transition") != "zoomblur" or d < 0.8:
        return ""
    end = d - 0.16
    k = f"(1+0.22*pow(max(0,1-t/0.2),2)+0.22*pow(max(0,(t-{end:.3f})/0.16),2))"
    return (f",scale=w='trunc({W}*{k}/2)*2':h='trunc({H}*{k}/2)*2':eval=frame,crop={W}:{H},setsar=1,"
            f"gblur=sigma=16:steps=2:enable='lt(t,0.09)+gt(t,{d - 0.07:.3f})',"
            f"eq=brightness='0.22*max(0,1-t/0.12)':eval=frame")


def shake(settings: Settings, W: int, H: int, at: float = 0.0, amount: int = 18) -> str:
    """Camera shake that dies out over 0.5 s from `at` seconds into the segment (comma-prefixed)."""
    if not config(settings).get("shake"):
        return ""
    decay = f"max(0,1-(t-{at})/0.5)*gte(t,{at})"
    pad = int(amount * 2.5) // 2 * 2
    return (f",scale={W + pad}:{H + int(pad * H / W) // 2 * 2},"
            f"crop={W}:{H}:x='(iw-ow)/2+{amount}*sin(t*71)*{decay}':y='(ih-oh)/2+{amount}*cos(t*89)*{decay}'")


BADGE = re.compile(r"^\s*((?:step|mistake|point|tip|rule|day|secret|reason)\s*\d+(?:\s*/\s*\d+)?)\s*[:\-]?\s*(.*)$",
                   re.IGNORECASE)


def split_badge(text: str) -> tuple[str | None, str]:
    """'Step 2: One simple rule' -> ('STEP 2', 'One simple rule'); other text has no badge."""
    m = BADGE.match(text or "")
    return (m.group(1).upper(), m.group(2)) if m else (None, text)


def headline_size(base: int, settings: Settings) -> str:
    """drawtext fontsize: grows from half size, overshoots a little, settles (a 'pop')."""
    if not config(settings).get("headline_pop"):
        return str(base)
    return f"'{base}*if(lt(t,0.12),0.5+t*5,if(lt(t,0.2),1.1-(t-0.12)*1.25,1))'"


def progress_bar(settings: Settings, total: float, W: int) -> tuple[list[str], str] | None:
    """Extra input and filter for a bar along the top edge that fills over the video."""
    fx = config(settings)
    if not fx.get("progress_bar") or total <= 0:
        return None
    colour = fx.get("progress_color", BRAND["gold"]).lstrip("#")
    h = max(6, W // 135)
    return (["-f", "lavfi", "-i", f"color=c=0x{colour}:s={W}x{h}:r=30"],
            f"overlay=x='-W+W*t/{total:.3f}':y=0:shortest=1")


# --- captions ----------------------------------------------------------------------------------
def emphasis(word: str) -> bool:
    w = re.sub(r"[^\w₹%]", "", word)
    return bool(re.search(r"\d|₹|%", w)) or w.lower() in NUMBER_WORDS or (len(w) >= 3 and w.isupper())


def ass_colour(hex_rgb: str) -> str:
    """'#FFD400' -> '&H0000D4FF' (subtitle colours are written blue-green-red)."""
    h = hex_rgb.lstrip("#")
    return f"&H00{h[4:6]}{h[2:4]}{h[0:2]}".upper()


def ass_captions(chunks: list[tuple[float, float, str]], settings: Settings, W: int, H: int) -> str:
    """Animated subtitles: each word group pops in; emphasis words are coloured."""
    v, fx = settings.video, config(settings)
    base = ass_colour(v.get("caption_color", "#FFFFFF"))
    hi = ass_colour(fx.get("highlight_color", BRAND["gold"]))
    red = ass_colour(fx.get("warning_color", BRAND["red"]))
    font = v.get("caption_font") or CAPTION_FONT
    size = int(H * float(v.get("caption_size", 18)) / 288)  # same visual size as the old SRT captions
    margin = int(H * (0.24 if H > W else 0.10))
    pop = (r"{\fscx60\fscy60\t(0,90,\fscx112\fscy112)\t(90,160,\fscx100\fscy100)}" if fx.get("caption_pop")
           else r"{\fad(70,0)}")
    head = (
        "[Script Info]\nScriptType: v4.00+\nPlayResX: {W}\nPlayResY: {H}\nWrapStyle: 0\n\n"
        "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, "
        "Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Default,{font},{size},{base},{base},&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,"
        f"{max(2, size // 16)},{max(2, size // 14)},2,{W // 12},{W // 12},{margin},1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    ).format(W=W, H=H)
    lines = []
    for start, end, text in chunks:
        def paint(w: str) -> str:
            colour = hi if emphasis(w) else red if warning(w) else None
            return r"{\c" + colour + "&}" + w + r"{\c" + base + "&}" if colour else w
        words = [paint(w) for w in text.replace("{", "(").replace("}", ")").split()]
        if len(words) > 3:  # two short lines read faster than one long one
            half = (len(words) + 1) // 2
            words = words[:half] + [r"\N" + words[half]] + words[half + 1:]
        lines.append(f"Dialogue: 0,{_ass_ts(start)},{_ass_ts(end)},Default,,0,0,0,,{pop}{' '.join(words)}")
    return head + "\n".join(lines) + "\n"


def _ass_ts(s: float) -> str:
    cs = int(round(s * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    sec, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{sec:02d}.{cs:02d}"


# --- sound -------------------------------------------------------------------------------------
def sfx_file(name: str, settings: Settings) -> Path | None:
    folder = settings.assets_dir / "sfx"
    folder.mkdir(parents=True, exist_ok=True)
    for ext in (".wav", ".mp3", ".m4a"):
        own = folder / f"{name}{ext}"
        if own.exists():
            return own
    if not config(settings).get("sfx_generated"):
        return None
    out = folder / f".generated-{name}.wav"
    src, secs = SFX[name]
    run_ffmpeg(["-f", "lavfi", "-i", src, "-t", f"{secs}", "-ar", "48000", "-ac", "2", str(out)])
    return out


def sfx_events(starts: list[float], has_headline: list[bool], total: float,
               cutaway: list[bool] | None = None) -> list[tuple[str, float]]:
    """When each sound plays: impact on the hook, a camera click when a cutaway (image, B-roll, graphic)
    appears, a whoosh on other cuts, a pop on each headline, a ding at the end."""
    events = [("impact", 0.0)]
    for k, t in enumerate(starts):
        if k > 0 and cutaway and cutaway[k]:
            events.append(("click", t))
        elif k > 0:
            events.append(("whoosh", max(0.0, t - 0.25)))
        if has_headline[k]:
            events.append(("pop", t + 0.05))
    events.append(("ding", max(0.0, total - 1.2)))
    return events


# Relative loudness and longest play time (seconds) per sound.
SFX_MIX = {"click": (1.0, 0.5), "whoosh": (0.7, 1.2), "pop": (0.6, 0.5), "impact": (0.8, 2.5),
           "riser": (0.6, 2.6), "ding": (0.7, 2.2), "typing": (0.45, 9.0)}


def sfx_mix(events: list[tuple[str, float]], settings: Settings) -> tuple[list[str], str, int] | None:
    """Inputs and an audio filter that mixes the events into one track labelled [sfx]
    (None when there are no sound files to play)."""
    events = [e for e in events if sfx_file(e[0], settings)]
    if not events:
        return None
    names = sorted({n for n, _ in events})
    inputs, index = [], {}
    for n in names:
        index[n] = len(inputs) // 2
        inputs += ["-i", str(sfx_file(n, settings).resolve())]
    vol = float(config(settings).get("sfx_volume", 0.6))
    uses = {n: sum(1 for e, _ in events if e == n) for n in names}
    parts, labels, used = [], [], {n: 0 for n in names}
    for n in names:
        outs = "".join(f"[{n}{k}]" for k in range(uses[n]))
        parts.append(f"[IN{index[n]}]asplit={uses[n]}{outs}" if uses[n] > 1 else f"[IN{index[n]}]anull{outs}")
    for k, (n, t) in enumerate(events):
        lab = f"{n}{used[n]}"
        used[n] += 1
        ms = int(t * 1000)
        gain, maxlen = SFX_MIX.get(n, (1.0, 2.5))
        parts.append(f"[{lab}]atrim=0:{maxlen},afade=t=out:st={max(0, maxlen - 0.3)}:d=0.3,"
                     f"adelay={ms}|{ms},volume={vol * gain}[e{k}]")
        labels.append(f"[e{k}]")
    parts.append(f"{''.join(labels)}amix=inputs={len(labels)}:normalize=0:duration=longest[sfx]")
    return inputs, ";".join(parts), len(names)
