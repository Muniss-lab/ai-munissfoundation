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

import math
import re
import subprocess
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
    "transition": "xfade",  # "xfade": real overlapping transitions between shots (zoom-through, whip
                            # slide, circle reveal, pixel glitch, ...); "zoomblur": cut with blur; "none"
    "transition_secs": 0.3,
    "shake": True,
    "camera": True,          # camera shake when a big number / ring scene lands
    "glow_color": BRAND["gold"],  # outline glow around you when you are cut out over a background
    "word_punch": True,     # snap-zoom in on key words (numbers, money, KEYWORDS) while you talk
    "light_leak": True,     # warm gold light wash across some cuts, like film light leaks
    "light_leak_every": 3,  # ...on every 3rd cut (1 = every cut)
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
# Default sound pack: wyzowl/sfx-kit on Hugging Face, CC0 (free for any use, no credit needed),
# made for motion graphics. Our name -> file in the kit.
SFX_KIT_URL = "https://huggingface.co/datasets/wyzowl/sfx-kit/resolve/main/sounds/"
SFX_KIT = {
    "impact": "cinematic-hits/cinematic-drum-massive",      # the hook
    "whoosh": "whooshes/whoosh-fast-hard",                  # cuts (rotated with whip/swoosh/zip)
    "whip": "swishes-and-zips/swish-hard",
    "swoosh": "swipes/swipe-fast-firm",
    "zip": "swishes-and-zips/zip-in-hard",
    "suck": "reverse-whooshes/reverse-whoosh-medium-strong",  # sucks into a big reveal
    "boom": "cinematic-hits/cinematic-slam-big",            # a big number lands
    "subdrop": "booms-and-bass/bass-sub-drop-medium",       # low end under the boom
    "hit": "impacts/impact-deep-hard",                      # a glowing title / keyword lands
    "click": "mechanical/mechanical-shutter-light",         # camera shutter: photos appear
    "pop": "pops/pop-medium-in",                            # badges and headlines
    "riser": "risers-and-fallers/riser-2s-strong",          # build-up before the wow moment
    "sparkle": "shimmers/shimmer-medium-sparkle",
    "ding": "logo-stings/sting-warm-short",                 # the ending
    "typing": "keyboard/keyboard-typing-quick-medium",      # lists and screens
    "money": "money/money-register",
    "glitch": "digital/digital-glitch-clear",
    "punch": "impacts/impact-light-firm",                   # zoom punch on a key word
    "countup": "data/data-countup-short",                   # a number rolling up
    "tick": "data/data-tick",                               # checklist ticks
    "news_hit": "cinematic-hits/cinematic-metal-big",       # breaking-news banner: the hit...
    "news_sting": "logo-stings/sting-bold-short",           # ...the bold news sting...
    "ticker": "keyboard/keyboard-typing-quick-short",       # ...and the ticker typing
    "alert": "notifications/notification-attention-clear",  # alert banners and ! symbols
    "wrong": "notifications/notification-error-clear",      # ✗ symbols
    "right": "notifications/notification-success-pluck",    # ✓ symbols
    # cinematic layers (graphics.py stacks these per graphic)
    "swipe_soft": "swipes/swipe-fast-soft",
    "rev_short": "reverse-whooshes/reverse-whoosh-short-strong",
    "rev_long": "reverse-whooshes/reverse-whoosh-long-strong",
    "slam": "cinematic-hits/cinematic-slam-massive",
    "braam": "cinematic-hits/cinematic-metal-massive",
    "thunder": "cinematic-hits/cinematic-thunder-big",
    "bass_hit": "booms-and-bass/boom-hit-medium",
    "rumble": "booms-and-bass/bass-rumble-medium",
    "shimmer": "shimmers/shimmer-short-bright",
    "appear": "appear-and-vanish/appear-burst",
    "materialise": "appear-and-vanish/appear-materialise",
    "marker": "writing-and-drawing/writing-marker-draw",
    "number_land": "data/data-number-land",
    "riser1": "risers-and-fallers/riser-1s-strong",
    "riser4": "risers-and-fallers/riser-4s-strong",
    "faller": "risers-and-fallers/faller-2s-strong",
    "sting_min": "logo-stings/sting-minimal-short",
    "success": "notifications/notification-success-chime",
    "coin": "money/money-coin-drop",
}


