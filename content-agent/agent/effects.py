"""Short-form "energy" effects: zoom punches, flashes, pop-in text, animated captions, sound effects,
progress bar. Settings live in config.yaml under video.effects; each one can be turned off.

Sound effects are generated with FFmpeg the first time (whoosh, pop, impact, ding). To use better
ones, drop your own files with the same names (whoosh.wav, pop.wav, impact.wav, ding.wav) in
assets/sfx/; yours are used instead.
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

DEFAULTS = {
    "zoom_punch": 0.10,     # each cut starts this much zoomed in and settles in 0.35 s; 0 turns it off
    "flash": True,          # short white flash on each cut
    "headline_pop": True,   # headlines pop in (grow and settle) instead of just appearing
    "caption_pop": True,    # each caption group pops in
    "highlight_color": BRAND["gold"],  # numbers, money and keywords in captions
    "warning_color": BRAND["red"],     # loss / mistake words in captions
    "sfx": True,            # whoosh on cuts, pop on headlines, impact on the hook, ding at the end
    "sfx_volume": 0.6,
    "progress_bar": True,   # thin bar at the top that fills as the video plays (keeps people watching)
    "progress_color": BRAND["gold"],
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
    font = v.get("caption_font", "DejaVu Sans")
    size = int(H * float(v.get("caption_size", 18)) / 288)  # same visual size as the old SRT captions
    margin = int(H * (0.24 if H > W else 0.10))
    pop = r"{\fscx60\fscy60\t(0,90,\fscx112\fscy112)\t(90,160,\fscx100\fscy100)}" if fx.get("caption_pop") else ""
    head = (
        "[Script Info]\nScriptType: v4.00+\nPlayResX: {W}\nPlayResY: {H}\nWrapStyle: 0\n\n"
        "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, "
        "Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Default,{font},{size},{base},{base},&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,"
        f"{max(3, size // 9)},{max(2, size // 18)},2,{W // 12},{W // 12},{margin},1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    ).format(W=W, H=H)
    lines = []
    for start, end, text in chunks:
        def paint(w: str) -> str:
            colour = hi if emphasis(w) else red if warning(w) else None
            return r"{\c" + colour + "&}" + w + r"{\c" + base + "&}" if colour else w
        words = [paint(w) for w in text.replace("{", "(").replace("}", ")").split()]
        lines.append(f"Dialogue: 0,{_ass_ts(start)},{_ass_ts(end)},Default,,0,0,0,,{pop}{' '.join(words)}")
    return head + "\n".join(lines) + "\n"


def _ass_ts(s: float) -> str:
    cs = int(round(s * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    sec, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{sec:02d}.{cs:02d}"


# --- sound -------------------------------------------------------------------------------------
def sfx_file(name: str, settings: Settings) -> Path:
    folder = settings.assets_dir / "sfx"
    folder.mkdir(parents=True, exist_ok=True)
    for ext in (".wav", ".mp3", ".m4a"):
        own = folder / f"{name}{ext}"
        if own.exists():
            return own
    out = folder / f"{name}.wav"
    src, secs = SFX[name]
    run_ffmpeg(["-f", "lavfi", "-i", src, "-t", f"{secs}", "-ar", "48000", "-ac", "2", str(out)])
    return out


def sfx_events(starts: list[float], has_headline: list[bool], total: float) -> list[tuple[str, float]]:
    """When each sound plays: impact on the hook, whoosh on every cut, pop on each headline, ding at the end."""
    events = [("impact", 0.0)]
    for k, t in enumerate(starts):
        if k > 0:
            events.append(("whoosh", max(0.0, t - 0.25)))
        if has_headline[k]:
            events.append(("pop", t + 0.05))
    events.append(("ding", max(0.0, total - 1.2)))
    return events


def sfx_mix(events: list[tuple[str, float]], settings: Settings) -> tuple[list[str], str, int]:
    """Inputs and an audio filter that mixes the events into one track labelled [sfx]."""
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
        parts.append(f"[{lab}]adelay={ms}|{ms},volume={vol}[e{k}]")
        labels.append(f"[e{k}]")
    parts.append(f"{''.join(labels)}amix=inputs={len(labels)}:normalize=0:duration=longest[sfx]")
    return inputs, ";".join(parts), len(names)
