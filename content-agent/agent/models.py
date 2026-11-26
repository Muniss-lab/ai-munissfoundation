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
    broll = "broll"  # full-screen stock cutaway (Pexels), voice continues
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


class VideoPlan(BaseModel):
    """What Claude writes from your brief. You approve this before any video is made."""

    title: str
    language: str
    hook: str = Field(description="First line, written to stop the scroll.")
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
    "required": ["title", "language", "hook", "scenes", "caption", "hashtags", "thumbnail_text"],
    "properties": {
        "title": {"type": "string"},
        "language": {"type": "string"},
        "hook": {"type": "string"},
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
