"""Command line:  python -m agent <command>

  plan "brief"              Claude writes the script and scene plan (no cost beyond Claude)
  revise <job> "feedback"   rewrite the plan with your changes
  show <job>                print the plan
  render <job>              approve the plan: make voice, avatar, B-roll, edit -> final.mp4
  publish <job> [--at ISO]  approve the video: post now, or schedule (e.g. 2026-12-01T09:00:00Z)
  list                      all jobs and their status
  make "brief"              plan + render in one go (still stops before posting)

Add --dry-run to any command to test the whole flow without API keys or cost.
"""
from __future__ import annotations

import argparse
import json
import sys

from .pipeline import Job, list_jobs, pillar_mix
from .settings import load_settings


def _print_plan(job: Job) -> None:
    p = job.plan
    print(f"\nJob: {job.id}\nPillar: {job.state.get('pillar')}\nTitle: {p.title}\n"
          f"Language: {p.language}  |  ~{p.word_count} words\n")
    for i, s in enumerate(p.scenes, 1):
        extra = {"broll": f" [B-roll: {s.broll_query}]", "screen": f" [screen: {s.screen_asset}]"}.get(s.visual.value, "")
        print(f"  {i}. ({s.visual.value}, {s.expression.value}){extra}")
        print(f"     \"{s.text}\"")
        if s.on_screen_text:
            print(f"     on screen: {s.on_screen_text}")
    print(f"\nCaption: {p.caption}\nHashtags: {' '.join(p.hashtags)}\nThumbnail: {p.thumbnail_text}\n")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="agent", description="Muniss AI content agent")
    ap.add_argument("--dry-run", action="store_true", help="no API calls; placeholder media")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("plan", "make"):
        c = sub.add_parser(name)
        c.add_argument("brief")
        c.add_argument("--pillar", help="business_coaching or ai_employees (default: keeps the 70/30 mix)")
    r = sub.add_parser("revise"); r.add_argument("job"); r.add_argument("feedback")
    sub.add_parser("show").add_argument("job")
    sub.add_parser("render").add_argument("job")
    p = sub.add_parser("publish"); p.add_argument("job"); p.add_argument("--at"); p.add_argument("--platforms")
    sub.add_parser("list")
    args = ap.parse_args(argv)

    settings = load_settings(dry_run=args.dry_run or None)
    try:
        if args.cmd in {"plan", "make"}:
            job = Job.create(settings, args.brief, args.pillar)
            job.make_plan()
            _print_plan(job)
            if args.cmd == "plan":
                print(f"Next: revise it, or approve with:  python -m agent render {job.id}")
                return 0
            args.job = job.id
        if args.cmd == "revise":
            job = Job(settings, args.job)
            job.make_plan(feedback=args.feedback)
            _print_plan(job)
        elif args.cmd == "show":
            _print_plan(Job(settings, args.job))
        elif args.cmd in {"render", "make"}:
            job = Job(settings, args.job)
            print("Rendering... (HeyGen usually takes a few minutes per scene)")
            out = job.render()
            print(f"\nVideo ready: {out}\nWatch it, then post with:  python -m agent publish {job.id}")
        elif args.cmd == "publish":
            job = Job(settings, args.job)
            platforms = args.platforms.split(",") if args.platforms else None
            print(json.dumps(job.publish(platforms, args.at), indent=2))
        elif args.cmd == "list":
            for j in list_jobs(settings):
                print(f"{j['id']:<64} {str(j['pillar']):<18} {j['status']:<14} {j['brief'][:50]}")
            mix = pillar_mix(settings)
            total = sum(mix.values()) or 1
            print("\nMix: " + ", ".join(f"{k} {v} ({v * 100 // total}%)" for k, v in mix.items()))
    except Exception as e:  # show a clean message, details are in jobs/<id>/job.json
        print(f"Error: {e}", file=sys.stderr)
        return 1
    return 0
