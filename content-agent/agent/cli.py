"""Command line:  python -m agent <command>

  ideas [--count 10]        video ideas across pillars/angles, each with its wow moment
  plan "brief"              Claude writes the script and scene plan, then scores it and
                            rewrites it until it passes the quality gate (Claude cost only)
       [--pillar P] [--angle A]
  revise <job> "feedback"   rewrite the plan with your changes
  show <job>                print the plan
  render <job>              approve the plan: make voice, avatar, B-roll, edit -> final.mp4
  publish <job> [--at ISO]  approve the video: post now, or schedule (e.g. 2026-12-01T09:00:00Z)
        [--next-slot]       schedule at the next free time in your posting calendar
  looks                     list your HeyGen looks and voices with their IDs
  sfx                       download the free sound-effect pack (Mixkit) into assets/sfx/
  stats                     fetch views/shares/saves for posted videos; feeds the learning loop
  screen <spec.json> <name> generate an animated AI screen (chat / calendar / report) into assets/screen/
  list                      all jobs and their status
  make "brief"              plan + render in one go (still stops before posting)

Add --dry-run to any command to test the whole flow without API keys or cost.
"""
from __future__ import annotations

import argparse
import json
import sys

from . import analytics, schedule, screens, script_writer
from .pipeline import Job, list_jobs, pillar_mix
from .settings import load_settings


def _print_plan(job: Job) -> None:
    p = job.plan
    print(f"\nJob: {job.id}\nLook: {job.state.get('look') or 'default'}\nPillar: {job.state.get('pillar')}  |  Angle: {p.angle}\nTitle: {p.title}\n"
          f"Language: {p.language}  |  ~{p.word_count} words")
    print(f"WOW MOMENT: {p.wow_moment}\nStory: {p.story_source}\nComment keyword: {p.comment_keyword}")
    if p.hook_options:
        print("Hooks considered (first line uses the best):")
        for h in p.hook_options:
            print(f"   {'*' if h.strip() == p.hook.strip() else '-'} {h}")
    if p.story_source.startswith("public_case"):
        print("  ! Public case: fact-check the details before publishing.")
    elif p.story_source == "hypothetical":
        print("  ! Hypothetical example: add a real story to stories.yaml for a stronger video.")
    review = job.state.get("review")
    if review:
        scores = "  ".join(f"{k} {v}" for k, v in review["scores"].items())
        mark = "PASSED" if job.state.get("quality_passed") else "BELOW TARGET - consider revise"
        print(f"Quality: {scores}  [{mark}]")
    print()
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
        c.add_argument("--angle", help="e.g. failure_postmortem, success_breakdown (default: Claude picks)")
        c.add_argument("--look", help="HeyGen look name from config.yaml avatar.looks")
    i = sub.add_parser("ideas")
    i.add_argument("--count", type=int, default=10)
    i.add_argument("--topic")
    r = sub.add_parser("revise"); r.add_argument("job"); r.add_argument("feedback")
    sub.add_parser("show").add_argument("job")
    sub.add_parser("render").add_argument("job")
    p = sub.add_parser("publish"); p.add_argument("job"); p.add_argument("--at"); p.add_argument("--platforms")
    p.add_argument("--next-slot", action="store_true", help="schedule at the next free time in your calendar")
    sub.add_parser("stats")
    sub.add_parser("looks", help="list your HeyGen looks and voices with their IDs")
    sfx = sub.add_parser("sfx", help="download the free (CC0) cinematic sound-effect kit into assets/sfx/")
    sfx.add_argument("--force", action="store_true", help="download again, replacing the files there")
    sfx.add_argument("--mixkit", action="store_true", help="the older, smaller Mixkit pack instead")
    g = sub.add_parser("screen"); g.add_argument("spec", help="JSON file describing the screen"); g.add_argument("name")
    sub.add_parser("list")
    args = ap.parse_args(argv)

    settings = load_settings(dry_run=args.dry_run or None)
    try:
        if args.cmd in {"plan", "make"}:
            job = Job.create(settings, args.brief, args.pillar, args.angle, args.look)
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
            at = schedule.next_slot(settings) if args.next_slot else args.at
            if at:
                print(f"Scheduling for {at} (UTC)")
            print(json.dumps(job.publish(platforms, at), indent=2))
        elif args.cmd == "screen":
            out = screens.generate(json.loads(open(args.spec, encoding="utf-8").read()), args.name, settings)
            print(f"AI screen ready: {out}\nScripts can now use it as screen_asset '{out.name}'.")
        elif args.cmd == "sfx":
            from .effects import download_sfx_kit, download_sfx_pack
            files = download_sfx_pack(settings) if args.mixkit else download_sfx_kit(settings, args.force)
            for f in files:
                print(f"  {f.name}")
            print("Sound effects ready in assets/sfx/. Replace any file with your own to change it.")
        elif args.cmd == "looks":
            from .avatar import list_looks_and_voices
            found = list_looks_and_voices(settings)
            print("Looks (copy the ones you want into config.yaml -> avatar.looks):")
            for l in found["looks"]:
                print(f"  {l['type']:<14} {l['id']:<40} {l['name']}")
            print("\nVoices (put yours in .env as HEYGEN_VOICE_ID):")
            for v in found["voices"]:
                print(f"  {v['id']:<40} {v['name']}  ({v['language']})")
        elif args.cmd == "stats":
            rows = analytics.refresh_all(settings)
            if not rows:
                print("No posted videos with stats yet.")
            for n, r in enumerate(rows, 1):
                t = r["total"]
                print(f"{n:>2}. score {r['score']:>9,.0f} | views {t['views']:>7,} shares {t['shares']:>5,} "
                      f"saves {t['saves']:>5,} comments {t['comments']:>5,} | [{r['pillar']}/{r['angle']}] {r['title']}")
            if rows:
                print("\nNew scripts now learn from the top and bottom of this list.")
        elif args.cmd == "ideas":
            ideas = script_writer.suggest_ideas(settings, args.count, pillar_mix(settings), args.topic)
            for n, idea in enumerate(ideas, 1):
                print(f"{n:>2}. [{idea.pillar} / {idea.angle}] {idea.title}\n"
                      f"    Hook: {idea.hook}\n    Wow:  {idea.wow_moment}\n    Story: {idea.story_source}")
                print(f"    -> python -m agent plan \"{idea.title}\" --pillar {idea.pillar} --angle {idea.angle}\n")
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
