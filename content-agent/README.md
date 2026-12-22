# Muniss AI Content Agent

Turns a one-line brief into a finished, captioned short video of **you** (your AI avatar and
cloned voice), with B-roll and screen-recording cutaways, then posts it to your social accounts.
It is built for fast-paced business-coaching content about using AI.

```
brief ─► Claude writes script + scene plan ─► YOU APPROVE PLAN
      ─► HeyGen avatar (your face) + voice, one clip per scene
      ─► Pixabay or Pexels / your B-roll + your screen recordings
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
| Pixabay | Free stock B-roll (used first when set) | `PIXABAY_API_KEY` (environment variable; Pixabay takes the key in the URL, so a header secret can't carry it) |
| Pexels | Free stock B-roll | `PEXELS_API_KEY` or a network secret for `api.pexels.com` |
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

## Generated AI screens

For "AI employee" scenes you don't have to record anything: the agent draws animated,
unbranded app screens and saves them as screen assets.

```bash
python -m agent screen examples/screens/ai-lead-reply.json ai-lead-reply        # AI chatting with a lead
python -m agent screen examples/screens/calendar-booking.json calendar-booking  # meeting booked by AI
python -m agent screen examples/screens/daily-report.json daily-report          # AI daily report
```

Edit the JSON to change the conversation, names, numbers or times. Every generated screen is
labelled "ILLUSTRATIVE DEMO"; for tutorials of real apps, record the real screen instead.
In vertical videos, screens sit in a box between the headline and the captions, with you in the
corner; a screen longer than its scene is sped up (up to 3×) so it finishes on time.
Needs Node.js: `cd screens && npm install && npx playwright install chromium`.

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

**Stories and the wow moment.** Every script is built around one *wow moment* (a surprising
number, counter-intuitive truth or reversal) and, where possible, a real success or failure story.

- Copy `stories.example.yaml` to `stories.yaml` and add your real, anonymised client stories:
  the situation, the turning point (success) or failure point (failure), the result in numbers,
  the lesson and the surprising bit. `stories.yaml` is git-ignored, so it stays private.
- Scripts use only the facts in your stories. With no matching story Claude uses a well-known
  public case (flagged for you to fact-check) or a clearly labelled hypothetical. It never
  presents an invented client or result as real.
- Each pillar has story angles: `success_breakdown`, `failure_postmortem`, `success_vs_failure`,
  `myth_bust`, `framework`; and for AI employees `ai_employee_in_action`, `before_after`,
  `cost_vs_hire`, `ai_failure`. Pick one with `--angle`, or let Claude choose.
- **Quality gate:** a second Claude pass scores every plan 1–10 on hook, wow moment, story,
  specificity, audience fit and pacing, and rewrites it (up to 2 times) until every score reaches
  8. Scores show with the plan; tune them under `quality` in `config.yaml`.
- `python -m agent ideas --count 10` suggests a batch of ideas across pillars and angles, each
  with its hook and wow moment, plus the command to make it.

**Built for reach.** Short-video platforms push videos that people watch to the end, rewatch,
share, save and comment on. Every script is written for that:

- 5 hooks written per video (question, shocking number, contrarian claim, story cold-open,
  warning); the strongest opens the video word for word, and is on screen for viewers on mute.
- An open loop in the first 5 seconds, closed near the end; something new every 3–5 seconds.
- A line worth forwarding, a list or number worth saving, and a comment-keyword trigger
  ("Comment SCALE…") in both the video and the caption. The ending leads back into the start so
  the video loops.
- 30–45 second videos by default (`video.target_seconds`).
- The quality gate also scores **retention** and **shareability**.

**Learning loop.** `python -m agent stats` pulls views, likes, comments, shares and saves for every
posted video (via Ayrshare) and ranks them, weighting shares and saves highest. From the third
video with data, every new script and idea is told which hooks, angles and stories worked best
on *your* audience, and which flopped.

**Posting calendar.** `python -m agent publish <job> --next-slot` schedules the video at the next
free time in `publishing.post_times` / `post_days` (India time by default). Posting consistently
matters; replace the starting times with the best times your own Instagram/YouTube insights show.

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
