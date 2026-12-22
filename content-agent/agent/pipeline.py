"""Ties the steps together. Every video is a "job" folder under jobs/<job-id>/ holding its state.

Two approval gates:
  1. plan  -> you read the script/scenes and approve before any paid video is rendered
  2. video -> you watch final.mp4 and approve before anything is posted
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

from . import avatar, editor, publisher, script_writer, voice
from .media import require_ffmpeg
from .models import Review, VideoPlan
from .settings import Settings


class Job:
    def __init__(self, settings: Settings, job_id: str):
        self.settings = settings
        self.id = job_id
        self.dir = settings.jobs_dir / job_id
        self.state_file = self.dir / "job.json"
        self.state: dict = json.loads(self.state_file.read_text()) if self.state_file.exists() else {}

    # --- persistence ---------------------------------------------------------
    @classmethod
    def create(cls, settings: Settings, brief: str, pillar: str | None = None,
               angle: str | None = None, look: str | None = None) -> "Job":
        if pillar and settings.pillars and pillar not in settings.pillars:
            raise RuntimeError(f"Unknown pillar '{pillar}'. Choose from: {', '.join(settings.pillars)}")
        pillar = pillar or choose_pillar(settings)
        slug = re.sub(r"[^a-z0-9]+", "-", brief.lower()).strip("-")[:40] or "video"
        job_id = f"{datetime.now():%Y%m%d-%H%M%S-%f}"[:-3] + f"-{slug}"
        job = cls(settings, job_id)
        job.dir.mkdir(parents=True)
        job.state = {"id": job_id, "brief": brief, "pillar": pillar, "angle": angle,
                     "look": look or choose_look(settings),
                     "status": "new", "history": []}
        job.save("created")
        return job

    def save(self, event: str) -> None:
        self.state.setdefault("history", []).append(
            {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "event": event})
        self.state_file.write_text(json.dumps(self.state, indent=2, ensure_ascii=False))

    @property
    def plan(self) -> VideoPlan:
        return VideoPlan.model_validate_json((self.dir / "plan.json").read_text())

    def _write_plan(self, plan: VideoPlan) -> None:
        (self.dir / "plan.json").write_text(plan.model_dump_json(indent=2))

    # --- steps ---------------------------------------------------------------
    def make_plan(self, feedback: str | None = None) -> VideoPlan:
        """Write (or revise) the plan, then run the quality gate: score it and rewrite weak plans."""
        previous = self.plan if feedback and (self.dir / "plan.json").exists() else None
        pillar, angle = self.state.get("pillar"), self.state.get("angle")
        plan = script_writer.write_plan(self.state["brief"], self.settings, feedback, previous, pillar, angle)

        q = self.settings.raw.get("quality", {})
        min_score, rewrites = int(q.get("min_score", 8)), int(q.get("max_rewrites", 2))
        reviews = []
        for attempt in range(rewrites + 1):
            review = script_writer.review_plan(plan, self.settings, pillar)
            reviews.append(review.model_dump())
            if review.passes(min_score) or attempt == rewrites:
                break
            fixes = "\n".join(f"- {f}" for f in review.fixes) or review.verdict
            plan = script_writer.write_plan(self.state["brief"], self.settings, fixes, plan, pillar, angle)

        (self.dir / "review.json").write_text(json.dumps(reviews, indent=2, ensure_ascii=False))
        self._write_plan(plan)
        self.state.update(status="plan_ready", review=reviews[-1],
                          quality_passed=Review.model_validate(reviews[-1]).passes(min_score))
        self.save(("plan revised: " + feedback if feedback else "plan written")
                  + f" ({len(reviews)} review round(s))")
        return plan

    def render(self) -> Path:
        if self.state["status"] not in {"plan_ready", "video_ready", "render_failed"}:
            raise RuntimeError(f"Job is '{self.state['status']}'; write a plan first.")
        require_ffmpeg()
        plan = self.plan
        work = self.dir / "work"
        self.state["status"] = "rendering"
        self.save("plan approved, rendering")
        try:
            audio = None
            if self.settings.voice_provider == "elevenlabs":
                audio = voice.synthesize_scenes(plan, self.settings, work / "audio")
            clips = avatar.render_scenes(plan, self.settings, work / "avatar", audio, self.state.get("look"))
            final = editor.edit_video(plan, self.settings, work, clips, audio)
        except Exception as e:
            self.state["status"] = "render_failed"
            self.state["error"] = str(e)
            self.save("render failed")
            raise
        out = self.dir / "final.mp4"
        final.replace(out)
        self.state.update(status="video_ready", video=str(out), error=None)
        self.save("video ready for review")
        return out

    def publish(self, platforms: list[str] | None = None, schedule_iso: str | None = None) -> dict:
        if self.state["status"] != "video_ready":
            raise RuntimeError(f"Job is '{self.state['status']}'; only a finished video can be posted.")
        result = publisher.publish(self.plan, self.dir / "final.mp4", self.settings, self.dir,
                                   platforms, schedule_iso)
        self.state.update(status="scheduled" if schedule_iso else "published", publish_result=result,
                          platforms=platforms or self.settings.platforms, scheduled_for=schedule_iso,
                          posted_at=schedule_iso or datetime.now(timezone.utc).isoformat(timespec="seconds"))
        self.save("video approved, " + ("scheduled " + schedule_iso if schedule_iso else "posted"))
        return result


def list_jobs(settings: Settings) -> list[dict]:
    jobs = []
    for f in sorted(settings.jobs_dir.glob("*/job.json"), reverse=True):
        s = json.loads(f.read_text())
        jobs.append({"id": s["id"], "status": s["status"], "brief": s["brief"], "pillar": s.get("pillar")})
    return jobs


def choose_pillar(settings: Settings) -> str | None:
    """Pick the pillar furthest below its target share of past videos (e.g. 70/30)."""
    pillars = settings.pillars
    if not pillars:
        return None
    counts = {name: 0 for name in pillars}
    for job in list_jobs(settings):
        if job["pillar"] in counts:
            counts[job["pillar"]] += 1
    total = sum(counts.values()) + 1  # including the video being created now
    # Deficit = how many videos this pillar is short of its share after one more video.
    return max(pillars, key=lambda p: float(pillars[p].get("share", 0)) * total - counts[p])


def choose_look(settings: Settings) -> str | None:
    """With avatar.rotate_looks on, use the look that has appeared in the fewest videos (variety)."""
    cfg = settings.raw.get("avatar", {})
    looks = list((cfg.get("looks") or {}).keys())
    if not looks or not cfg.get("rotate_looks"):
        return None
    used = {name: 0 for name in looks}
    for f in settings.jobs_dir.glob("*/job.json"):
        name = json.loads(f.read_text()).get("look")
        if name in used:
            used[name] += 1
    return min(looks, key=lambda n: (used[n], looks.index(n)))


def pillar_mix(settings: Settings) -> dict[str, int]:
    counts = {name: 0 for name in settings.pillars}
    for job in list_jobs(settings):
        if job["pillar"] in counts:
            counts[job["pillar"]] += 1
    return counts