def download_sfx_kit(settings: Settings, force: bool = False) -> list[Path]:
    """Download the CC0 kit sounds into assets/sfx/<name>.mp3, levelled to the same peak."""
    import requests

    folder = settings.assets_dir / "sfx"
    folder.mkdir(parents=True, exist_ok=True)
    saved = []
    for name, path in SFX_KIT.items():
        dest = folder / f"{name}.mp3"
        if force or not dest.exists():
            r = requests.get(f"{SFX_KIT_URL}{path}.wav", timeout=60)
            r.raise_for_status()
            raw = folder / f".{name}.wav"
            raw.write_bytes(r.content)
            out = subprocess.run(["ffmpeg", "-i", str(raw), "-af", "volumedetect", "-f", "null", "-"],
                                 capture_output=True, text=True).stderr
            peak = float(re.search(r"max_volume: (-?[\d.]+) dB", out).group(1))
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(raw), "-af", f"volume={-3 - peak}dB",
                            "-ar", "48000", "-b:a", "192k", str(dest)], check=True)
            raw.unlink()
        saved.append(dest)
    return saved


# Older pack (Mixkit free licence), kept as an alternative: `python -m agent sfx --mixkit`.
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


# Looks: whole-video styles, so videos don't all look the same. Pick one per video with
# video.effects.look (or let the agent rotate them). Each sets the colour grade, the transitions,
# cinema bars and how fast the camera moves.
LOOKS = {
    # bright, punchy, white offices, fast varied transitions (the default)
    "studio": {"grade": ",eq=contrast=1.09:saturation=1.12:gamma=0.97,"
                        "colorbalance=rs=-0.03:bs=0.04:rm=0.02:bm=-0.01:rh=0.05:gh=0.01:bh=-0.05,"
                        "vignette=PI/5,noise=alls=5:allf=t",
               "xfades": None, "bars": 0.0, "camera": 1.0},
    # a film: warm highlights, teal shadows, heavier grain, black cinema bars, soft dissolves
    # Hollywood-style: bright, flattering skin; teal shadows, warm highlights, soft film roll-off, fine grain
    "cinema": {"grade": ",eq=contrast=1.07:saturation=1.02:gamma=1.02,"
                        "colorbalance=rs=-0.06:gs=-0.01:bs=0.07:rm=0.02:bm=-0.02:rh=0.05:gh=0.02:bh=-0.05,"
                        "curves=master='0/0.025 0.25/0.24 0.5/0.52 0.8/0.84 1/0.975',"
                        "vignette=PI/6,noise=c0s=6:c0f=t+u",
               "xfades": ["dissolve", "fadeblack", "smoothleft", "zoomin", "dissolve", "smoothright", "fade",
                          "fadeblack"],
               "bars": 0.085, "camera": 0.7},
    # a documentary: cooler, slightly desaturated, honest; clean wipes and slides
    "documentary": {"grade": ",eq=contrast=1.06:saturation=0.82:gamma=1.0,"
                             "colorbalance=rs=-0.04:bs=0.05:rh=0.02:bh=0.02,vignette=PI/6,noise=alls=6:allf=t",
                    "xfades": ["wipeleft", "slideleft", "fade", "slideup", "wiperight", "fadeblack", "slideright",
                               "smoothleft"],
                    "bars": 0.0, "camera": 1.3},
}


def look(settings: Settings) -> dict:
    return LOOKS.get(str(config(settings).get("look", "studio")), LOOKS["studio"])


# Flattering face for recorded footage: gentle denoise, skin smoothing that keeps edges (eyes, hair,
# lips stay sharp), a brighter lift and crisp detail. video.effects.beauty: off | light | medium | strong
BEAUTY = {"light": (0.45, 1.06, 0.02), "medium": (0.65, 1.12, 0.035), "strong": (0.8, 1.18, 0.05)}


def beauty(settings: Settings) -> str:
    """Comma-prefixed beauty filters for your own footage, or '' if switched off."""
    level = BEAUTY.get(str(config(settings).get("beauty", "off")))
    if not level:
        return ""
    smooth, gamma, lift = level
    return (",nlmeans=s=1.0:p=3:r=9,split[bo][bs];"
            "[bs]bilateral=sigmaS=10:sigmaR=0.06,bilateral=sigmaS=6:sigmaR=0.05[bm];"
            f"[bo][bm]blend=all_mode=normal:all_opacity={smooth},eq=gamma={gamma}:brightness={lift},cas=0.4")


