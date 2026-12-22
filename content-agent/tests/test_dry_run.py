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


def test_next_slot_uses_calendar_and_skips_taken(tmp_path, monkeypatch):
    from datetime import datetime, timezone
    from agent.schedule import next_slot

    monkeypatch.setenv("JOBS_DIR", str(tmp_path / "jobs"))
    settings = load_settings(dry_run=True)
    settings.raw["publishing"].update(timezone="Asia/Kolkata", post_times=["08:30", "20:30"],
                                      post_days=["mon", "tue", "wed", "thu", "fri", "sat"])
    now = datetime(2026, 12, 5, 6, 0, tzinfo=timezone.utc)  # Saturday 11:30 IST
    first = next_slot(settings, now)
    assert first == "2026-12-05T15:00:00Z"  # Saturday 20:30 IST
    job = Job.create(settings, "a")
    job.state["scheduled_for"] = first
    job.save("test")
    assert next_slot(settings, now) == "2026-12-07T03:00:00Z"  # skips Sunday -> Monday 08:30 IST


def test_learning_loop_ranks_by_shares_and_saves(tmp_path, monkeypatch):
    from agent import analytics

    monkeypatch.setenv("JOBS_DIR", str(tmp_path / "jobs"))
    settings = load_settings(dry_run=True)
    # Ayrshare-style blob with platform-specific field names.
    found = {}
    analytics._extract({"analytics": {"viewCount": 900, "likeCount": 40, "shareCount": 12, "saved": 7}}, found)
    assert found == {"views": 900, "likes": 40, "shares": 12, "saves": 7}

    for n in range(4):
        job = Job.create(settings, f"video {n}")
        job.make_plan()
        job.state.update(status="published", publish_result={"id": f"p{n}"})
        job.save("posted")
    rows = analytics.refresh_all(settings)
    assert len(rows) == 4 and rows[0]["score"] >= rows[-1]["score"]
    summary = analytics.performance_summary(settings)
    assert "Best performers" in summary and "Weakest performers" in summary


def test_looks_rotate_and_build_the_right_character(tmp_path, monkeypatch):
    from agent.avatar import character_for, resolve_look

    monkeypatch.setenv("JOBS_DIR", str(tmp_path / "jobs"))
    settings = load_settings(dry_run=True)
    settings.raw["avatar"] = {"rotate_looks": True, "looks": {
        "armchair": {"id": "a1", "type": "avatar"}, "blue_hoodie": {"id": "t1", "type": "talking_photo"}}}
    looks = [Job.create(settings, f"v{n}").state["look"] for n in range(4)]
    assert looks == ["armchair", "blue_hoodie", "armchair", "blue_hoodie"]
    assert Job.create(settings, "x", look="blue_hoodie").state["look"] == "blue_hoodie"
    assert character_for(resolve_look(settings, "armchair")) == {
        "type": "avatar", "avatar_id": "a1", "avatar_style": "normal"}
    assert character_for(resolve_look(settings, "blue_hoodie")) == {
        "type": "talking_photo", "talking_photo_id": "t1"}


def test_pixabay_prefers_tagged_long_clips_in_search_order(tmp_path, monkeypatch):
    from agent import broll

    def clip(url, tags, duration=20, size="large"):
        return {"duration": duration, "tags": tags, "videos": {size: {"url": url, "width": 1920, "height": 1080}}}

    hits = [
        clip("moon", "night, moon, sky"),                      # matches one word
        clip("short", "man, phone, night", duration=3),        # matches all, too short
        clip("phone", "man, phone, night, city", size="medium"),  # matches all, long; only a medium file
        clip("later", "man, phone, night"),                    # same, but lower in Pixabay's order
    ]

    class Resp:
        def raise_for_status(self): pass
        def json(self): return {"hits": hits}

    monkeypatch.setenv("PIXABAY_API_KEY", "test")
    monkeypatch.setattr(broll.requests, "get", lambda *a, **k: Resp())
    monkeypatch.setattr(broll, "download", lambda url, dest: url)
    monkeypatch.setattr(broll, "_local_match", lambda q, s: None)
    settings = load_settings(dry_run=False)
    assert broll.fetch_broll("man phone night", settings, tmp_path / "b.mp4", 10) == "phone"


