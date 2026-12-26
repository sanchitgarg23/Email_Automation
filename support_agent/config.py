"""Settings, read from environment variables or a local .env file."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    my_email: str = ""
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    temperature: float = 0.1
    company_name: str = "SG AI Automation"
    signature: str = "Sanchit Garg | SG AI Automation Team"
    max_drafts: int = 3
    search_results: int = 3
    poll_seconds: int = 120
    lookback_hours: int = 8
    api_token: str = ""
    knowledge_dir: Path = ROOT / "data"
    var_dir: Path = ROOT / "var"
    google_credentials: Path = ROOT / "credentials.json"
    google_token: Path = ROOT / "token.json"

    def __post_init__(self):
        for name in ("max_drafts", "search_results", "poll_seconds", "lookback_hours"):
            if getattr(self, name) < 1:
                raise ValueError(f"{name} must be at least 1")


def load_settings() -> Settings:
    load_dotenv(ROOT / ".env")
    env = os.environ.get
    return Settings(
        my_email=env("MY_EMAIL", "").strip(),
        groq_api_key=env("GROQ_API_KEY", "").strip(),
        groq_model=env("GROQ_MODEL", Settings.groq_model),
        temperature=float(env("MODEL_TEMPERATURE", Settings.temperature)),
        company_name=env("AGENCY_NAME", Settings.company_name),
        signature=env("EMAIL_SIGNATURE", Settings.signature),
        max_drafts=int(env("MAX_TRIALS", Settings.max_drafts)),
        search_results=int(env("RAG_K", Settings.search_results)),
        poll_seconds=int(env("POLL_INTERVAL_SECONDS", Settings.poll_seconds)),
        lookback_hours=int(env("LOOKBACK_HOURS", Settings.lookback_hours)),
        api_token=env("API_TOKEN", "").strip(),
    )