def grade(settings: Settings) -> str:
    """Cinematic colour grade for phone footage (comma-prefixed filters), or '' if switched off."""
    if not config(settings).get("grade"):
        return ""
    return look(settings)["grade"]


def letterbox(settings: Settings) -> str:
    """Black cinema bars at the top and bottom (filter, no leading comma), or '' for this look."""
    bars = look(settings)["bars"]
    if not bars:
        return ""
    return (f"drawbox=x=0:y=0:w=iw:h=ih*{bars}:color=black:t=fill,"
            f"drawbox=x=0:y=ih*(1-{bars}):w=iw:h=ih*{bars}:color=black:t=fill")


# Cut styles, rotated so the edit never repeats the same move twice in a row, and the sound that
# goes with each.
TRANSITIONS = ["zoomblur", "whip", "flash", "zoomblur", "glitch", "whip"]
TRANSITION_SOUND = {"zoomblur": "whoosh", "whip": "whip", "flash": "swoosh", "glitch": "glitch"}


# Overlapping transitions (FFmpeg xfade), rotated, with the sound for each.
XFADES = ["zoomin", "smoothleft", "circleopen", "pixelize", "slideup", "fadewhite", "radial", "smoothright",
          "hblur", "circleclose", "smoothup", "squeezeh"]
XFADE_SOUND = {"zoomin": "whoosh", "smoothleft": "whip", "smoothright": "whip", "smoothup": "zip",
               "circleopen": "swoosh", "circleclose": "swoosh", "pixelize": "glitch", "slideup": "zip",
               "fadewhite": "swoosh", "radial": "whoosh", "hblur": "whip", "squeezeh": "zip",
               "fadeblack": "rev_short", "dissolve": "swipe_soft", "fade": "swipe_soft", "wipeleft": "swoosh",
               "wiperight": "swoosh", "slideleft": "whip", "slideright": "whip"}


def xfade_style(i: int, settings: Settings | None = None) -> str:
    """The overlapping transition into segment i (i >= 1), from the video's look."""
    styles = (look(settings)["xfades"] if settings is not None else None) or XFADES
    return styles[(i - 1) % len(styles)]


def cut_sound(settings: Settings, i: int) -> str:
    """The sound for the cut into segment i, matching its transition."""
    if config(settings).get("transition") == "xfade":
        return XFADE_SOUND.get(xfade_style(i, settings), "whoosh")
    return TRANSITION_SOUND[transition_style(i)]


def transition_style(i: int) -> str:
    """The cut style into segment i."""
    return TRANSITIONS[i % len(TRANSITIONS)]


def transition(settings: Settings, d: float, W: int, H: int, i: int = 0) -> str:
    """The cut into segment i and the cut out of it, built into the segment (comma-prefixed filters),
    so the timeline does not change and captions stay in sync. Styles:
      zoomblur  pushed in, blurred and bright, settling in 0.2 s
      whip      fast sideways whip pan with motion blur
      flash     white flash
      glitch    RGB split and jitter
    The end of a segment matches the style of the cut into the next one."""
    if config(settings).get("transition") != "zoomblur" or d < 0.8:
        return ""  # "xfade" transitions are made when the segments are joined
    first = i == 0
    into, out_of = transition_style(i), transition_style(i + 1)
    e = d - 0.15  # the exit starts here
    # movement: zoom (zoomblur) or sideways offset (whip), entry and exit
    zin = "0.22*pow(max(0,1-t/0.2),2)" if into == "zoomblur" and not first else "0"
    zout = f"0.22*pow(max(0,(t-{e:.3f})/0.15),2)" if out_of == "zoomblur" else "0"
    xin = "pow(max(0,1-t/0.18),2)" if into == "whip" and not first else "0"
    xout = f"(-1)*pow(max(0,(t-{e:.3f})/0.15),2)" if out_of == "whip" else "0"
    k = f"(1.12+{zin}+{zout})" if "whip" in (into, out_of) else f"(1+{zin}+{zout})"
    x = f"(iw-ow)/2+(iw-ow)/2*({xin}+{xout})"
    f = (f",scale=w='trunc({W}*{k}/2)*2':h='trunc({H}*{k}/2)*2':eval=frame,"
         f"crop={W}:{H}:x='{x}':y='(ih-oh)/2',setsar=1")
    if into == "zoomblur" and not first:
        f += ",gblur=sigma=16:steps=2:enable='lt(t,0.09)'"
    if out_of == "zoomblur":
        f += f",gblur=sigma=16:steps=2:enable='gt(t,{d - 0.07:.3f})'"
    if into == "whip" and not first:
        f += ",gblur=sigma=45:sigmaV=0.5:steps=2:enable='lt(t,0.12)'"
    if out_of == "whip":
        f += f",gblur=sigma=45:sigmaV=0.5:steps=2:enable='gt(t,{d - 0.1:.3f})'"
    if into == "glitch" and not first:
        f += (",rgbashift=rh=-26:bh=26:gv=8:enable='lt(t,0.16)',"
              f"crop={W - 40}:{H - 40}:x='20+18*sin(t*190)*lt(t,0.16)':y='20+12*cos(t*230)*lt(t,0.16)',"
              f"scale={W}:{H},setsar=1")
    if out_of == "glitch":
        f += f",rgbashift=rh=26:bh=-26:enable='gt(t,{d - 0.1:.3f})'"
    if into == "flash" and not first:
        f += ",fade=t=in:st=0:d=0.14:color=white"
    if out_of == "flash":
        f += f",fade=t=out:st={d - 0.06:.3f}:d=0.06:color=white"
    if into in ("zoomblur", "whip") and not first:
        f += ",eq=brightness='0.2*max(0,1-t/0.12)':eval=frame"
    return f