def test_effects_highlight_and_sound_timing():
    from agent import effects

    assert effects.emphasis("₹12") and effects.emphasis("crore,") and effects.emphasis("HOLIDAY")
    assert not effects.emphasis("business") and not effects.emphasis("I")
    events = effects.sfx_events([0.0, 3.0, 7.0], [True, False, True], 10.0)
    assert ("impact", 0.0) in events and ("whip", 2.88) in events and ("swoosh", 6.88) in events
    assert ("pop", 7.08) in events and events[-1] == ("ding", 8.8)
    # a ring scene sucks in and lands with a boom; an image gets a shutter click and a hit for its title
    events = effects.sfx_events([0.0, 3.0, 7.0], [False] * 3, 10.0, kinds=["avatar", "ring", "image"],
                                titled=[False, False, True])
    assert ("suck", 2.18) in events and ("boom", 3.38) in events
    assert ("click", 7.03) in events and ("hit", 7.2) in events
    # zoom punches only on key words inside talking shots, clear of cuts, spaced out
    words = [(0.1, 0.4, "Hello"), (1.0, 1.3, "₹5"), (1.5, 1.8, "crore"), (4.0, 4.3, "HOLIDAY"), (9.0, 9.3, "10")]
    assert effects.word_punches(words, [(0.0, 6.0)]) == [1.0, 4.0]


def test_motion_graphics_build(tmp_path):
    """Every graphic kind renders to an input and an overlay; each plays its sound."""
    from agent import graphics

    s = load_settings(dry_run=True)
    items = [{"start": 0.1, "end": 1.0, "kind": k, "text": t, "x": 0.5, "y": 0.3}
             for k, t in [("emoji", "🏖️"), ("pill", "₹5 Cr"), ("stamp", "NO"), ("burst", "WOW"),
                          ("lower_third", "Name|Title"), ("checklist", "a|b")]]
    items += [{"start": 0.2, "end": 1.0, "kind": "counter", "from": 0, "to": 10},
              {"start": 0.2, "end": 1.0, "kind": "circle"}, {"start": 0.2, "end": 1.0, "kind": "arrow"}]
    inputs, lines, out = graphics.build(items, s, 1080, 1920, tmp_path, 1)
    assert inputs.count("-i") == len(items) and len(lines) == 2 * len(items) and out == f"[go{len(items) - 1}]"
    ev = graphics.sound_events(items)
    assert ("slam", 0.1, 0.0) in ev and ("rev_short", 0.0, 0.0) in ev  # the stamp: whoosh in, slam down
    left = graphics.sound_events([{"start": 1.0, "kind": "pop", "x": 0.1, "sound": "pop"}])
    assert left == [("pop", 1.0, -0.56)]  # panned towards the graphic's side


def test_looks_change_grade_transitions_and_bars():
    """Each look gives the video its own grade, transitions and cinema bars."""
    from agent import effects

    s = load_settings(dry_run=True)
    s.video.setdefault("effects", {})["look"] = "studio"
    studio = (effects.grade(s), effects.xfade_style(1, s), effects.letterbox(s))
    s.video.setdefault("effects", {})["look"] = "cinema"
    cinema = (effects.grade(s), effects.xfade_style(1, s), effects.letterbox(s))
    assert studio[0] != cinema[0] and cinema[1] == "dissolve" and studio[2] == "" and "drawbox" in cinema[2]
    assert effects.cut_sound(s, 1) == "swipe_soft"


def test_beauty_levels():
    from agent import effects
    from types import SimpleNamespace
    off = SimpleNamespace(video={"effects": {"beauty": "off"}})
    med = SimpleNamespace(video={"effects": {"beauty": "medium"}})
    assert effects.beauty(off) == ""
    f = effects.beauty(med)
    assert f.startswith(",nlmeans") and "bilateral" in f and "all_opacity=0.65" in f
