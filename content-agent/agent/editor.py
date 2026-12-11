"""Step 4: edit the final video with FFmpeg.

For each scene the editor builds a segment:
  avatar -> you talking, full frame
  broll  -> stock/your B-roll full frame, your voice continues underneath
  screen -> your screen recording, you in a corner bubble, your voice continues
then adds on-screen headlines, joins the segments, burns in captions and mixes background music.
"""
from __future__ import annotations

from pathlib import Path

from . import effects
from .broll import fetch_broll
from .media import duration, run_ffmpeg, size
from .models import Scene, VideoPlan, Visual
from .settings import Settings

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
ENCODE = ["-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", "-r", "30",
          "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2"]


def edit_video(plan: VideoPlan, settings: Settings, work: Path,
               avatar_clips: list[Path | None], audio: list[Path] | None,
               word_times: list[tuple[float, float, str]] | None = None) -> Path:
    """word_times: (start, end, word) on the final timeline, e.g. from a transcript of your own
    recording; captions then follow your actual speech instead of being spread evenly."""
    vertical = settings.video.get("orientation", "vertical") != "horizontal"
    W, H = (1080, 1920) if vertical else (1920, 1080)
    seg_dir = work / "segments"
    seg_dir.mkdir(parents=True, exist_ok=True)

    segments, durations = [], []
    for i, scene in enumerate(plan.scenes):
        clip = avatar_clips[i]
        voice = clip if clip is not None else audio[i]  # audio source for this scene
        d = duration(voice)
        seg = seg_dir / f"seg_{i:02d}.mp4"
        _build_segment(scene, clip, voice, d, seg, W, H, settings, work, i)
        segments.append(seg)
        durations.append(d)

    joined = work / "joined.mp4"
    concat_list = work / "segments.txt"
    concat_list.write_text("".join(f"file '{p.resolve()}'\n" for p in segments))
    run_ffmpeg(["-f", "concat", "-safe", "0", "-i", str(concat_list), "-c", "copy", str(joined)])

    subs = work / "captions.ass"
    n_words = settings.video.get("caption_words", 4)
    chunks = (_timed_chunks(word_times, n_words) if word_times
              else _caption_chunks(plan, durations, n_words))
    subs.write_text(effects.ass_captions(chunks, settings, W, H), encoding="utf-8")
    starts = [sum(durations[:k]) for k in range(len(durations))]
    events = (effects.sfx_events(starts, [bool(s.on_screen_text) for s in plan.scenes], sum(durations))
              if effects.config(settings).get("sfx") else [])
    final = work / "final.mp4"
    _finish(joined, subs, final, settings, W, sum(durations), events)
    return final