def word_punches(words: list[tuple[float, float, str]], spans: list[tuple[float, float]],
                 gap: float = 1.6) -> list[float]:
    """Times to snap-zoom: emphasis words (numbers, money, warnings, KEYWORDS) that fall inside the
    given (start, end) spans of talking shots, clear of the cuts and at least `gap` seconds apart."""
    out: list[float] = []
    for s0, _, w in words:
        if not (emphasis(w) or warning(w)):
            continue
        if not any(a + 0.35 <= s0 <= b - 0.6 for a, b in spans):
            continue
        if out and s0 - out[-1] < gap:
            continue
        out.append(round(s0, 3))
    return out


def punch_filter(times: list[float], spans: list[tuple[float, float]], W: int, H: int, amount: float = 0.13) -> str:
    """Comma-prefixed scale+crop that snaps in by `amount` at each time and eases back out before the
    shot ends."""
    if not times:
        return ""
    terms = []
    for t0 in times:
        end = min(t0 + 1.2, next(b for a, b in spans if a <= t0 <= b) - 0.15)
        terms.append(f"min(1,max(0,(t-{t0})/0.07))*min(1,max(0,({end:.3f}-t)/0.15))")
    k = f"(1+{amount}*({'+'.join(terms)}))"
    return (f",scale=w='trunc({W}*{k}/2)*2':h='trunc({H}*{k}/2)*2':eval=frame,"
            f"crop={W}:{H}:x='(iw-ow)/2':y='(ih-oh)*0.35',setsar=1")


CAMERA_MOVES = ["push", "drift_right", "pull", "drift_left", "rise", "push_fast"]


def camera_move(i: int) -> str:
    """The camera move for shot i: they rotate so no two shots in a row move the same way."""
    return CAMERA_MOVES[i % len(CAMERA_MOVES)]


def camera(settings: Settings, W: int, H: int, d: float, i: int, base: float = 1.0) -> str:
    """A cinematic virtual camera over a shot (comma-prefixed): an eased push-in, pull-out, sideways
    drift or rise, chosen per shot, with a gentle handheld sway on top. `base` is the starting zoom
    (e.g. a tighter punch-in framing). Off when video.effects.camera is false."""
    if not config(settings).get("camera", True):
        return ""
    move = camera_move(i)
    d = max(d, 0.5) / look(settings)["camera"] if look(settings)["camera"] < 1 else max(d, 0.5)
    sway = look(settings)["camera"]
    e = f"(st(0,min(1,max(0,t/{d:.3f})));ld(0)*ld(0)*(3-2*ld(0)))"  # smoothstep ease in and out
    zb = max(base, 1.06)
    z = {"push": f"{zb}+0.09*{e}", "pull": f"{zb + 0.09}-0.09*{e}", "push_fast": f"{zb}+0.16*{e}",
         "rise": f"{zb + 0.03}+0.05*{e}"}.get(move, f"{zb + 0.04}")
    xf = {"drift_right": f"0.15+0.7*{e}", "drift_left": f"0.85-0.7*{e}"}.get(move, "0.5")
    yf = f"0.6-0.35*{e}" if move == "rise" else "0.35"
    sway_x = f"{sway:.2f}*(3*sin(t*1.1)+2*sin(t*2.3+1))"
    sway_y = f"{sway:.2f}*(3*sin(t*0.9+2)+1.5*sin(t*2.9))"
    return (f",scale=w='trunc({W}*({z})/2)*2':h='trunc({H}*({z})/2)*2':eval=frame,"
            f"crop={W}:{H}:x='max(0,min(iw-ow,(iw-ow)*({xf})+{sway_x}))'"
            f":y='max(0,min(ih-oh,(ih-oh)*({yf})+{sway_y}))',setsar=1")


