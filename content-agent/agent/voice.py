"""Step 2 (optional): your cloned voice from ElevenLabs, one audio file per scene.

Used when config.yaml has voice.provider: elevenlabs. With provider: heygen, HeyGen speaks the
script with the voice you cloned there and this module is skipped.

Request shape follows ElevenLabs' text-to-speech API; check it against their current docs
before the first real run.
"""
from __future__ import annotations

from pathlib import Path

import requests

from .media import estimate_seconds, run_ffmpeg, duration
from .models import Expression, VideoPlan
from .settings import Settings

# How much "style" (expressiveness) ElevenLabs adds per expression. 0 = flat, 1 = very expressive.
STYLE = {
    Expression.neutral: (0.60, 0.05),
    Expression.calm: (0.70, 0.10),
    Expression.serious: (0.65, 0.15),
    Expression.friendly: (0.50, 0.30),
    Expression.empathetic: (0.55, 0.35),
    Expression.excited: (0.35, 0.60),
}  # (stability, style)


def synthesize_scenes(plan: VideoPlan, settings: Settings, out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []
    for i, scene in enumerate(plan.scenes):
        dest = out_dir / f"scene_{i:02d}.mp3"
        if settings.dry_run:
            # Quiet tone of the estimated speaking length, so timing logic can be tested.
            secs = estimate_seconds(scene.text)
            run_ffmpeg(["-f", "lavfi", "-i", f"sine=frequency=220:duration={secs:.2f}",
                        "-af", "volume=0.05", str(dest)])
        else:
            _elevenlabs_tts(scene.text, scene.expression, settings, dest)
        paths.append(dest)
    return paths


def scene_durations(audio_paths: list[Path]) -> list[float]:
    return [duration(p) for p in audio_paths]


def _elevenlabs_tts(text: str, expression: Expression, settings: Settings, dest: Path) -> None:
    api_key = settings.env("ELEVENLABS_API_KEY")
    voice_id = settings.env("ELEVENLABS_VOICE_ID")
    stability, style = STYLE[expression]
    r = requests.post(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}",
        headers={"xi-api-key": api_key, "accept": "audio/mpeg"},
        json={
            "text": text,
            "model_id": settings.raw.get("voice", {}).get("elevenlabs_model", "eleven_multilingual_v2"),
            "voice_settings": {"stability": stability, "similarity_boost": 0.85, "style": style,
                               "use_speaker_boost": True},
        },
        timeout=120,
    )
    r.raise_for_status()
    dest.write_bytes(r.content)
