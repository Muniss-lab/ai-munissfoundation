"""Step 1: Claude turns your brief into a scene-by-scene video plan."""
from __future__ import annotations

import json

import anthropic

from .models import VIDEO_PLAN_SCHEMA, Expression, Scene, Visual, VideoPlan
from .settings import Settings

MODEL = "claude-opus-5-5"

SYSTEM_PROMPT = """You write short-form video scripts that a creator will deliver as an AI avatar of themselves.

Who the creator is:
{creator}

Content style the creator wants (format and pacing only; never copy another creator's catchphrases,
branded frameworks or name - everything must be in this creator's own words and brand):
{style}

How to write:
- Write in the creator's own voice, first person, as they would actually speak it aloud. Plain spoken language; no stage directions inside the spoken text.
- Open with a hook line that earns the next three seconds.
- Aim for about {words} spoken words in total (roughly {seconds} seconds).
- Split the script into scenes of one to three sentences. Give each scene an expression that fits what is being said.
- Choose each scene's visual so the video does not stay on one talking shot:
  - "avatar": the creator on camera. Use it for the hook, personal points and the call to action.
  - "broll": a full-screen stock cutaway while the voice continues. Give broll_query 2-4 concrete visual search words (e.g. "students library laptop").
  - "screen": a screen recording with the creator in a corner bubble. Only use it when one of the available screen recordings fits, and set screen_asset to its exact file name.
  Start and end on "avatar". Set broll_query and screen_asset to null when they do not apply.
- on_screen_text: at most six words, or null.
- The caption is the social post text. Hashtags have no spaces; include #AIgenerated among them because the video uses an AI avatar.

Available screen recordings: {screens}"""


def write_plan(brief: str, settings: Settings, feedback: str | None = None,
               previous: VideoPlan | None = None, pillar: str | None = None) -> VideoPlan:
    if settings.dry_run:
        return _dry_run_plan(brief, settings)

    client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY
    seconds = settings.video.get("target_seconds", 45)
    screens = settings.screen_assets()
    system = SYSTEM_PROMPT.format(
        creator=json.dumps(settings.creator, ensure_ascii=False, indent=2),
        style="\n".join(f"- {s}" for s in _style_rules(settings)) or "- (none given)",
        words=int(seconds * 2.4),
        seconds=seconds,
        screens=", ".join(screens) if screens else "none (do not use the screen visual)",
    )
    user = f"Brief:\n{brief}\n\nLanguage: {settings.creator.get('default_language', 'English')}"
    if pillar and pillar in settings.pillars:
        user += f"\n\nContent pillar for this video: {pillar}\n{settings.pillars[pillar].get('focus', '')}"
    if previous and feedback:
        user += (
            f"\n\nThis is a revision. Previous plan:\n{previous.model_dump_json(indent=2)}"
            f"\n\nCreator's feedback:\n{feedback}"
        )

    response = client.beta.messages.create(
        model=MODEL,
        max_tokens=16000,
        system=system,
        messages=[{"role": "user", "content": user}],
        output_config={"effort": "high", "format": {"type": "json_schema", "schema": VIDEO_PLAN_SCHEMA}},
        # If a safety classifier declines, the API retries on a fallback model in the same call.
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
    if response.stop_reason == "refusal":
        detail = response.stop_details.explanation if response.stop_details else ""
        raise RuntimeError(f"Claude declined to write this script. {detail}")
    if response.stop_reason == "max_tokens":
        raise RuntimeError("The script was cut off; try a shorter target_seconds.")

    text = next(b.text for b in response.content if b.type == "text")
    plan = VideoPlan.model_validate_json(text)
    _check_screen_assets(plan, screens)
    return plan


def _style_rules(settings: Settings) -> list[str]:
    """Rules of the active style preset (config.yaml -> style.active), plus any extra rules."""
    style = settings.raw.get("style", {})
    presets = style.get("presets", {})
    active = style.get("active")
    if active and active not in presets:
        raise RuntimeError(f"style.active is '{active}', but there is no preset with that name in config.yaml")
    return list(presets.get(active, {}).get("rules", [])) + list(style.get("rules", []))


def _check_screen_assets(plan: VideoPlan, available: list[str]) -> None:
    """Fall back to B-roll if a scene names a screen recording that does not exist."""
    for scene in plan.scenes:
        if scene.visual == Visual.screen and scene.screen_asset not in available:
            scene.visual = Visual.broll
            scene.broll_query = scene.broll_query or scene.on_screen_text or "computer screen"
            scene.screen_asset = None


def _dry_run_plan(brief: str, settings: Settings) -> VideoPlan:
    screens = settings.screen_assets()
    scenes = [
        Scene(text=f"Most business owners are wasting ten hours a week. Here's how to fix it: {brief}.",
              expression=Expression.excited, on_screen_text="10 hours wasted every week"),
        Scene(text="Step one. Write down every task you did this week that a system could do for you.",
              expression=Expression.serious, visual=Visual.broll, broll_query="business owner laptop office",
              on_screen_text="Step 1: List it"),
        Scene(text="Step two. Hand the repeatable ones to AI. Here's the exact prompt I give my clients.",
              expression=Expression.friendly,
              visual=Visual.screen if screens else Visual.broll,
              screen_asset=screens[0] if screens else None,
              broll_query=None if screens else "laptop screen typing",
              on_screen_text="Step 2: Automate it"),
        Scene(text="Do this once, and you buy those hours back every single week. Follow for part two.",
              expression=Expression.excited, on_screen_text="Follow for part 2"),
    ]
    return VideoPlan(
        title=f"[DRY RUN] {brief}"[:90],
        language=settings.creator.get("default_language", "English"),
        hook=scenes[0].text,
        scenes=scenes,
        caption=f"{brief}: the 2-step system I use with my coaching clients.",
        hashtags=["#businesscoaching", "#AIforbusiness", "#entrepreneur", "#AIgenerated"],
        thumbnail_text="Get 10 hours back",
    )
