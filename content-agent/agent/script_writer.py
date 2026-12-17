"""Step 1: Claude turns your brief into a scene-by-scene video plan, then a second pass scores it.

Three Claude calls live here:
  write_plan   - brief (+ pillar, angle, story bank) -> VideoPlan
  review_plan  - VideoPlan -> Review (scores 1-10 and concrete fixes); the quality gate
  suggest_ideas - a batch of video ideas across pillars and angles, each with its wow moment
"""
from __future__ import annotations

import json

import anthropic
import yaml

from .models import (IDEAS_SCHEMA, REVIEW_CRITERIA, REVIEW_SCHEMA, VIDEO_PLAN_SCHEMA, Expression,
                     Idea, Review, Scene, VideoPlan, Visual)
from .analytics import performance_summary
from .settings import ROOT, Settings

MODEL = "claude-opus-5-5"

WRITER_PROMPT = """You write short-form video scripts that a business coach will deliver as an AI avatar of themselves.

Who the creator is:
{creator}

Content style (format and pacing only; never copy another creator's catchphrases, branded
frameworks, programme names or stories - everything must be in this creator's own words and brand):
{style}

The wow moment (most important):
- Every video is built around ONE wow moment: a surprising number, a counter-intuitive truth, or a
  reversal ("revenue went up the year the owner worked less"). Write it in wow_moment.
- Tease it in the hook, deliver it within the first 40% of the video, and make the rest prove it.
- It must surprise an experienced owner doing ₹5 crore+ a year, not a beginner.

Built for reach (short-video platforms rank on watch-through, rewatches, shares, saves, comments):
- Hooks: write 5 different hooks in hook_options (a painful question, a shocking number, a
  contrarian claim, a story cold-open, a warning). Put the strongest in hook; scene 1 starts with it
  word for word. No greeting, no name, no "in this video". Scene 1's on_screen_text restates the
  hook in at most six words so it works on mute.
- Open a loop in the first 5 seconds ("the second mistake is the one that cost him ₹2 crore") and
  close it near the end, so people stay to find out.
- Something new every 3-5 seconds: a number, a turn in the story, a visual change. Cut every
  sentence that does not earn its place.
- Make it worth sharing: one line an owner would forward to a partner or friend ("send this to the
  founder who still answers every client call").
- End on the takeaway, then a comment trigger ("Comment {keyword_hint} and I'll send you the
  checklist"); put that one word in comment_keyword. The last line should lead naturally back
  into the first, so the video loops.
- Make it worth saving: a clear numbered list or a number people will want to come back to.

Plain language (anyone must understand, even someone with little schooling):
- Short, everyday words and short sentences. No jargon ("process", "automation", "scale", "workflow")
  unless it is explained at once with an everyday picture.
- Explain every idea with something the viewer sees daily: a recipe, a shop, a phone, WhatsApp, tea.
  "A system is like a recipe: write the steps once, and anyone can follow them."
  "An AI employee is a helper on your phone that replies to customers, day and night."
- One idea per sentence. Say the key idea twice in different words.

Flow (the script must sound like one connected thought, never a list of separate lines):
- Every sentence answers the question the previous sentence raised. Join them with natural spoken
  bridges: "but", "so", "that's why", "because", "and here's the thing", "now", "which means",
  "the result?". Use the "but / therefore" rule: never "and then... and then...".
- Each step says why it follows from the last one ("Once you have that list, step 2 is...").
- Repeat one key word to link ideas (decision → decisions → decision log), so the viewer never
  loses the thread.
- Read it aloud: if a sentence could be moved elsewhere without changing the meaning, it is not
  connected yet. Rewrite it.

Viewer psychology (use it to earn attention honestly; never mislead, never promise what the
video does not deliver):
- Audience call-out: the first sentence tells business owners it is for THEM ("If you run a business…",
  "Every business owner…", "Your business…") or names their pain (staff, customers, being stuck). A story
  hook must link the story to the owner's own business in the first 3 seconds.
- Curiosity gap: the hook raises a question the viewer badly wants answered and the answer comes
  later, never in the first line.
- Self-relevance: speak to "you" and mirror the owner's own day in specific detail (the 11 pm
  client call, the holiday spent on WhatsApp) so they think "this is about me".
- Loss aversion and stakes: show what staying the same costs them (money, time, family, growth)
  before showing the gain.
- Re-hook every 8-10 seconds with a short turn that resets attention ("but that's not the real
  problem", "here's the part nobody tells you", "step two is where most owners fail").
- Zeigarnik effect: number the steps up front ("three steps") so viewers stay to complete the set.
- Contrast: before/after, wrong/right, them/you; the brain notices differences.
- Social proof and authority: a real story, a real number, or the creator's own experience.
- Payoff and reward: deliver exactly what the hook promised, then give a free next step (the
  comment trigger) as a reward for watching to the end.
- Aspiration: show where these systems lead. Reference real Indian business leaders and companies
  (Tata, Reliance, Infosys, Wipro, Mahindra...) as proof that big groups run on systems, using only
  widely reported facts (e.g. "Dhirubhai Ambani started Reliance as a small trading firm"). Never
  suggest they endorse the creator, never invent quotes, and never promise the viewer will become as
  rich as them; the promise is the next step, not the outcome.
- For the edit, plan pictures that show the feeling, not the words: the stressed owner, the
  empty beach chair, the team deciding without them. Vary visuals so the eye gets something new.

Stories (honesty rules - never break these):
- Prefer a story from the creator's story bank below. Use only the facts written there; never add
  numbers, names or details that are not in the story. Set story_source to "story_bank:<id>".
- For success stories, show the exact decisions and the turning point. For failures, show the
  exact moment it went wrong and the warning signs that were ignored.
- If no story fits, you may use a well-known public business case (story_source
  "public_case:<company>") using only widely reported facts, or a clearly labelled hypothetical
  ("Picture an agency doing ₹8 crore...", story_source "hypothetical").
- Never present an invented client or invented result as real. Never promise income.

Script rules:
- Write in the creator's voice, first person, as spoken aloud. No stage directions in the text.
- Spoken text is read by a voice clone: write numbers, money and percentages the way they are said
  ("twelve crore", "forty percent", "two lakh"), never symbols like ₹, %, "Cr" or "L". Use the
  symbols and digits in on_screen_text instead, where viewers read them.
- About {words} spoken words in total (roughly {seconds} seconds).
- Scenes of one to three sentences, each with an expression that fits what is said.
- Visuals: "avatar" (on camera; use for the hook, the wow moment, the story's key line and the
  call to action), "broll" (full-screen cutaway, voice continues; give broll_query 2-3 plain words
  naming what a stock clip literally shows: people, objects, places, e.g. "handshake office",
  "woman phone night", "team meeting"; no abstract ideas like "growth" or "competitor"), "screen" (screen recording with the creator in a corner bubble; only with one of
  the available recordings, set screen_asset to its exact file name). Start and end on "avatar";
  change visual at least every two scenes. Set unused fields to null.
- on_screen_text: at most six words, or null. Use it for the wow number and each step.
- caption: social post text; its first line is a hook, its last line repeats the comment trigger. hashtags: no spaces, include #AIgenerated (the video uses an AI avatar).

Available screen recordings: {screens}

The creator's story bank:
{stories}

What has worked on the creator's own channels so far (learn from the winners' hooks, angles and
stories; avoid what the weakest ones did):
{performance}"""

