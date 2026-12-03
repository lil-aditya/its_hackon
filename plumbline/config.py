"""Runtime configuration, read from environment variables (and a local .env file)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

VERSION = "0.1.0"

# Paid-tier list prices in USD per 1M tokens (input, output), from
# https://ai.google.dev/gemini-api/docs/pricing as read on 2026-12-02.
# The free tier costs $0; we still report the paid-tier equivalent so the
# cost per run is honest for a production deployment.
PRICING_USD_PER_MTOK: dict[str, tuple[float, float]] = {
    "gemini-3.8-flash": (0.75, 3.75),  # rises to (1.50, 7.50) on 2027-01-01
    "gemini-3.5-flash-lite": (0.30, 2.50),
    "gemini-4-hydrogen": (1.50, 7.50),
}


@dataclass(frozen=True)
class Settings:
    api_key: str | None = field(
        default_factory=lambda: os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    )
    # Flash-Lite is the default: it is fast and cheap, it is what eval/RESULTS.md was measured with,
    # and it stayed available while the free tier's Flash capacity was saturated (503s). Flash is the
    # fallback; set PLUMBLINE_MODEL=gemini-3.8-flash to make it primary.
    model: str = field(default_factory=lambda: os.getenv("PLUMBLINE_MODEL", "gemini-3.5-flash-lite"))
    fallback_model: str = field(
        default_factory=lambda: os.getenv("PLUMBLINE_FALLBACK_MODEL", "gemini-3.8-flash")
    )
    max_concurrency: int = field(
        default_factory=lambda: int(os.getenv("PLUMBLINE_MAX_CONCURRENCY", "3"))
    )
    request_timeout_s: int = field(
        default_factory=lambda: int(os.getenv("PLUMBLINE_REQUEST_TIMEOUT", "90"))
    )
    replay_only: bool = field(
        default_factory=lambda: os.getenv("PLUMBLINE_REPLAY_ONLY", "0").lower() in ("1", "true", "yes")
    )
    free_tier: bool = field(
        default_factory=lambda: os.getenv("PLUMBLINE_FREE_TIER", "1").lower() in ("1", "true", "yes")
    )
    cache_dir: Path = field(
        default_factory=lambda: Path(os.getenv("PLUMBLINE_CACHE_DIR", str(ROOT / ".plumbline_cache")))
    )
    runs_dir: Path = field(default_factory=lambda: Path(os.getenv("PLUMBLINE_RUNS_DIR", str(ROOT / "runs"))))


def get_settings() -> Settings:
    return Settings()