def camera_drift(i: int) -> float:
    """Which way the background slides behind you for shot i (parallax): -1, 0 or 1."""
    return {"drift_right": 1.0, "drift_left": -1.0, "push": 0.5, "pull": -0.5, "push_fast": 0.6}.get(camera_move(i), 0.0)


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


# Cinematic variations made from the pack with FFmpeg, so repeated moves don't all sound the same:
# name -> (source sound, audio filter)
SFX_VARIANTS = {
    "whip": ("whoosh", "asetrate=48000*1.45,aresample=48000,highpass=f=300,atrim=0:0.55"),  # fast whip pan
    "swoosh": ("whoosh", "asetrate=48000*0.8,aresample=48000,lowpass=f=6000"),             # deeper swoosh
    "suck": ("whoosh", "areverse,afade=t=in:d=0.4"),                     # reverse whoosh into a reveal
    "boom": ("impact", "asetrate=48000*0.72,aresample=48000,lowpass=f=900,volume=1.8"),   # sub boom
    "hit": ("impact", "atrim=0:0.7,afade=t=out:st=0.4:d=0.3,highpass=f=80"),              # short punch
    "sparkle": ("ding", "asetrate=48000*1.5,aresample=48000,atrim=0:0.9,afade=t=out:st=0.5:d=0.4"),
}


def make_sfx_variants(settings: Settings) -> list[Path]:
    """Build the variations above next to the pack files (once)."""
    folder = settings.assets_dir / "sfx"
    made = []
    for name, (src, flt) in SFX_VARIANTS.items():
        dest, source = folder / f"{name}.mp3", folder / f"{src}.mp3"
        if source.exists() and not dest.exists():
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(source), "-af", f"aresample=48000,{flt}",
                            "-ar", "48000", str(dest)], check=True)
        if dest.exists():
            made.append(dest)
    return made




def sfx_events(starts: list[float], has_headline: list[bool], total: float,
               cutaway: list[bool] | None = None, kinds: list[str] | None = None,
               titled: list[bool] | None = None, cut_sounds: list[str] | None = None,
               lead: float = 0.12) -> list[tuple[str, float]]:
    """Sound design, one sound for every move:
      the hook          impact
      every cut         a whoosh, whip or swoosh (rotated) just before the cut
      photo / image     camera shutter as it appears, a punch hit when its glowing title lands
      ring (big number) reverse whoosh sucking into the cut, a sub boom as the ring lands and shakes
      headline / badge  pop
      the end           ding
    kinds: per scene 'avatar', 'image', 'ring', 'screen' or 'broll' (older callers pass only cutaway)."""
    kinds = kinds or ["broll" if cutaway and cutaway[k] else "avatar" for k in range(len(starts))]
    titled = titled or [False] * len(starts)
    events = [("impact", 0.0)]
    for k, t in enumerate(starts):
        kind = kinds[k]
        if k > 0:
            if kind == "ring":
                events.append(("suck", max(0.0, t - 0.82)))
            else:
                name = cut_sounds[k] if cut_sounds else TRANSITION_SOUND[transition_style(k)]
                events.append((name, max(0.0, t - lead)))
        if kind == "ring":
            events.append(("boom", t + 0.38))
            events.append(("subdrop", t + 0.38))
        elif kind in ("image", "broll") and k > 0:
            events.append(("click", t + 0.03))
            if titled[k]:
                events.append(("hit", t + 0.2))
        if has_headline[k]:
            events.append(("pop", t + 0.08))
    events.append(("sparkle", max(0.0, total - 2.4)))
    events.append(("ding", max(0.0, total - 1.2)))
    return events


