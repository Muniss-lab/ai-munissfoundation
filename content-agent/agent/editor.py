"""Step 4: edit the final video with FFmpeg.

For each scene the editor builds a segment:
  avatar -> you talking, full frame
  broll  -> stock/your B-roll full frame, your voice continues underneath
  screen -> your screen recording, you in a corner bubble, your voice continues
then adds on-screen headlines, joins the segments, burns in captions and mixes background music.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from . import effects, motion
from . import graphics as graphics_mod
from .broll import fetch_broll
from .media import duration, run_ffmpeg, size
from .models import Scene, VideoPlan, Visual
from .settings import Settings

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
# Intermediate files are kept near-lossless so quality is only lost once, in the final encode.
ENCODE = ["-c:v", "libx264", "-preset", "fast", "-crf", "12", "-pix_fmt", "yuv420p", "-r", "30",
          "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2"]
# The final video: high quality for Instagram / YouTube (they re-compress, so start clean).
FINAL_ENCODE = ["-c:v", "libx264", "-preset", "slower", "-crf", "15", "-tune", "film", "-profile:v", "high",
                "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
                "-r", "30", "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2"]


# Segments keep uncompressed sound, so each one's sound is exactly as long as its picture (AAC adds
# padding that shifts every later cut by a few milliseconds).
SEGMENT_ENCODE = [*ENCODE[:ENCODE.index("-c:a")], "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2"]


def edit_video(plan: VideoPlan, settings: Settings, work: Path,
               avatar_clips: list[Path | None], audio: list[Path] | None,
               word_times: list[tuple[float, float, str]] | None = None,
               overlays: list[dict] | None = None,
               extra_sfx: list[tuple[str, float]] | None = None,
               stickers: list[dict] | None = None) -> Path:
    """word_times: (start, end, word) on the final timeline, e.g. from a transcript of your own
    recording; captions then follow your actual speech instead of being spread evenly.
    overlays: motion-graphic text on the final timeline (see motion.py).
    extra_sfx: more sounds as (name, seconds), e.g. ("riser", 12.5) or ("typing", 20.0).
    stickers: animated motion graphics on the final timeline (icons, counters, stamps, arrows...;
    see graphics.py); each plays its own sound."""
    vertical = settings.video.get("orientation", "vertical") != "horizontal"
    W, H = (1080, 1920) if vertical else (1920, 1080)
    seg_dir = work / "segments"
    seg_dir.mkdir(parents=True, exist_ok=True)

    xfade = effects.config(settings).get("transition") == "xfade"
    segments, durations = [], []
    for i, scene in enumerate(plan.scenes):
        clip = avatar_clips[i]
        voice = clip if clip is not None else audio[i]  # audio source for this scene
        d = frame_exact(duration(voice))
        seg = seg_dir / f"seg_{i:02d}.mkv"  # PCM sound: no AAC padding, exact length
        _build_segment(scene, clip, voice, d, seg, W, H, settings, work, i)
        segments.append(seg)
        durations.append(d)

    joined = work / "joined.mp4"
    # Join with filters (not stream copy): each segment's sound and picture are exactly the same length,
    # so the voice can't drift away from the lips over many cuts. The sound is simply joined end to end;
    # the picture is joined with overlapping transitions (xfade) or plain cuts.
    n = len(segments)
    inputs = [x for p in segments for x in ("-i", str(p))]
    td = float(effects.config(settings).get("transition_secs", 0.3))
    graph = ["".join(f"[{k}:a]" for k in range(n)) + f"concat=n={n}:v=0:a=1[a]"]
    if xfade and n > 1 and min(durations) > 2 * td:
        # Each shot (but the last) is held on its last frame for `td` seconds; the next shot then
        # starts exactly at the cut, blending over the held frame. So the total length and every cut
        # time stay the same and the sound stays in sync.
        for k in range(n):
            hold = f",tpad=stop_mode=clone:stop_duration={td}" if k < n - 1 else ""
            graph.append(f"[{k}:v]fps=30,format=yuv420p,settb=AVTB{hold}[s{k}]")
        prev, cut = "[s0]", 0.0
        for k in range(1, n):
            cut += durations[k - 1]
            graph.append(f"{prev}[s{k}]xfade=transition={effects.xfade_style(k, settings)}:duration={td}"
                         f":offset={cut:.4f}[x{k}]")
            prev = f"[x{k}]"
        graph.append(f"{prev}null[v]")
    else:
        graph.append("".join(f"[{k}:v]" for k in range(n)) + f"concat=n={n}:v=1:a=0[v]")
    run_ffmpeg([*inputs, "-filter_complex", ";".join(graph), "-map", "[v]", "-map", "[a]",
                *ENCODE, str(joined)])

    subs = work / "captions.ass"
    n_words = settings.video.get("caption_words", 4)
    chunks = (_timed_chunks(word_times, n_words) if word_times
              else _caption_chunks(plan, durations, n_words))
    subs.write_text(effects.ass_captions(chunks, settings, W, H), encoding="utf-8")
    starts = [sum(durations[:k]) for k in range(len(durations))]
    if effects.config(settings).get("sfx"):
        effects.make_sfx_variants(settings)  # only fills in sounds you don't have files for
        events = effects.sfx_events(starts, [bool(s.on_screen_text) for s in plan.scenes], sum(durations),
                                    [s.visual != Visual.avatar for s in plan.scenes],
                                    [_kind(s) for s in plan.scenes],
                                    [_kind(s) == "image" and bool((s.broll_query or "").split("|")[-1])
                                     for s in plan.scenes],
                                    [effects.cut_sound(settings, k) for k in range(len(plan.scenes))],
                                    lead=0.05 if xfade else 0.12)
    else:
        events = []
    events += [(n, float(at)) for n, at in (extra_sfx or [])]
    if effects.config(settings).get("sfx"):
        events += graphics_mod.sound_events(stickers or [])
    final = work / "final.mp4"
    graphics = motion.overlay_filters(overlays or [], settings, W, H, work)
    if word_times and effects.config(settings).get("word_punch"):
        # snap-zoom on key words in the talking shots, each with a light impact
        spans = [(starts[k], starts[k] + durations[k]) for k, s in enumerate(plan.scenes) if _kind(s) == "avatar"]
        punches = effects.word_punches(word_times, spans)
        graphics = effects.punch_filter(punches, spans, W, H) + graphics
        events += [("punch", t) for t in punches]
    footer = motion.footer_filters(settings, W, H, work)
    _finish(joined, subs, final, settings, W, sum(durations), events, graphics, starts[1:], footer,
            stickers or [], work)
    return final


def _music_sections(settings: Settings, total: float) -> list[tuple[float, Path, float, float]]:
    """(start on the timeline, file, start point in the track, gain) for each music section.
    settings.video.music_sections: [{"at": 0, "file": "Hitman.mp3", "from": 60}, {"at": 19.4, ...}]
    or else the single track settings.video.music from music_start."""
    folder = settings.assets_dir / "music"
    raw = settings.video.get("music_sections")
    if not raw and settings.video.get("music"):
        raw = [{"at": 0, "file": settings.video["music"], "from": settings.video.get("music_start", 0)}]
    out = []
    for sec in raw or []:
        path = folder / sec["file"]
        if path.exists() and float(sec.get("at", 0)) < total:
            out.append((float(sec.get("at", 0)), path, float(sec.get("from", 0) or 0), float(sec.get("gain", 1))))
    return sorted(out, key=lambda x: x[0])


def frame_exact(seconds: float, fps: int = 30) -> float:
    """A length rounded to whole video frames, so sound and picture can be cut to exactly the same length."""
    return round(seconds * fps) / fps


def _background(scene: Scene, settings: Settings) -> Path:
    """The scene's background image: a path, a file in assets/backgrounds/, or 'brand:<variant>' for a
    white backdrop in your brand colours (rings, waves or panels), made on the fly."""
    name = scene.background or ""
    if name.startswith("brand:"):
        out = settings.assets_dir / "backgrounds" / f"brand-{name[6:]}.png"
        if not out.exists():
            out.parent.mkdir(parents=True, exist_ok=True)
            motion.brand_backdrop(name[6:], out, settings)
        return out
    bg = Path(name)
    return bg if bg.is_absolute() else settings.assets_dir / "backgrounds" / bg


def _kind(scene: Scene) -> str:
    q = scene.broll_query or ""
    if scene.visual == Visual.broll:
        return ("ring" if q.startswith("ring:") else
                "image" if q.startswith(("img:", "leader:", "logos:")) else "broll")
    return "screen" if scene.visual == Visual.screen and scene.screen_asset else "avatar"


def _cutaway(query: str, settings: Settings, out: Path, d: float) -> Path:
    """B-roll for a scene. Besides stock-footage search words, two built-in kinds:
      img:<image>|<move>|<title>   a still (e.g. AI-made) as a moving cinematic shot; move is
                                   in/out/left/right/snap; image is a path or a file in assets/images/
      ring:<text>|<label>          big number or word in a glowing ring, with a camera jolt
      logos:<title>|<a.png,b.png>  a wall of company logos (files in assets/logos/), with a no-affiliation note
      leader:<photo>|<name>|<role>|<credit>   a real, well-known person's licensed photo as a
                                   documentary name card (never an AI image of a real person)
      clip:<video>                 a ready-made clip (e.g. an animated demo), shown as it is"""
    if query.startswith("clip:"):
        return Path(query[5:])
    if query.startswith("img:"):
        name, move, title = (query[4:].split("|") + ["", ""])[:3]
        image = Path(name)
        if not image.is_absolute():
            image = settings.assets_dir / "images" / (name if image.suffix else f"{name}.png")
        return motion.image_scene(image, d + 0.5, out, settings, move or "in", title or None)
    if query.startswith("logos:"):
        title, files = (query[6:].split("|") + [""])[:2]
        paths = [Path(f) if Path(f).is_absolute() else settings.assets_dir / "logos" / f
                 for f in files.split(",") if f]
        return motion.logo_wall_scene(paths, title, d + 0.5, out, settings)
    if query.startswith("leader:"):
        photo, name, role, credit = (query[7:].split("|") + ["", "", ""])[:4]
        image = Path(photo)
        if not image.is_absolute():
            image = settings.assets_dir / "images" / photo
        return motion.leader_scene(image, d + 0.5, out, settings, name, role, credit)
    if query.startswith("ring:"):
        text, label = (query[5:].split("|") + [""])[:2]
        return motion.ring_scene(text, label, d + 0.5, out, settings)
    return fetch_broll(query, settings, out, d)


def _build_segment(scene: Scene, clip: Path | None, voice: Path, d: float, out: Path,
                   W: int, H: int, settings: Settings, work: Path, i: int) -> None:
    fill = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1"
    light = bool(scene.background) and motion.is_light(_background(scene, settings))
    headline = _headline(scene, work, i, W, H, settings, light)
    # zoom punch / flash (louder style) and the zoom-blur transition at both ends of every cut
    entry = effects.entry(settings, W, H) + effects.transition(settings, d, W, H, i)
    grade = effects.grade(settings)

    if scene.visual == Visual.avatar and scene.background and clip is not None:
        # Cut you out of your room and stand you in front of the background image.
        bg = _background(scene, settings)
        mask = work / f"mask_{i:02d}.mp4"
        if not mask.exists():
            py = settings.video.get("cutout_python") or sys.executable
            subprocess.run([py, "-m", "agent.cutout", str(clip.resolve()), str(mask.resolve()),
                            str((settings.assets_dir / "models").resolve())],
                           cwd=Path(__file__).resolve().parent.parent, check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        clip = motion.presenter_scene(clip, mask, bg, d, work / f"presenter_{i:02d}.mp4", settings, W, H,
                                      drift=effects.camera_drift(i))
        grade = ""  # already graded

    if scene.visual == Visual.avatar or (scene.visual == Visual.screen and not scene.screen_asset):
        inputs = ["-i", str(clip)]
        # Fast-paced style: every other talking shot is a tighter "punch-in" framing; every shot gets
        # its own cinematic camera move (push, drift, pull, rise) with a handheld sway.
        zoom = float(settings.video.get("punch_in_zoom", 1.0))
        base = zoom if zoom > 1 and i % 2 == 1 else 1.0
        punch = effects.camera(settings, W, H, d, i, base)
        if not punch and base > 1:
            punch = f",crop=iw/{zoom}:ih/{zoom},scale={W}:{H}"
        beauty = effects.beauty(settings) if scene.visual == Visual.avatar and grade else ""
        graph = f"[0:v]{fill}{beauty}{punch}{grade}{entry}{headline}[v]"
        amap = "0:a"
    elif scene.visual == Visual.broll:
        broll = _cutaway(scene.broll_query or scene.text[:40], settings, work / f"broll_{i:02d}.mp4", d)
        inputs = ["-stream_loop", "-1", "-i", str(broll), "-i", str(voice)]
        bw, bh = size(broll)
        if bw / bh > 1.2 * W / H:
            # A wide clip in a tall frame: cropping would cut out the action (e.g. a handshake), so show
            # the whole clip, a little enlarged, over a blurred, darkened copy of itself.
            fit = f"scale={int(W * 1.25)}:-2,crop={W}:ih"
            graph = (f"[0:v]split[a][b];[a]{fill},boxblur=30:2,eq=brightness=-0.15[bg];"
                     f"[b]{fit}[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1{entry}{headline}[v]")
        else:
            # a ready-made clip keeps its own framing: no camera move that could crop its text
            move = "" if (scene.broll_query or "").startswith("clip:") else effects.camera(settings, W, H, d, i)
            graph = f"[0:v]{fill}{move}{entry}{headline}[v]"
        amap = "1:a"
    else:  # screen recording + you in a corner bubble
        screen = settings.assets_dir / "screen" / scene.screen_asset
        b = int(min(W, H) * 0.34)  # bubble size
        side = min(W, H)
        # Square crop of the avatar frame around the face (upper-middle of the frame).
        cx, cy = (W - side) // 2, int((H - side) * 0.25)
        # A recording longer than the scene is sped up to fit (up to 3x), so viewers see it finish;
        # a shorter one loops.
        length = duration(screen)
        fit = d / length if length > d else 1.0
        if fit >= 1 / 3 and fit < 1:
            inputs, speed = ["-i", str(screen), "-i", str(clip)], f"setpts={fit:.4f}*PTS,"
        else:
            inputs, speed = ["-stream_loop", "-1", "-i", str(screen), "-i", str(clip)], ""
        if H > W:
            # Vertical: the screen sits in a box between the headline (top) and the captions and
            # your bubble (bottom), so nothing covers what the screen is showing.
            bars = effects.look(settings)["bars"]  # keep the screen clear of the cinema bars and badge
            bw, bh, by = int(W * 0.9) // 2 * 2, int(H * (0.52 - bars)) // 2 * 2, int(H * (0.165 + bars))
            screen_graph = (f"[0:v]{speed}scale={bw}:{bh}:force_original_aspect_ratio=decrease,"
                            f"pad={W}:{H}:(ow-iw)/2:{by}+({bh}-ih)/2:color={effects.brand(settings)['dark']},setsar=1[bg];")
        else:
            screen_graph = (f"[0:v]{speed}scale={W}:{H}:force_original_aspect_ratio=decrease,"
                            f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color={effects.brand(settings)['dark']},setsar=1[bg];")
        graph = (
            screen_graph +
            f"[1:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
            f"crop={side}:{side}:{cx}:{cy}{grade},scale={b}:{b},pad={b + 12}:{b + 12}:6:6:color={effects.brand(settings)['gold']}[me];"
            # bottom-right, below the captions and clear of the headline at the top
            f"[bg][me]overlay=W-w-40:H-h-{int(H * 0.09)}{entry}{headline}[v]"
        )
        amap = "1:a"

    frames = round(d * 30)
    # Exactly `frames` frames of picture and frames/30 s of sound: the sound keeps its own start
    # offset (padded with silence, never shifted) and is padded or trimmed at the end to match.
    run_ffmpeg([*inputs, "-filter_complex", graph, "-map", "[v]", "-map", amap,
                "-frames:v", str(frames), "-af", f"aresample=async=1:first_pts=0,apad,atrim=end={frames / 30:.6f},"
                f"afade=t=in:d=0.012,afade=t=out:st={max(0, frames / 30 - 0.015):.4f}:d=0.015",
                *SEGMENT_ENCODE, str(out)])


def _headline(scene: Scene, work: Path, i: int, W: int, H: int, settings: Settings,
              light: bool = False) -> str:
    """On-screen text, clean style: 'Step 2: One simple rule' becomes a gold-ringed STEP 2 badge with
    the title under it; other text is a bold title near the top. Text is read from files, so no
    escaping problems; expansion=none shows '%' literally."""
    if not scene.on_screen_text:
        return ""
    fx, brand = effects.config(settings), effects.brand(settings)
    badge, title = effects.split_badge(scene.on_screen_text)
    out = ""
    # Soft entrance: fade in and rise a little over 0.3 s (or the louder 'pop' if switched on).
    fade = "alpha='min(1,t/0.3)'"
    rise = "+28*max(0,1-t/0.3)"
    y0 = int(H * (0.085 + effects.look(settings)["bars"]))  # below the cinema bars, if any
    if badge:
        bf = work / f"badge_{i:02d}.txt"
        bf.write_text(badge)
        bs = int(W * 0.042)
        bw, bh = int(bs * (len(badge) * 0.68 + 2.2)), int(bs * 2.0)
        bx = (W - bw) // 2
        out += (f",drawbox=x={bx - 4}:y={y0 - 4}:w={bw + 8}:h={bh + 8}:color={brand['gold']}:t=fill"
                f",drawbox=x={bx}:y={y0}:w={bw}:h={bh}:color={brand['emerald']}:t=fill"
                f",drawtext=fontfile={effects.BADGE_FONT}:textfile={bf.resolve()}:expansion=none"
                f":fontcolor={brand['gold']}:fontsize={bs}:x=(w-text_w)/2:y={y0}+({bh}-text_h)/2")
        y0 += bh + int(H * 0.02)
    if title:
        f = work / f"headline_{i:02d}.txt"
        f.write_text(title)
        size = int(min(W * 0.07, W * 0.92 / max(1, len(title) * 0.55)))
        font = settings.video.get("headline_font_file") or effects.TITLE_FONT
        fs = effects.headline_size(size, settings) if fx.get("headline_pop") else str(size)
        # on a white background the title is dark emerald; elsewhere white with a soft shadow
        colour, shadow = (brand["dark"], "white@0.0") if light else (brand["white"], "black@0.55")
        out += (f",drawtext=fontfile={font}:textfile={f.resolve()}:expansion=none:fontcolor={colour}"
                f":fontsize={fs}:shadowcolor={shadow}:shadowx=0:shadowy={max(2, size // 14)}"
                f":borderw={max(1, size // 30)}:bordercolor={'white@0.0' if light else 'black@0.35'}"
                f":x=(w-text_w)/2:y='{y0}{rise}':{fade}"
                + (f":box=1:boxcolor=white@0.82:boxborderw={max(8, size // 3)}" if light else ""))
    return out


def _timed_chunks(words: list[tuple[float, float, str]], per: int) -> list[tuple[float, float, str]]:
    """Group timed words into captions: at most `per` words, breaking at pauses and sentence ends."""
    out, group = [], []
    for k, (start, end, w) in enumerate(words):
        group.append((start, end, w))
        nxt = words[k + 1][0] if k + 1 < len(words) else None
        if (len(group) >= per or nxt is None or nxt - end > 0.35 or w[-1:] in ".,?!"):
            out.append((group[0][0], max(group[-1][1], group[0][0] + 0.3), " ".join(x[2] for x in group)))
            group = []
    # Each caption stays until the next one starts (no flicker in short gaps).
    return [(s, max(e, out[i + 1][0]) if i + 1 < len(out) and out[i + 1][0] - e < 0.6 else e, t)
            for i, (s, e, t) in enumerate(out)]


def _caption_chunks(plan: VideoPlan, durations: list[float], words_per_caption: int
                    ) -> list[tuple[float, float, str]]:
    """Short word groups, timed proportionally within each scene."""
    out, t = [], 0.0
    for scene, d in zip(plan.scenes, durations):
        words = scene.text.split()
        start = t
        for k in range(0, len(words), words_per_caption):
            chunk = words[k:k + words_per_caption]
            end = start + d * len(chunk) / max(1, len(words))
            out.append((start, end, " ".join(chunk)))
            start = end
        t += d
    return out


def _finish(joined: Path, subs: Path, final: Path, settings: Settings, W: int, total: float,
            sfx_events: list[tuple[str, float]], graphics: str = "", cuts: list[float] | None = None,
            footer: str = "", stickers: list[dict] | None = None, work: Path | None = None) -> None:
    """Light leaks on the cuts, overlays, captions, brand bar and progress bar; then mix voice + music +
    sound effects."""
    inputs = ["-i", joined.name]
    graph = []
    src = "[0:v]"
    every = max(1, int(effects.config(settings).get("light_leak_every", 1)))
    cuts = [c for c in (cuts or []) if 0.2 < c < total - 0.5][::every]
    if cuts and effects.config(settings).get("light_leak"):
        # One light-leak image, faded in and out, laid over every cut ("screen"-style warm wash).
        leak = motion.light_leak_png(joined.parent / "leak.png", W, int(W * 16 / 9) if W < 1500 else 1080)
        inputs += ["-loop", "1", "-t", "0.6", "-i", leak.name]
        n = len(cuts)
        graph.append(f"[1:v]format=rgba,fade=t=in:d=0.15:alpha=1,fade=t=out:st=0.2:d=0.4:alpha=1,"
                     f"split={n}" + "".join(f"[l{k}]" for k in range(n)))
        for k, c in enumerate(cuts):
            graph.append(f"[l{k}]setpts=PTS-STARTPTS+{max(0.0, c - 0.15):.3f}/TB[lt{k}]")
            graph.append(f"{src}[lt{k}]overlay=0:0:eof_action=pass:format=auto[lk{k}]")
            src = f"[lk{k}]"
    if stickers:
        H = int(W * 16 / 9) if W < 1500 else 1080
        g_in, g_lines, g_out = graphics_mod.build(stickers, settings, W, H, work or joined.parent,
                                                  inputs.count("-i"))
        inputs += g_in
        graph.append(f"{src}null[gin]")
        graph += g_lines
        src = g_out
    box = effects.letterbox(settings)
    vchain = (f"{src}{graphics.lstrip(',')}{',' if graphics else ''}{box}{',' if box else ''}"
              f"subtitles={subs.name}{footer}")
    bar = effects.progress_bar(settings, total, W)
    if bar:
        bar_idx = inputs.count("-i")
        inputs += bar[0]
        graph.append(f"{vchain}[sv]")
        graph.append(f"[sv][{bar_idx}:v]{bar[1]}[v]")
    else:
        graph.append(f"{vchain}[v]")

    mixes = ["[voice]"]
    duck = effects.config(settings).get("music_duck", True)
    sections = _music_sections(settings, total)
    if sections:
        # Each section plays its own track (from its own start point) until the next one; the change
        # is quick (a "drop"), so a new part of the video feels new.
        parts = []
        for j, (at, path, offset, gain) in enumerate(sections):
            idx = inputs.count("-i")
            inputs += ["-stream_loop", "-1", "-ss", f"{offset}", "-i", str(path.resolve())]
            end = sections[j + 1][0] if j + 1 < len(sections) else total
            length = end - at + (0.25 if j + 1 < len(sections) else 0)
            fade_in = 0.8 if j == 0 else 0.12
            graph.append(f"[{idx}:a]aresample=48000,aformat=channel_layouts=stereo,atrim=0:{length:.3f},"
                         f"volume={gain},afade=t=in:d={fade_in},afade=t=out:st={max(0, length - 0.3):.3f}:d=0.3,"
                         f"adelay={int(at * 1000)}:all=1[ms{j}]")
            parts.append(f"[ms{j}]")
        vol = float(settings.video.get("music_volume", 0.12))
        # Make room for the voice: a gentle dip in the music where speech lives (1-4 kHz).
        shape = ("equalizer=f=2500:width_type=o:width=1.6:g=-5,"
                 f"afade=t=out:st={max(0, total - 1.8):.2f}:d=1.8")
        # Highs and lows: the music falls almost silent for a moment before each big line
        # (settings.video.music_dips: [{"at": 21.4, "dur": 0.9}]) and comes back on the hit.
        dips = [(float(x["at"]), float(x.get("dur", 0.8))) for x in settings.video.get("music_dips") or []]
        if dips:
            terms = "*".join(f"(1-0.88*min(1,max(0,(t-{a - d:.3f})/0.2))*lt(t,{a:.3f}))" for a, d in dips)
            shape += f",volume='{terms}':eval=frame"
        mix = (f"{''.join(parts)}amix=inputs={len(parts)}:normalize=0,{shape}" if len(parts) > 1
               else f"{parts[0]}{shape}")
        if duck:  # music dips a little while you speak and swells back in the pauses
            graph.append("[0:a]asplit=2[voice][key]")
            graph.append(f"{mix},volume={vol * 2.0}[m0];"
                         "[m0][key]sidechaincompress=threshold=0.05:ratio=3:attack=20:release=350:makeup=1[m]")
        else:
            graph.append(f"{mix},volume={vol}[m]")
        mixes.append("[m]")
    sfx = effects.sfx_mix(sfx_events, settings) if sfx_events else None
    if sfx:
        idx = inputs.count("-i")
        sfx_in, sfx_graph, n = sfx
        for k in range(n):
            sfx_graph = sfx_graph.replace(f"[IN{k}]", f"[{idx + k}:a]")
        inputs += sfx_in
        graph.append(sfx_graph)
        mixes.append("[sfx]")
    if not any(g.startswith("[0:a]asplit") for g in graph):
        graph.append("[0:a]anull[voice]")
    if len(mixes) > 1:
        # Mix, then level to the -14 LUFS that Reels/Shorts/YouTube play at, with no clipping.
        graph.append(f"{''.join(mixes)}amix=inputs={len(mixes)}:duration=first:normalize=0,"
                     "loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[a]")
        amap = "[a]"
    else:
        graph.append("[voice]anull[a]")
        amap = "[a]"
    run_ffmpeg([*inputs, "-filter_complex", ";".join(graph), "-map", "[v]", "-map", amap,
                *FINAL_ENCODE, "-t", f"{total:.3f}", "-movflags", "+faststart", final.name], cwd=joined.parent)
