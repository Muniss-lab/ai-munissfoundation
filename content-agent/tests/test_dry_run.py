"""End-to-end run with no API keys: plan -> render -> publish (dry run)."""
import json
import subprocess

from agent.media import duration
from agent.pipeline import Job
from agent.settings import load_settings


def _fake_screen_recording(path):
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                    "testsrc=size=1920x1080:rate=30:duration=4", "-pix_fmt", "yuv420p", str(path)],
                   check=True)


def test_full_dry_run(tmp_path, monkeypatch):
    monkeypatch.setenv("JOBS_DIR", str(tmp_path / "jobs"))
    settings = load_settings(dry_run=True)
    settings.assets_dir = tmp_path / "assets"
    (settings.assets_dir / "screen").mkdir(parents=True)
    _fake_screen_recording(settings.assets_dir / "screen" / "chatgpt-demo.mp4")

    job = Job.create(settings, "Use AI to save 10 hours a week")
    plan = job.make_plan()
    visuals = {s.visual.value for s in plan.scenes}
    assert visuals == {"avatar", "broll", "screen"}

    video = job.render()
    assert video.exists()
    assert duration(video) > 5

    result = job.publish()
    assert result["status"] == "dry_run"
    request = json.loads((job.dir / "publish_request.json").read_text())
    assert "#AIgenerated" in request["post"]
    assert job.state["status"] == "published"


def test_pillar_mix_keeps_70_30(tmp_path, monkeypatch):
    monkeypatch.setenv("JOBS_DIR", str(tmp_path / "jobs"))
    settings = load_settings(dry_run=True)
    picks = [Job.create(settings, f"video {n}").state["pillar"] for n in range(10)]
    assert picks.count("business_coaching") == 7
    assert picks.count("ai_employees") == 3
    # A pillar you name is always used.
    assert Job.create(settings, "agent demo", "ai_employees").state["pillar"] == "ai_employees"
