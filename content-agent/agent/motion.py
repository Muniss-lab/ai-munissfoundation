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

EMERALD_FACE = "#19C27A"  # a brighter emerald for big keywords, so they glow on screen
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
            # big 3D keyword: bright emerald face, darker extruded side, thin light edge
            text = o["text"].upper()
            f.write_text(text)
            size = int(min(W * 0.15, W * 0.9 / max(1, len(text) * 0.62)))
            depth = max(4, size // 12)
            out += (f",drawtext=fontfile={effects.BADGE_FONT}{common}:fontsize={size}:fontcolor={EMERALD_FACE}"
                    f":borderw={max(2, size // 40)}:bordercolor=#E8FFF4"
                    f":shadowcolor={brand['dark']}:shadowx=0:shadowy={depth}"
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
    """Full-screen black scene: a small label at the top, a glowing gold ring (above centre, clear of the captions) that scales in, and big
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
        f"[0:v][r]overlay=x=(W-w)/2:y=H*0.42-h/2:eval=frame,"
        f"drawtext=fontfile={effects.TITLE_FONT}:textfile={txt.resolve()}:expansion=none:fontsize={ts}"
        f":fontcolor=white:x=(w-text_w)/2:y=h*0.42-text_h/2:alpha='min(1,max(0,(t-0.3)/0.3))',"
        f"drawtext=fontfile={effects.TITLE_FONT}:textfile={lab.resolve()}:expansion=none:fontsize={int(W * 0.045)}"
        f":fontcolor=white:x=(w-text_w)/2:y=h*0.17:alpha='min(1,t/0.3)'"
        f"{effects.shake(settings, W, H, at=0.4)}[v]"  # the camera jolts as the ring lands
    )
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=black:s={W}x{H}:d={secs:.2f}:r=30",
                    "-loop", "1", "-i", str(png), "-filter_complex", graph, "-map", "[v]", "-t", f"{secs:.2f}",
                    "-c:v", "libx264", "-crf", "14", "-pix_fmt", "yuv420p", str(out)], check=True)
    return out


def glow_title_png(text: str, out: Path, settings: Settings, W: int = 1080, colour: str | None = None,
                   depth: int | None = None) -> Path:
    """A 3D neon-style title as a transparent PNG: big uppercase letters with a darker extruded side
    (depth in pixels), a bright face and a soft coloured glow."""
    from PIL import Image, ImageDraw, ImageFilter, ImageFont

    colour = colour or "#" + effects.brand(settings)["gold"][2:]
    text = text.upper()
    size = int(min(W * 0.16, W * 0.88 / max(1, len(text) * 0.62)))
    font = ImageFont.truetype(effects.BADGE_FONT, size)
    box = ImageDraw.Draw(Image.new("L", (1, 1))).textbbox((0, 0), text, font=font)
    while box[2] - box[0] > W * 0.84 and size > 30:  # measured, so a wide title never runs off the screen
        size -= 4
        font = ImageFont.truetype(effects.BADGE_FONT, size)
        box = ImageDraw.Draw(Image.new("L", (1, 1))).textbbox((0, 0), text, font=font)
    depth = max(4, size // 14) if depth is None else depth
    pad = size // 2
    w, h = box[2] - box[0] + 2 * pad, box[3] - box[1] + 2 * pad + depth
    x0, y0 = pad - box[0], pad - box[1]
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(glow).text((x0, y0 + depth // 2), text, font=font, fill=colour)
    glow = glow.filter(ImageFilter.GaussianBlur(size // 5))
    img = Image.alpha_composite(Image.new("RGBA", (w, h), (0, 0, 0, 0)), glow)
    img = Image.alpha_composite(img, glow)
    d = ImageDraw.Draw(img)
    r, g, b = (int(colour[k:k + 2], 16) for k in (1, 3, 5))
    for k in range(depth, 0, -1):  # extruded side, darker towards the back
        f = 0.35 + 0.3 * (1 - k / depth)
        d.text((x0, y0 + k), text, font=font, fill=(int(r * f), int(g * f), int(b * f), 255))
    d.text((x0, y0), text, font=font, fill="#FFD84A", stroke_width=max(1, size // 45), stroke_fill="#FFF3C4")
    img.save(out)
    return out


def image_scene(image: Path, secs: float, out: Path, settings: Settings, move: str = "in",
                title: str | None = None, W: int = 1080, H: int = 1920) -> Path:
    """Documentary-style shot from a still image: slow zoom or pan (Ken Burns), warm film grade,
    grain and vignette, and an optional glowing title that fades and grows in. Used like B-roll.
    move: in / out / left / right, or snap (a short comedy crash zoom with a shake)."""
    frames = max(1, int(secs * 30))
    # Work at 2x size so the slow move is smooth (no jitter), then scale down.
    # "snap": a comedy crash zoom: slams in over 6 frames, then a quick shake that dies out
    z = {"in": "1+0.12*on/{n}", "out": "1.12-0.12*on/{n}",
         "snap": "if(lt(on,6),1+0.14*on/6,1.14+0.03*(on-6)/{n})"}.get(move, "1.10").format(n=frames)
    x = {"left": "(iw-iw/zoom)*(1-on/{n})", "right": "(iw-iw/zoom)*on/{n}",
         "snap": "(iw-iw/zoom)/2+30*sin(on*2.3)*max(0,1-abs(on-9)/9)*gte(on,6)"}.get(move, "(iw-iw/zoom)/2").format(n=frames)
    y = "(ih-ih/zoom)/2+24*cos(on*2.9)*max(0,1-abs(on-9)/9)*gte(on,6)" if move == "snap" else "(ih-ih/zoom)/2"
    graph = (
        f"[0:v]scale={W * 2}:{H * 2}:force_original_aspect_ratio=increase:flags=lanczos,crop={W * 2}:{H * 2},"
        f"unsharp=5:5:0.6,zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={W}x{H}:fps=30,"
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
                    "-t", f"{secs:.2f}", "-r", "30", "-c:v", "libx264", "-crf", "14", "-pix_fmt", "yuv420p", str(out)], check=True)
    return out


def leader_card_png(image: Path, out: Path, settings: Settings, name: str, role: str = "", credit: str = "",
                    W: int = 1080, H: int = 1920) -> Path:
    """A news-documentary card for a real, well-known person: their (licensed) photo in a gold frame
    over a blurred, darkened copy of itself, their name and role, and the photo credit the licence
    asks for. Never use an AI-made picture of a real person here."""
    from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

    b = {k: ("#" + v[2:] if str(v).startswith("0x") else v) for k, v in effects.brand(settings).items()}
    photo = Image.open(image).convert("RGB")
    bg = photo.copy()
    scale = max(W / bg.width, H / bg.height)
    bg = bg.resize((int(bg.width * scale) + 1, int(bg.height * scale) + 1))
    bg = bg.crop(((bg.width - W) // 2, (bg.height - H) // 2, (bg.width - W) // 2 + W, (bg.height - H) // 2 + H))
    bg = ImageEnhance.Brightness(bg.filter(ImageFilter.GaussianBlur(40))).enhance(0.35)
    # name and role at the top, the photo below them (clear of the cinema bars and the captions)
    font = lambda size: ImageFont.truetype(str(effects.BADGE_FONT), size)
    d = ImageDraw.Draw(bg)
    f = font(int(W * 0.075))
    while d.textlength(name.upper(), font=f) > W * 0.8 and f.size > 30:
        f = font(f.size - 4)
    ty = int(H * 0.115)
    d.text((W / 2, ty), name.upper(), font=f, fill="#FFFFFF", anchor="ma", stroke_width=3, stroke_fill="#000000")
    y = ty + f.size + 24
    if role:
        r = font(int(W * 0.036))
        while d.textlength(role, font=r) > W * 0.76 and r.size > 20:
            r = font(r.size - 2)
        tw = d.textlength(role, font=r)
        d.rounded_rectangle([W / 2 - tw / 2 - 24, y - 10, W / 2 + tw / 2 + 24, y + r.size + 16], 14, fill=b["emerald"])
        d.text((W / 2, y), role, font=r, fill="#FFFFFF", anchor="ma")
        y += r.size + 50
    # the photo: at most 78% of the width, down to 62% of the height
    ph = int(H * 0.62) - y
    pw = int(photo.width * ph / photo.height)
    if pw > W * 0.78:
        pw = int(W * 0.78)
        ph = int(photo.height * pw / photo.width)
    fg = photo.resize((pw, ph), Image.LANCZOS)
    x = (W - pw) // 2
    d.rectangle([x - 8, y - 8, x + pw + 7, y + ph + 7], fill=b["gold"])
    bg.paste(fg, (x, y))
    if credit:
        c = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", int(W * 0.019))
        d.text((W / 2, y + ph + 22), "Photo: " + credit, font=c, fill="#DDDDDD", anchor="ma")
    bg.save(out)
    return out


def leader_scene(image: Path, secs: float, out: Path, settings: Settings, name: str, role: str = "",
                 credit: str = "", W: int = 1080, H: int = 1920) -> Path:
    """The leader card with a slow cinematic push-in, grade and grain."""
    card = leader_card_png(image, out.with_suffix(".card.png"), settings, name, role, credit, W, H)
    frames = max(1, int(secs * 30))
    graph = (f"[0:v]scale={W * 2}:{H * 2},zoompan=z='1+0.07*on/{frames}':x='(iw-iw/zoom)/2':"
             f"y='(ih-ih/zoom)*0.4':d={frames}:s={W}x{H}:fps=30,noise=alls=6:allf=t,vignette=PI/5,setsar=1[v]")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-i", str(card), "-filter_complex", graph,
                    "-map", "[v]", "-t", f"{secs:.2f}", "-r", "30", "-c:v", "libx264", "-crf", "14", "-pix_fmt", "yuv420p",
                    str(out)], check=True)
    return out


def logo_wall_scene(logos: list[Path], title: str, secs: float, out: Path, settings: Settings,
                    W: int = 1080, H: int = 1920) -> Path:
    """Well-known company logos on white tiles in a gold-edged grid over a dark emerald backdrop, with a
    title and a small trademark note. The tiles pop in one by one while the camera pushes in. Show a
    logo only where the video really talks about that company, and never to suggest it endorses you."""
    from PIL import Image, ImageDraw, ImageFont

    from PIL import ImageFilter

    b = {k: ("#" + v[2:] if str(v).startswith("0x") else v) for k, v in effects.brand(settings).items()}
    font = lambda size: ImageFont.truetype(str(effects.BADGE_FONT), size)
    bg = Image.new("RGB", (W, H), b["dark"])
    glow = Image.new("RGB", (W, H), b["dark"])  # soft gold glow behind the grid
    ImageDraw.Draw(glow).ellipse([W * 0.1, H * 0.3, W * 0.9, H * 0.6], fill=b["emerald"])
    bg = Image.blend(bg, glow.filter(ImageFilter.GaussianBlur(160)), 0.55)
    d = ImageDraw.Draw(bg)
    if title:
        f = font(int(W * 0.07))
        while d.textlength(title.upper(), font=f) > W * 0.76 and f.size > 30:
            f = font(f.size - 4)
        d.text((W / 2, H * 0.2), title.upper(), font=f, fill=b["gold"], anchor="mm", stroke_width=2,
               stroke_fill="#000000")
    c = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", int(W * 0.017))
    cols = 2 if len(logos) > 1 else 1  # a single logo sits centred
    tw, th = int(W * 0.38), int(W * 0.24)
    gx, gy = int(W * 0.06), int(W * 0.06)
    rows = (len(logos) + cols - 1) // cols
    top = int(H * 0.45 - (rows * th + (rows - 1) * gy) / 2)
    # the trademark note sits just under the grid, clear of the captions lower down
    d.text((W / 2, top + rows * th + (rows - 1) * gy + int(H * 0.035)),
           "Logos are trademarks of their owners. Shown for reference; no affiliation.",
           font=c, fill="#BBBBBB", anchor="mm")
    base = out.with_suffix(".bg.png")
    bg.save(base)
    inputs, graph, src = ["-loop", "1", "-i", str(base)], [], "[0:v]"
    for k, logo in enumerate(logos):
        tile = Image.new("RGB", (tw, th), "#FFFFFF")
        im = Image.open(logo).convert("RGBA")
        im.thumbnail((int(tw * 0.8), int(th * 0.7)))
        tile.paste(im, ((tw - im.width) // 2, (th - im.height) // 2), im)
        framed = Image.new("RGB", (tw + 10, th + 10), b["gold"])
        framed.paste(tile, (5, 5))
        path = out.with_suffix(f".tile{k}.png")
        framed.save(path)
        inputs += ["-loop", "1", "-i", str(path)]
        x = (W - cols * tw - (cols - 1) * gx) // 2 + (k % cols) * (tw + gx)
        y = top + (k // cols) * (th + gy)
        t0 = 0.1 + 0.18 * k
        graph.append(f"[{k + 1}:v]format=rgba,fade=t=in:st={t0:.2f}:d=0.25:alpha=1[t{k}]")
        graph.append(f"{src}[t{k}]overlay=x={x}:y='{y}+40*max(0,1-(t-{t0:.2f})/0.3)'[o{k}]")
        src = f"[o{k}]"
    frames = max(1, int(secs * 30))
    graph.append(f"{src}scale={W * 2}:{H * 2},zoompan=z='1+0.06*on/{frames}':x='(iw-iw/zoom)/2':"
                 f"y='(ih-ih/zoom)/2':d=1:s={W}x{H}:fps=30,noise=alls=5:allf=t,setsar=1[v]")
    subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(graph), "-map", "[v]",
                    "-t", f"{secs:.2f}", "-r", "30", "-c:v", "libx264", "-crf", "14", "-pix_fmt", "yuv420p", str(out)], check=True)
    return out


def is_light(image: Path) -> bool:
    """True for a bright background (e.g. a white brand backdrop): dark text and a shadow are used on it."""
    from PIL import Image, ImageStat

    return ImageStat.Stat(Image.open(image).convert("L").resize((64, 112))).mean[0] > 120


def presenter_scene(clip: Path, mask: Path, background: Path, secs: float, out: Path, settings: Settings,
                    W: int = 1080, H: int = 1920, scale: float = 0.9, extra: str = "", drift: float = 0.0) -> Path:
    """You, cut out of your room, standing in front of a cinematic background with a soft glowing
    outline. The background drifts in slowly with a shallow-focus blur, so the shot is never static.
    `extra` is more filters (comma-prefixed) applied to the finished frame, e.g. a transition.
    Audio is taken from `clip`. `drift` (-1..1) slides the background one way and you the other,
    so the shot has depth (parallax)."""
    frames = max(1, int(secs * 30))
    # parallax: the background pans across its spare margin while you move a little the other way
    bx = f"(iw-iw/zoom)*(0.5+{0.45 * drift:.3f}*(on/{frames}-0.5))"
    px = f"(W-w)/2-{36 * drift:.1f}*(t/{max(secs, 0.5):.3f}-0.5)"
    light = is_light(background)
    glow = effects.config(settings).get("glow_color") or effects.brand(settings)["gold"]
    pw, ph = int(W * scale) // 2 * 2, int(H * scale) // 2 * 2
    if light:
        # White backdrop: keep it crisp and bright; you get a soft drop shadow and a thin emerald edge.
        glow = effects.brand(settings)["emerald"]
        graph = (
            f"[2:v]scale={W * 2}:{H * 2}:force_original_aspect_ratio=increase,crop={W * 2}:{H * 2},"
            f"zoompan=z='1.08+0.06*on/{frames}':x='{bx}':y='(ih-ih/zoom)/2':d={frames}:s={W}x{H}:fps=30,"
            "gblur=sigma=2.5,eq=brightness=0.02:saturation=1.05,setsar=1[bg];"  # soft focus: a near background
            f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}{effects.grade(settings)},"
            f"scale={pw}:{ph},format=yuva420p[p];"
            f"[1:v]scale={pw}:{ph},format=gray,split=3[m1][m2][m3];"
            "[p][m1]alphamerge[pa];"
            f"[m2]gblur=sigma=5,lut=y='min(255,val*3)'[gm];"
            f"color=c={glow}:s={pw}x{ph}:r=30,format=yuva420p[gc];[gc][gm]alphamerge[g];"
            f"[m3]gblur=sigma=28,lut=y='val*0.45'[sm];"
            f"color=c=black:s={pw}x{ph}:r=30,format=yuva420p[sc];[sc][sm]alphamerge[sh];"
            f"[bg][sh]overlay='{px}+12':H-h+8:format=auto[b0];"
            f"[b0][g]overlay='{px}':H-h:format=auto[b1];[b1][pa]overlay='{px}':H-h:format=auto,"
            f"format=yuv420p{extra}[v]"
        )
    else:
        graph = None
    graph = graph or (
        # background: slow push-in, graded, slightly out of focus and darker so you stand out
        f"[2:v]scale={W * 2}:{H * 2}:force_original_aspect_ratio=increase,crop={W * 2}:{H * 2},"
        f"zoompan=z='1.08+0.10*on/{frames}':x='{bx}':y='(ih-ih/zoom)/2':d={frames}:s={W}x{H}:fps=30,"
        "gblur=sigma=3,eq=brightness=-0.06:contrast=1.05:saturation=1.1,vignette=PI/4,setsar=1[bg];"
        # you: graded, masked
        f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}{effects.grade(settings)},"
        f"scale={pw}:{ph},format=yuva420p[p];"
        f"[1:v]scale={pw}:{ph},format=gray,split[m1][m2];"
        "[p][m1]alphamerge[pa];"
        # glow: the mask spread out and blurred, coloured
        f"[m2]gblur=sigma=14,lut=y='min(255,val*2.2)'[gm];"
        f"color=c={glow}:s={pw}x{ph}:r=30,format=yuva420p[gc];[gc][gm]alphamerge[g];"
        f"[bg][g]overlay='{px}':H-h:format=auto[b1];[b1][pa]overlay='{px}':H-h:format=auto,"
        f"format=yuv420p{extra}[v]"
    )
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(clip), "-i", str(mask), "-loop", "1", "-i",
                    str(background), "-filter_complex", graph, "-map", "[v]", "-map", "0:a?", "-t", f"{secs:.3f}",
                    "-r", "30", "-c:v", "libx264", "-preset", "fast", "-crf", "14", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2", str(out)], check=True)
    return out


def light_leak_png(out: Path, W: int = 1080, H: int = 1920) -> Path:
    """A warm film light leak (soft orange, pink and gold blobs) as a transparent PNG."""
    from PIL import Image, ImageDraw, ImageFilter

    img = Image.new("RGBA", (W // 4, H // 4), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    w, h = img.size
    # brand-warm: gold and amber with a faint touch of red
    for (cx, cy, r, colour) in [(0.0, 0.25, 0.55, (230, 180, 60, 200)), (1.0, 0.55, 0.5, (255, 210, 120, 170)),
                                (0.5, 0.0, 0.4, (255, 235, 170, 160)), (0.2, 0.95, 0.45, (200, 60, 50, 90))]:
        R = r * w
        d.ellipse([cx * w - R, cy * h - R, cx * w + R, cy * h + R], fill=colour)
    img = img.filter(ImageFilter.GaussianBlur(w // 7)).resize((W, H))
    img.save(out)
    return out


def footer_filters(settings: Settings, W: int, H: int, work: Path) -> str:
    """Brand bar along the bottom (comma-prefixed drawbox/drawtext), or '' when footer_text is empty."""
    fx, brand = effects.config(settings), effects.brand(settings)
    left, right = fx.get("footer_text") or "", fx.get("footer_right") or ""
    if not left:
        return ""
    bh = int(H * 0.055)
    y = H - bh
    size = int(bh * 0.36)
    (work / "footer_l.txt").write_text(left)
    (work / "footer_r.txt").write_text(right)
    out = (f",drawbox=x=0:y={y}:w={W}:h={bh}:color={brand['dark']}@0.92:t=fill"
           f",drawbox=x=0:y={y}:w={W}:h=4:color={brand['gold']}:t=fill"
           f",drawtext=fontfile={effects.TITLE_FONT}:textfile={(work / 'footer_l.txt').resolve()}:expansion=none"
           f":fontsize={size}:fontcolor={brand['gold']}:x={int(W * 0.05)}:y={y}+({bh}-text_h)/2")
    if right:
        out += (f",drawtext=fontfile={effects.TITLE_FONT}:textfile={(work / 'footer_r.txt').resolve()}"
                f":expansion=none:fontsize={size}:fontcolor=white:x=w-text_w-{int(W * 0.05)}:y={y}+({bh}-text_h)/2")
    return out


def brand_backdrop(variant: str, out: Path, settings: Settings, W: int = 1080, H: int = 1920) -> Path:
    """A clean white backdrop in the brand colours (white, emerald, gold, a touch of red) to stand you
    in front of. variant: 'rings' (gold rings behind your head), 'waves' (emerald and gold curves),
    'panels' (emerald band and gold lines)."""
    import math

    from PIL import Image, ImageDraw, ImageFilter

    b = effects.brand(settings)
    hexrgb = lambda c: tuple(int(c[2:][k:k + 2], 16) for k in (0, 2, 4))
    em, gold, red = hexrgb(b["emerald"]), hexrgb(b["gold"]), hexrgb(b["red"])
    # soft white studio: pure white in the middle, a faint warm grey at the edges
    y, x = [v.astype("float32") for v in __import__("numpy").mgrid[0:H, 0:W]]
    np = __import__("numpy")
    r = np.sqrt(((x - W / 2) / W) ** 2 + ((y - H * 0.38) / H) ** 2)
    base = np.clip(255 - 18 * r ** 1.6, 0, 255)
    img = Image.fromarray(np.dstack([base, base * 0.995, base * 0.985]).astype("uint8")).convert("RGBA")

    def layer(draw_fn, blur=0):
        lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw_fn(ImageDraw.Draw(lay))
        return lay.filter(ImageFilter.GaussianBlur(blur)) if blur else lay

    cx, cy = W // 2, int(H * 0.36)
    if variant == "rings":
        img.alpha_composite(layer(lambda d: d.ellipse([cx - 520, cy - 520, cx + 520, cy + 520],
                                                      fill=em + (55,)), blur=140))
        for k, rad in enumerate([300, 400, 500, 620]):
            img.alpha_composite(layer(lambda d, rad=rad, k=k: d.ellipse(
                [cx - rad, cy - rad, cx + rad, cy + rad], outline=gold + (200 - 35 * k,), width=6 - k)))
        img.alpha_composite(layer(lambda d: d.ellipse([cx + 330, cy - 330, cx + 362, cy - 298], fill=red + (255,))))
    elif variant == "waves":
        def waves(d):
            for k in range(7):
                pts = [(px, int(H * (0.12 + 0.05 * k) + 60 * math.sin(px / 170 + k * 0.6))) for px in range(-20, W + 40, 20)]
                d.line(pts, fill=(em if k % 3 else gold) + (150 if k % 3 else 220,), width=5 if k % 3 else 7)
        img.alpha_composite(layer(lambda d: d.ellipse([-300, -200, 700, 800], fill=em + (60,)), blur=160))
        img.alpha_composite(layer(lambda d: d.ellipse([W - 500, 200, W + 300, 1000], fill=gold + (70,)), blur=160))
        img.alpha_composite(layer(waves))
        img.alpha_composite(layer(lambda d: d.rectangle([W - 150, 120, W - 60, 132], fill=red + (255,))))
    else:  # panels
        img.alpha_composite(layer(lambda d: d.polygon([(0, int(H * 0.55)), (W, int(H * 0.30)), (W, H), (0, H)],
                                                      fill=em + (255,))))
        img.alpha_composite(layer(lambda d: d.line([(0, int(H * 0.55) - 22), (W, int(H * 0.30) - 22)],
                                                   fill=gold + (255,), width=10)))
        img.alpha_composite(layer(lambda d: d.line([(0, int(H * 0.55) - 48), (W, int(H * 0.30) - 48)],
                                                   fill=red + (255,), width=4)))
        img.alpha_composite(layer(lambda d: d.ellipse([60, 140, 420, 500], fill=gold + (80,)), blur=90))
        for gx in range(80, W, 60):  # faint dot grid, top right
            for gy in range(100, int(H * 0.25), 60):
                if gx > W * 0.55:
                    img.alpha_composite(layer(lambda d, gx=gx, gy=gy: d.ellipse([gx - 4, gy - 4, gx + 4, gy + 4],
                                                                              fill=em + (90,))))
    img.convert("RGB").save(out)
    return out