REVIEW_PROMPT = """You are a demanding content strategist for a business coach whose audience is Indian
owners of service businesses doing ₹5 crore+ revenue and ₹1 crore+ profit a year.
Score this video plan from 1 to 10 on each criterion, as that audience would feel it:

- hook: would an owner stop scrolling in the first 2 seconds?
- wow_moment: is there one genuinely surprising insight, number or reversal, delivered early?
- story: is there a concrete success or failure story with a clear turning point / failure point?
  It must follow the honesty rules: no invented clients or numbers presented as real.
- specificity: real numbers, real situations, nothing generic or obvious.
- audience_fit: speaks peer-to-peer to experienced owners, not beginners.
- pacing: short lines, visual changes, nothing that drags.
- retention: open loop early and closed late, something new every few seconds, ending that loops
  back to the start; would people watch to the end and rewatch?
- shareability: is there a line an owner would forward, a reason to save, a clear comment trigger?
- flow: every sentence follows from the one before with a clear spoken bridge (but, so, that's why,
  because); steps say why they follow; no sentence could be moved without breaking the meaning.
- psychology: curiosity gap in the hook, self-relevant detail, clear stakes, a re-hook every 8-10
  seconds, numbered steps, contrast, and a payoff that keeps the hook's promise.

Be strict: 8 means genuinely strong. Give concrete, specific fixes for anything below 9."""


# --------------------------------------------------------------------------------------
def load_stories(settings: Settings) -> list[dict]:
    path = settings.raw.get("stories_file") or ROOT / "stories.yaml"
    try:
        data = yaml.safe_load(open(path)) or {}
    except FileNotFoundError:
        return []
    return [s for s in data.get("stories", []) if isinstance(s, dict) and s.get("id")]