# Relative loudness and longest play time (seconds) per sound.
SFX_MIX = {"click": (0.7, 0.5), "whoosh": (0.45, 0.9), "whip": (0.45, 0.6), "swoosh": (0.45, 0.8),
           "zip": (0.4, 0.6), "suck": (0.5, 1.2), "boom": (0.75, 2.5), "subdrop": (0.6, 1.8),
           "hit": (0.6, 1.0), "sparkle": (0.35, 1.4), "pop": (0.45, 0.5), "impact": (0.75, 3.0),
           "riser": (0.5, 2.2), "ding": (0.55, 2.5), "typing": (0.3, 9.0), "money": (0.5, 1.5),
           "glitch": (0.4, 0.8), "punch": (0.4, 0.6),
           "countup": (0.45, 1.2), "tick": (0.5, 0.4), "news_hit": (0.75, 2.0), "news_sting": (0.6, 2.0),
           "ticker": (0.3, 1.2), "alert": (0.5, 1.0), "wrong": (0.5, 0.8), "right": (0.5, 0.8),
           "swipe_soft": (0.35, 0.5), "rev_short": (0.4, 0.6), "rev_long": (0.45, 2.2), "slam": (0.7, 2.5),
           "braam": (0.65, 3.0), "thunder": (0.55, 3.0), "bass_hit": (0.6, 1.5), "rumble": (0.45, 2.5),
           "shimmer": (0.3, 1.0), "appear": (0.4, 0.8), "materialise": (0.4, 1.0), "marker": (0.35, 0.6),
           "number_land": (0.5, 0.8), "riser1": (0.45, 1.1), "riser4": (0.4, 4.0), "faller": (0.4, 2.0),
           "sting_min": (0.45, 1.6), "success": (0.45, 1.2), "coin": (0.45, 1.0)}
# Big hits get a short cinematic reverb tail.
REVERB = {"slam", "braam", "thunder", "news_hit", "boom", "impact", "hit", "bass_hit", "punch"}


def sfx_mix(events: list[tuple], settings: Settings) -> tuple[list[str], str, int] | None:
    """Inputs and an audio filter that mixes the events into one track labelled [sfx]
    (None when there are no sound files to play). An event is (name, seconds) or (name, seconds, pan),
    pan from -1 (left) to 1 (right), e.g. to follow a graphic across the screen."""
    events = [(e[0], float(e[1]), float(e[2]) if len(e) > 2 else 0.0) for e in events if sfx_file(e[0], settings)]
    if not events:
        return None
    names = sorted({n for n, _, _ in events})
    inputs, index = [], {}
    for n in names:
        index[n] = len(inputs) // 2
        inputs += ["-i", str(sfx_file(n, settings).resolve())]
    vol = float(config(settings).get("sfx_volume", 0.6))
    uses = {n: sum(1 for e, _, _ in events if e == n) for n in names}
    parts, labels, used = [], [], {n: 0 for n in names}
    for n in names:
        outs = "".join(f"[{n}{k}]" for k in range(uses[n]))
        parts.append(f"[IN{index[n]}]aresample=48000,aformat=channel_layouts=stereo,asplit={uses[n]}{outs}"
                     if uses[n] > 1 else f"[IN{index[n]}]aresample=48000,aformat=channel_layouts=stereo{outs}")
    for k, (n, t, pan) in enumerate(events):
        lab = f"{n}{used[n]}"
        used[n] += 1
        ms = int(max(0.0, t) * 1000)
        gain, maxlen = SFX_MIX.get(n, (1.0, 2.5))
        verb = ",aecho=0.8:0.6:70|140:0.25|0.15" if n in REVERB else ""
        p = max(-1.0, min(1.0, pan))
        left, right = math.cos((p + 1) * math.pi / 4) * math.sqrt(2), math.sin((p + 1) * math.pi / 4) * math.sqrt(2)
        stereo = f",pan=stereo|c0={left:.3f}*c0|c1={right:.3f}*c1" if abs(p) > 0.05 else ""
        tail = 0.6 if verb else 0.0
        parts.append(f"[{lab}]atrim=0:{maxlen},afade=t=out:st={max(0, maxlen - 0.3)}:d=0.3{verb}{stereo},"
                     f"apad=pad_dur={tail},adelay={ms}|{ms},volume={vol * gain}[e{k}]")
        labels.append(f"[e{k}]")
    parts.append(f"{''.join(labels)}amix=inputs={len(labels)}:normalize=0:duration=longest[sfx]")
    return inputs, ";".join(parts), len(names)
