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


def test_quality_gate_rewrites_weak_plan(tmp_path, monkeypatch):
    from agent import script_writer
    from agent.models import REVIEW_CRITERIA, Review

    monkeypatch.setenv("JOBS_DIR", str(tmp_path / "jobs"))
    settings = load_settings(dry_run=True)
    scores = iter([5, 9])  # first review fails, second passes
    feedback_seen = []

    def fake_review(plan, s, pillar=None):
        v = next(scores)
        return Review(scores={c: v for c in REVIEW_CRITERIA}, verdict="", fixes=["Make the wow moment a number"])

    real_write = script_writer.write_plan

    def spy_write(brief, s, feedback=None, *a, **k):
        feedback_seen.append(feedback)
        return real_write(brief, s, feedback, *a, **k)

    monkeypatch.setattr(script_writer, "review_plan", fake_review)
    monkeypatch.setattr(script_writer, "write_plan", spy_write)
    job = Job.create(settings, "why agencies stall at 10 crore", "business_coaching", "failure_postmortem")
    job.make_plan()
    assert feedback_seen == [None, "- Make the wow moment a number"]
    assert job.state["quality_passed"] is True
    assert len(json.loads((job.dir / "review.json").read_text())) == 2


def test_plan_cannot_cite_missing_story():
    import pytest
    from agent.script_writer import _check_story_source, _dry_run_plan

    settings = load_settings(dry_run=True)
    plan = _dry_run_plan("x", settings)
    plan.story_source = "story_bank:made-up"
    with pytest.raises(RuntimeError):
        _check_story_source(plan, [{"id": "real-one"}])
    _check_story_source(plan.model_copy(update={"story_source": "story_bank:real-one"}), [{"id": "real-one"}])