def _build_segment(scene: Scene, clip: Path | None, voice: Path, d: float, out: Path,
                   W: int, H: int, settings: Settings, work: Path, i: int) -> None:
    fill = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1"
    headline = _headline(scene, work, i, W, H, settings)
    entry = effects.entry(settings, W, H)  # zoom punch + flash at the start of every cut

    if scene.visual == Visual.avatar or (scene.visual == Visual.screen and not scene.screen_asset):
        inputs = ["-i", str(clip)]
        # Fast-paced style: every other talking shot is a tighter "punch-in" framing.
        zoom = float(settings.video.get("punch_in_zoom", 1.0))
        punch = f",crop=iw/{zoom}:ih/{zoom},scale={W}:{H}" if zoom > 1 and i % 2 == 1 else ""
        graph = f"[0:v]{fill}{punch}{entry}{headline}[v]"
        amap = "0:a"
    elif scene.visual == Visual.broll:
        broll = fetch_broll(scene.broll_query or scene.text[:40], settings,
                            work / f"broll_{i:02d}.mp4", d)
        inputs = ["-stream_loop", "-1", "-i", str(broll), "-i", str(voice)]
        bw, bh = size(broll)
        if bw / bh > 1.2 * W / H:
            # A wide clip in a tall frame: cropping would cut out the action (e.g. a handshake), so show
            # the whole clip, a little enlarged, over a blurred, darkened copy of itself.
            fit = f"scale={int(W * 1.25)}:-2,crop={W}:ih"
            graph = (f"[0:v]split[a][b];[a]{fill},boxblur=30:2,eq=brightness=-0.15[bg];"
                     f"[b]{fit}[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1{entry}{headline}[v]")
        else:
            graph = f"[0:v]{fill}{entry}{headline}[v]"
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
            bw, bh, by = int(W * 0.9) // 2 * 2, int(H * 0.52) // 2 * 2, int(H * 0.165)
            screen_graph = (f"[0:v]{speed}scale={bw}:{bh}:force_original_aspect_ratio=decrease,"
                            f"pad={W}:{H}:(ow-iw)/2:{by}+({bh}-ih)/2:color={effects.brand(settings)['dark']},setsar=1[bg];")
        else:
            screen_graph = (f"[0:v]{speed}scale={W}:{H}:force_original_aspect_ratio=decrease,"
                            f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color={effects.brand(settings)['dark']},setsar=1[bg];")
        graph = (
            screen_graph +
            f"[1:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
            f"crop={side}:{side}:{cx}:{cy},scale={b}:{b},pad={b + 12}:{b + 12}:6:6:color={effects.brand(settings)['gold']}[me];"
            # bottom-right, below the captions and clear of the headline at the top
            f"[bg][me]overlay=W-w-40:H-h-60{entry}{headline}[v]"
        )
        amap = "1:a"

    run_ffmpeg([*inputs, "-filter_complex", graph, "-map", "[v]", "-map", amap,
                "-t", f"{d:.3f}", *ENCODE, str(out)])


def _headline(scene: Scene, work: Path, i: int, W: int, H: int, settings: Settings) -> str:
    """drawtext filter for the scene's on-screen text (read from a file to avoid escaping issues)."""
    if not scene.on_screen_text:
        return ""
    font = settings.video.get("headline_font_file") or FONT
    f = work / f"headline_{i:02d}.txt"
    f.write_text(scene.on_screen_text)
    # Shrink long headlines so they stay inside the frame.
    size = int(min(W * 0.06, W * 0.9 / max(1, len(scene.on_screen_text) * 0.6)))
    # expansion=none: show "%" literally (otherwise "40%" is parsed as a format code and dropped).
    return (f",drawtext=fontfile={font}:textfile={f.resolve()}:expansion=none:fontcolor=white:fontsize={effects.headline_size(size, settings)}"
            f":box=1:boxcolor={effects.brand(settings)['emerald']}@0.92:boxborderw={size // 3}:x=(w-text_w)/2:y=h*0.14")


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
            sfx_events: list[tuple[str, float]]) -> None:
    """Burn in captions, add the progress bar, and mix voice + music + sound effects."""
    inputs = ["-i", joined.name]
    vchain = f"[0:v]subtitles={subs.name}"
    bar = effects.progress_bar(settings, total, W)
    graph = []
    if bar:
        inputs += bar[0]
        graph.append(f"{vchain}[sv]")
        graph.append(f"[sv][1:v]{bar[1]}[v]")
    else:
        graph.append(f"{vchain}[v]")

    mixes = ["[0:a]"]
    music = settings.video.get("music")
    music_path = (settings.assets_dir / "music" / music) if music else None
    if music_path and music_path.exists():
        idx = inputs.count("-i")
        inputs += ["-stream_loop", "-1", "-i", str(music_path.resolve())]
        graph.append(f"[{idx}:a]volume={settings.video.get('music_volume', 0.12)}[m]")
        mixes.append("[m]")
    if sfx_events:
        idx = inputs.count("-i")
        sfx_in, sfx_graph, n = effects.sfx_mix(sfx_events, settings)
        for k in range(n):
            sfx_graph = sfx_graph.replace(f"[IN{k}]", f"[{idx + k}:a]")
        inputs += sfx_in
        graph.append(sfx_graph)
        mixes.append("[sfx]")
    if len(mixes) > 1:
        graph.append(f"{''.join(mixes)}amix=inputs={len(mixes)}:duration=first:normalize=0[a]")
        amap = "[a]"
    else:
        amap = "0:a"
    run_ffmpeg([*inputs, "-filter_complex", ";".join(graph), "-map", "[v]", "-map", amap,
                *ENCODE, "-t", f"{total:.3f}", "-movflags", "+faststart", final.name], cwd=joined.parent)
