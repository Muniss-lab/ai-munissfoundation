"""Loads config.yaml (your preferences) and .env (your API keys)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent


@dataclass
class Settings:
    raw: dict
    dry_run: bool
    jobs_dir: Path = field(default_factory=lambda: ROOT / "jobs")
    assets_dir: Path = field(default_factory=lambda: ROOT / "assets")

    # --- convenience accessors -------------------------------------------------
    @property
    def creator(self) -> dict:
        return self.raw.get("creator", {})

    @property
    def video(self) -> dict:
        return self.raw.get("video", {})

    @property
    def pillars(self) -> dict:
        return self.raw.get("content_pillars", {})

    @property
    def voice_provider(self) -> str:
        return self.raw.get("voice", {}).get("provider", "heygen")

    @property
    def platforms(self) -> list[str]:
        return self.raw.get("publishing", {}).get("platforms", [])

    @property
    def require_approval(self) -> bool:
        return self.raw.get("publishing", {}).get("require_approval", True)

    def screen_assets(self) -> list[str]:
        d = self.assets_dir / "screen"
        return sorted(p.name for p in d.glob("*") if p.suffix.lower() in {".mp4", ".mov", ".mkv", ".webm"}) if d.exists() else []

    @staticmethod
    def env(name: str, required: bool = True) -> str | None:
        value = os.environ.get(name)
        if required and not value:
            raise RuntimeError(
                f"{name} is not set. Add it to content-agent/.env (see .env.example), "
                "or run with --dry-run to test without API keys."
            )
        return value


def load_settings(config_path: Path | None = None, dry_run: bool | None = None) -> Settings:
    load_dotenv(ROOT / ".env")
    path = config_path or ROOT / "config.yaml"
    raw = yaml.safe_load(path.read_text()) if path.exists() else {}
    if dry_run is None:
        dry_run = os.environ.get("DRY_RUN", "").lower() in {"1", "true", "yes"}
    s = Settings(raw=raw, dry_run=dry_run)
    if os.environ.get("JOBS_DIR"):
        s.jobs_dir = Path(os.environ["JOBS_DIR"])
    s.jobs_dir.mkdir(parents=True, exist_ok=True)
    return s
