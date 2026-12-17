"""Data shapes shared across the pipeline."""
from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class Expression(str, Enum):
    """Facial / vocal expression for one scene. Mapped to provider settings in avatar.py and voice.py."""

    neutral = "neutral"
    friendly = "friendly"
    excited = "excited"
    serious = "serious"
    calm = "calm"
    empathetic = "empathetic"


class Visual(str, Enum):
    """What the viewer sees while this scene's line is spoken. Your voice plays throughout."""

    avatar = "avatar"  # you, talking to camera
    broll = "broll"  # full-screen stock cutaway (Pixabay/Pexels), voice continues
    screen = "screen"  # your screen recording full-screen, you in a small corner bubble


class Scene(BaseModel):
    text: str = Field(description="Exactly what you say in this scene.")
    expression: Expression = Expression.friendly
    on_screen_text: Optional[str] = Field(
        default=None, description="Short headline shown on screen during this scene."
    )
    visual: Visual = Visual.avatar
    broll_query: Optional[str] = Field(
        default=None, description="Stock-footage search words, for visual=broll."
    )
    screen_asset: Optional[str] = Field(
        default=None, description="File name in assets/screen/, for visual=screen."
    )
    background: Optional[str] = Field(
        default=None, description="Image to put behind you (you are cut out of your room), for "
                                  "visual=avatar. A path, or a file name in assets/backgrounds/.")


class VideoPlan(BaseModel):
    """What Claude writes from your brief. You approve this before any video is made."""

    title: str
    language: str
    angle: str = Field(default="", description="Story angle from the pillar, e.g. failure_postmortem.")
    hook: str = Field(description="First line, written to stop the scroll.")
    hook_options: list[str] = Field(
        default_factory=list, description="Alternative hooks considered; `hook` is the strongest.")
    comment_keyword: str = Field(
        default="", description="One word viewers comment to get something (drives comments).")
    wow_moment: str = Field(default="", description="The one surprising insight, number or reversal.")
    story_source: str = Field(
        default="none",
        description="story_bank:<id> | public_case:<name> | hypothetical | none",
    )
    scenes: list[Scene]
    caption: str = Field(description="Post text for social platforms.")
    hashtags: list[str]
    thumbnail_text: str

    @property
    def spoken_text(self) -> str:
        return " ".join(s.text for s in self.scenes)

    @property
    def word_count(self) -> int:
        return len(self.spoken_text.split())


# JSON schema sent to Claude's structured outputs (all objects closed, all fields required).
VIDEO_PLAN_SCHEMA: dict = {
    "type": "object",
    "additionalProperties": False,
    "required": ["title", "language", "angle", "hook", "wow_moment", "story_source", "scenes",
                 "caption", "hashtags", "thumbnail_text", "hook_options", "comment_keyword"],
    "properties": {
        "title": {"type": "string"},
        "language": {"type": "string"},
        "angle": {"type": "string"},
        "hook": {"type": "string"},
        "hook_options": {"type": "array", "items": {"type": "string"}},
        "comment_keyword": {"type": "string"},
        "wow_moment": {"type": "string"},
        "story_source": {"type": "string"},
        "scenes": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": [
                    "text", "expression", "on_screen_text", "visual", "broll_query", "screen_asset"
                ],
                "properties": {
                    "text": {"type": "string"},
                    "expression": {"type": "string", "enum": [e.value for e in Expression]},
                    "on_screen_text": {"type": ["string", "null"]},
                    "visual": {"type": "string", "enum": [v.value for v in Visual]},
                    "broll_query": {"type": ["string", "null"]},
                    "screen_asset": {"type": ["string", "null"]},
                },
            },
        },
        "caption": {"type": "string"},
        "hashtags": {"type": "array", "items": {"type": "string"}},
        "thumbnail_text": {"type": "string"},
    },
}


REVIEW_CRITERIA = ["hook", "wow_moment", "story", "specificity", "audience_fit", "pacing",
                   "retention", "shareability", "psychology", "flow"]


class Review(BaseModel):
    """Second-pass critique of a plan, used as the quality gate."""

    scores: dict[str, int]
    verdict: str
    fixes: list[str]

    def passes(self, min_score: int) -> bool:
        return all(self.scores.get(c, 0) >= min_score for c in REVIEW_CRITERIA)


REVIEW_SCHEMA: dict = {
    "type": "object",
    "additionalProperties": False,
    "required": ["scores", "verdict", "fixes"],
    "properties": {
        "scores": {
            "type": "object",
            "additionalProperties": False,
            "required": REVIEW_CRITERIA,
            "properties": {c: {"type": "integer"} for c in REVIEW_CRITERIA},
        },
        "verdict": {"type": "string"},
        "fixes": {"type": "array", "items": {"type": "string"}},
    },
}


class Idea(BaseModel):
    pillar: str
    angle: str
    title: str
    hook: str
    wow_moment: str
    story_source: str


IDEAS_SCHEMA: dict = {
    "type": "object",
    "additionalProperties": False,
    "required": ["ideas"],
    "properties": {
        "ideas": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": list(Idea.model_fields),
                "properties": {k: {"type": "string"} for k in Idea.model_fields},
            },
        }
    },
}
