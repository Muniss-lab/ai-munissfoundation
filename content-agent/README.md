# Muniss AI Content Agent

Turns a one-line brief into a finished, captioned short video of **you** (your AI avatar and
cloned voice), with B-roll and screen-recording cutaways, then posts it to your social accounts.
It is built for fast-paced business-coaching content about using AI.

```
brief ─► Claude writes script + scene plan ─► YOU APPROVE PLAN
      ─► HeyGen avatar (your face) + voice, one clip per scene
      ─► Pexels / your B-roll + your screen recordings
      ─► FFmpeg edit: cutaways, corner bubble, punch-in zooms, headlines, captions, music
      ─► YOU APPROVE VIDEO ─► Ayrshare posts / schedules to all platforms
```

Nothing is posted until you run `publish`.

## Scene types

| `visual` | What viewers see | Your voice |
|---|---|---|
| `avatar` | You talking to camera (every other shot zooms in) | ✔ |
| `broll`  | Full-screen stock or your own B-roll | ✔ continues |
| `screen` | Your screen recording, you in a corner bubble | ✔ continues |

Claude picks the mix; you can change any scene with `revise`.

## Accounts and keys you need

| Service | Used for | Key(s) in `.env` |
|---|---|---|
| Anthropic | Script and scene planning (Claude) | `ANTHROPIC_API_KEY` |
| HeyGen | Your avatar from your footage (+ voice clone) | `HEYGEN_API_KEY`, `HEYGEN_AVATAR_ID`, `HEYGEN_VOICE_ID` |
| ElevenLabs *(optional)* | Higher-quality voice clone | `ELEVENLABS_API_KEY`, `ELEVENLABS_VOICE_ID` |
| Pexels | Free stock B-roll | `PEXELS_API_KEY` |
| Ayrshare | Posting to YouTube, Instagram, Facebook, LinkedIn, TikTok, X | `AYRSHARE_API_KEY` |

Copy `.env.example` to `.env` and fill it in. `.env` is git-ignored; never commit it.

## Your footage → your avatar

Your footage is uploaded **to HeyGen**, never to this repository (the `assets/`, `footage/`
and `jobs/` folders are git-ignored).

1. In HeyGen, create a custom avatar (Instant / Digital Twin) and upload your footage:
   2–5 minutes of you talking to camera, eyes on the lens, steady camera, good front light,
   quiet room, natural gestures and a range of expressions (smile, serious, excited).
2. HeyGen asks you to record a short consent statement; this proves the avatar is you.
3. Clone your voice in HeyGen (or ElevenLabs) from 1–3 minutes of clean speech.
4. Copy the avatar ID and voice ID into `.env`.

## Your own media

- `assets/screen/` – screen recordings of the AI tools you demo (Claude picks one by file name, so name them clearly, e.g. `claude-sales-email-demo.mp4`).
- `assets/broll/` – your own B-roll; a file whose name matches a B-roll search word is used before stock footage.
- `assets/music/` – background track; set `video.music` in `config.yaml`.

## Install

```bash
cd content-agent
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
# FFmpeg is required: macOS `brew install ffmpeg`, Ubuntu `sudo apt install ffmpeg`
```

## Use

```bash
python -m agent plan "3 ways coaches can use AI to get clients"
python -m agent revise <job-id> "make the hook punchier, add a client story"
python -m agent render <job-id>        # approves the plan, makes jobs/<job-id>/final.mp4
python -m agent publish <job-id>       # approves the video, posts now
python -m agent publish <job-id> --at 2026-12-01T09:00:00Z --platforms instagram,youtube
python -m agent list
```

Try everything free first, with placeholder media and no API calls:

```bash
python -m agent --dry-run make "Use AI to save 10 hours a week"
python -m pytest -q
```

## Settings

`config.yaml` holds your niche, audience, tone, video length, caption colour, zoom, platforms
and voice provider. Edit it, then run `plan` again.

**Content mix.** `content_pillars` sets what the videos are about: 70% `business_coaching`,
30% `ai_employees`. If you don't name a pillar, the agent picks the one furthest below its share,
so the mix stays at 70/30. Choose one yourself with
`python -m agent plan "..." --pillar ai_employees`; `list` shows the current mix.

Video formats are presets under `style.presets`; switch with `style.active`:

- `indian_business_coach` (default): energetic stage-speaker format for Indian SME owners, in English, with a practical 3-step system, Indian business examples and a client story.
- `fast_paced_ai_coach`: fast-cut, framework-led format.

Presets copy a *format* only. Scripts are always written in your own words, stories and brand.

## AI disclosure

Every caption includes `#AIgenerated`. YouTube, Instagram, Facebook and TikTok also ask you to
switch on their "AI-generated / altered content" label for realistic AI video of a person;
confirm that is set for your accounts (in Ayrshare's options or in each app).

## Status

First version. The HeyGen, ElevenLabs, Pexels and Ayrshare request formats are written from
their public APIs but have **not yet been run against the live services**. Check each one on the
first real run with your keys. The dry run is fully tested end to end.
