"""Central configuration.

Non-secret settings (model + API base URL) live here in code as the source of
truth. Secrets (API keys) are read from the environment / .env file and are never
committed. You can still override the model or base URL via env vars if needed.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent

load_dotenv(PROJECT_ROOT / ".env")

# ── Model settings (edit here, not in .env) ──────────────────────────────────
DEFAULT_BASE_URL = "https://api.tokenfactory.nebius.com/v1/"
DEFAULT_MODEL = "zai-org/GLM-5.2"


def get_api_key() -> str:
    """Return the Nebius Token Factory API key from any of the supported env vars."""
    for name in ("NEBIUS_TOKEN_FACTORY_API_KEY", "NEBIUS_API_KEY", "NEBIUS_KEY"):
        value = os.environ.get(name)
        if value:
            return value.strip()
    raise RuntimeError(
        "No Nebius API key found. Set NEBIUS_TOKEN_FACTORY_API_KEY in your .env file."
    )


BASE_URL = os.environ.get("NEBIUS_BASE_URL", DEFAULT_BASE_URL)
MODEL = os.environ.get("NEBIUS_MODEL", DEFAULT_MODEL)


def get_tavily_key() -> str | None:
    """Return the Tavily API key if configured, else None."""
    value = os.environ.get("TAVILY_API_KEY")
    return value.strip() if value else None


def tavily_available() -> bool:
    return bool(get_tavily_key())


# Where generated compositions / renders live.
PROJECTS_DIR = PROJECT_ROOT / "projects"
PROJECTS_DIR.mkdir(exist_ok=True)
