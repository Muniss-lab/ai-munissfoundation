"""Cut the presenter out of a phone recording (no green screen needed), so the editor can put them
over a cinematic background with a glowing outline, as in the explainer-style references.

Writes a greyscale mask video (white = person) the same size and length as the clip. Uses Google's
MediaPipe selfie segmentation models (Apache-2.0), run on CPU:
  selfie_segmenter.tflite           fast, a little blocky
  selfie_multiclass_256x256.tflite  smoother hair and edges, ~0.3 s a frame
Both are combined (the larger of the two masks) and smoothed over time so the edge doesn't flicker.

Needs: pip install mediapipe numpy, plus the system libraries libegl1 and libgles2, and the two model
files in assets/models/ (download with `python -m agent cutout-models`).

Run in its own Python if your main one lacks mediapipe:
  python -m agent.cutout clip.mp4 mask.mp4 assets/models
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

MODELS = {
    "selfie.tflite": "https://storage.googleapis.com/mediapipe-models/image_segmenter/selfie_segmenter/"
                     "float16/latest/selfie_segmenter.tflite",
    "selfie_multiclass.tflite": "https://storage.googleapis.com/mediapipe-models/image_segmenter/"
                                "selfie_multiclass_256x256/float32/latest/selfie_multiclass_256x256.tflite",
}


def download_models(folder: Path) -> None:
    import urllib.request

    folder.mkdir(parents=True, exist_ok=True)
    for name, url in MODELS.items():
        if not (folder / name).exists():
            urllib.request.urlretrieve(url, folder / name)


def _probe(clip: Path) -> tuple[int, int]:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height:stream_side_data=rotation", "-of", "default=nw=1", str(clip)],
                         capture_output=True, text=True, check=True).stdout
    vals = dict(line.split("=", 1) for line in out.split() if "=" in line)
    w, h = int(vals["width"]), int(vals["height"])
    if abs(int(float(vals.get("rotation", 0)))) in (90, 270):
        w, h = h, w
    return w, h


def make_mask(clip: Path, out: Path, models: Path, scale: int = 540) -> Path:
    """Mask video for `clip`, at `scale` pixels wide (the editor scales it up; edges are feathered)."""
    import mediapipe as mp
    import numpy as np
    from mediapipe.tasks.python import BaseOptions, vision

    def segmenter(name: str):
        opt = vision.ImageSegmenterOptions(base_options=BaseOptions(model_asset_path=str(models / name)),
                                           output_confidence_masks=True)
        return vision.ImageSegmenter.create_from_options(opt)

    fast, fine = segmenter("selfie.tflite"), segmenter("selfie_multiclass.tflite")
    w, h = _probe(clip)
    sw, sh = scale, int(round(scale * h / w / 2)) * 2
    dec = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(clip), "-vf", f"scale={sw}:{sh}", "-r", "30",
                            "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{sw}x{sh}",
                            "-r", "30", "-i", "-", "-c:v", "libx264", "-crf", "12", "-pix_fmt", "yuv420p",
                            str(out)], stdin=subprocess.PIPE)
    prev = None
    size = sw * sh * 3
    while True:
        buf = dec.stdout.read(size)
        if len(buf) < size:
            break
        frame = np.frombuffer(buf, np.uint8).reshape(sh, sw, 3)
        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(frame))
        a = fast.segment(image).confidence_masks[0].numpy_view().squeeze()
        b = 1.0 - fine.segment(image).confidence_masks[0].numpy_view().squeeze()  # class 0 = background
        m = np.maximum(a, b)
        m = np.clip((m - 0.35) / 0.3, 0, 1)  # firm up the edge
        prev = m if prev is None else 0.6 * m + 0.4 * prev  # temporal smoothing, no flicker
        enc.stdin.write((prev * 255).astype(np.uint8).tobytes())
    enc.stdin.close()
    enc.wait()
    dec.wait()
    fast.close()
    fine.close()
    return out


if __name__ == "__main__":
    make_mask(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))