def _style_rules(settings: Settings) -> list[str]:
    """Rules of the active style preset (config.yaml -> style.active), plus any extra rules."""
    style = settings.raw.get("style", {})
    presets = style.get("presets", {})
    active = style.get("active")
    if active and active not in presets:
        raise RuntimeError(f"style.active is '{active}', but there is no preset with that name in config.yaml")
    return list(presets.get(active, {}).get("rules", [])) + list(style.get("rules", []))


def _call_json(system: str, user: str, schema: dict, effort: str) -> dict:
    client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY
    response = client.beta.messages.create(
        model=MODEL,
        max_tokens=16000,
        system=system,
        messages=[{"role": "user", "content": user}],
        output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
        # If a safety classifier declines, the API retries on a fallback model in the same call.
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
    if response.stop_reason == "refusal":
        detail = response.stop_details.explanation if response.stop_details else ""
        raise RuntimeError(f"Claude declined this request. {detail}")
    if response.stop_reason == "max_tokens":
        raise RuntimeError("Claude's answer was cut off; try a shorter video (video.target_seconds).")
    return json.loads(next(b.text for b in response.content if b.type == "text"))


def _pillar_text(settings: Settings, pillar: str | None, angle: str | None) -> str:
    if not pillar or pillar not in settings.pillars:
        return ""
    p = settings.pillars[pillar]
    angles = p.get("angles", {})
    if angle:
        if angle not in angles:
            raise RuntimeError(f"Unknown angle '{angle}' for {pillar}. Choose from: {', '.join(angles)}")
        angle_text = f"Angle (use this one): {angle} - {angles[angle]}"
    else:
        angle_text = "Pick the angle that makes the strongest video for this brief:\n" + "\n".join(
            f"- {k}: {v}" for k, v in angles.items())
    return f"\n\nContent pillar: {pillar}\n{p.get('focus', '')}\n\n{angle_text}"


# --------------------------------------------------------------------------------------
def write_plan(brief: str, settings: Settings, feedback: str | None = None,
               previous: VideoPlan | None = None, pillar: str | None = None,
               angle: str | None = None) -> VideoPlan:
    if settings.dry_run:
        return _dry_run_plan(brief, settings, angle)

    seconds = settings.video.get("target_seconds", 45)
    screens = settings.screen_assets()
    stories = load_stories(settings)
    system = WRITER_PROMPT.format(
        creator=json.dumps(settings.creator, ensure_ascii=False, indent=2),
        style="\n".join(f"- {s}" for s in _style_rules(settings)) or "- (none given)",
        words=int(seconds * 2.4),
        seconds=seconds,
        screens=", ".join(screens) if screens else "none (do not use the screen visual)",
        stories=yaml.safe_dump(stories, allow_unicode=True, sort_keys=False) if stories
        else "(empty - use a public case or a clearly labelled hypothetical)",
        performance=performance_summary(settings),
        keyword_hint=settings.creator.get("comment_keyword_hint", "SCALE"),
    )
    user = f"Brief:\n{brief}\n\nLanguage: {settings.creator.get('default_language', 'English')}"
    user += _pillar_text(settings, pillar, angle)
    if previous and feedback:
        user += (f"\n\nThis is a revision. Previous plan:\n{previous.model_dump_json(indent=2)}"
                 f"\n\nWhat must change:\n{feedback}")

    plan = VideoPlan.model_validate(_call_json(system, user, VIDEO_PLAN_SCHEMA, "high"))
    _check_story_source(plan, stories)
    _check_screen_assets(plan, screens)
    return plan


def review_plan(plan: VideoPlan, settings: Settings, pillar: str | None = None) -> Review:
    if settings.dry_run:
        return Review(scores={c: 9 for c in REVIEW_CRITERIA}, verdict="(dry run) not reviewed", fixes=[])
    stories = load_stories(settings)
    user = (f"Pillar: {pillar}\n\nStory bank (the only facts a story_bank story may use):\n"
            f"{yaml.safe_dump(stories, allow_unicode=True, sort_keys=False) if stories else '(empty)'}"
            f"\n\nPlan:\n{plan.model_dump_json(indent=2)}")
    return Review.model_validate(_call_json(REVIEW_PROMPT, user, REVIEW_SCHEMA, "medium"))


def suggest_ideas(settings: Settings, count: int, pillar_counts: dict[str, int],
                  topic: str | None = None) -> list[Idea]:
    if settings.dry_run:
        return [Idea(pillar=p, angle=next(iter(settings.pillars[p].get("angles", {"framework": ""}))),
                     title=f"[DRY RUN] idea {i + 1}", hook="...", wow_moment="...", story_source="hypothetical")
                for i, p in enumerate(_spread(settings, count))]
    stories = load_stories(settings)
    pillars = {k: {"share": v.get("share"), "focus": v.get("focus"), "angles": v.get("angles", {})}
               for k, v in settings.pillars.items()}
    system = WRITER_PROMPT.split("Script rules:")[0].format(
        creator=json.dumps(settings.creator, ensure_ascii=False, indent=2),
        style="\n".join(f"- {s}" for s in _style_rules(settings)) or "- (none given)",
        keyword_hint=settings.creator.get("comment_keyword_hint", "SCALE"),
    ) + "\n\nWhat has worked on the creator's channels so far:\n" + performance_summary(settings)
    user = (f"Suggest {count} video ideas. Split them across pillars by these shares and spread the "
            f"angles; include both success and failure stories. Each must have a real wow moment.\n\n"
            f"Pillars:\n{yaml.safe_dump(pillars, allow_unicode=True, sort_keys=False)}\n"
            f"Videos made so far per pillar: {pillar_counts}\n"
            f"{'Topic focus: ' + topic if topic else ''}\n\nStory bank:\n"
            f"{yaml.safe_dump(stories, allow_unicode=True, sort_keys=False) if stories else '(empty)'}")
    return [Idea.model_validate(i) for i in _call_json(system, user, IDEAS_SCHEMA, "high")["ideas"]]


# --------------------------------------------------------------------------------------
def _spread(settings: Settings, count: int) -> list[str]:
    names = list(settings.pillars)
    out, counts = [], {n: 0 for n in names}
    for i in range(count):
        p = max(names, key=lambda n: settings.pillars[n].get("share", 0) * (i + 1) - counts[n])
        counts[p] += 1
        out.append(p)
    return out


def _check_story_source(plan: VideoPlan, stories: list[dict]) -> None:
    """A plan may only claim a story-bank story that actually exists."""
    if plan.story_source.startswith("story_bank:"):
        sid = plan.story_source.split(":", 1)[1].strip()
        if sid not in {s["id"] for s in stories}:
            raise RuntimeError(f"The plan cites story '{sid}', which is not in stories.yaml. Run revise.")


def _check_screen_assets(plan: VideoPlan, available: list[str]) -> None:
    """Fall back to B-roll if a scene names a screen recording that does not exist."""
    for scene in plan.scenes:
        if scene.visual == Visual.screen and scene.screen_asset not in available:
            scene.visual = Visual.broll
            scene.broll_query = scene.broll_query or scene.on_screen_text or "computer screen"
            scene.screen_asset = None


def _dry_run_plan(brief: str, settings: Settings, angle: str | None = None) -> VideoPlan:
    screens = settings.screen_assets()
    scenes = [
        Scene(text="Picture an agency doing eight crore a year. The owner works seventy hours a week. Revenue hasn't moved in three years.",
              expression=Expression.serious, on_screen_text="₹8 Cr. Stuck for 3 years"),
        Scene(text="Here's what nobody tells you. The year he worked less, revenue went up forty percent.",
              expression=Expression.excited, on_screen_text="Worked less. Grew 40%."),
        Scene(text="Step one. He stopped being the person every client calls.",
              expression=Expression.serious, visual=Visual.broll, broll_query="business meeting office team",
              on_screen_text="Step 1: Exit the client calls"),
        Scene(text="Step two. He gave his follow-ups to an AI employee that never forgets a lead.",
              expression=Expression.friendly,
              visual=Visual.screen if screens else Visual.broll,
              screen_asset=screens[0] if screens else None,
              broll_query=None if screens else "laptop crm dashboard",
              on_screen_text="Step 2: AI follow-ups"),
        Scene(text="Your business can only grow as big as your second line. Follow for the full system.",
              expression=Expression.excited, on_screen_text="Build your second line"),
    ]
    return VideoPlan(
        title=f"[DRY RUN] {brief}"[:90],
        language=settings.creator.get("default_language", "English"),
        angle=angle or "success_breakdown",
        hook=scenes[0].text,
        hook_options=[scenes[0].text, "Your ₹8 crore business has a ceiling. It's you.",
                      "I watched an owner work less and grow 40%. Here's how."],
        comment_keyword="SCALE",
        wow_moment="Revenue went up 40% in the year the owner worked fewer hours.",
        story_source="hypothetical",
        scenes=scenes,
        caption=f"{brief}: the 2 decisions that unstuck an ₹8 Cr agency.",
        hashtags=["#businesscoaching", "#entrepreneur", "#AIemployees", "#AIgenerated"],
        thumbnail_text="Worked less. Grew 40%.",
    )
