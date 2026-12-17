"""Typed environment configuration with fail-fast validation."""

import os
from dataclasses import dataclass


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or not str(raw).strip():
        return default
    try:
        return int(str(raw).strip())
    except ValueError:
        return default


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None or not str(raw).strip():
        return default
    return str(raw).strip().lower() in ("true", "1", "yes", "on")


@dataclass(frozen=True)
class Config:
    SMTP_SERVER: str = os.getenv("SMTP_SERVER", "smtp.gmail.com").strip()
    SMTP_PORT: int = _env_int("SMTP_PORT", 587)
    SMTP_USER: str = os.getenv("SMTP_USER", "").strip()
    SMTP_PASS: str = os.getenv("SMTP_PASS", "").strip()
    IMAP_SERVER: str = os.getenv("IMAP_SERVER", "imap.gmail.com").strip()
    IMAP_PORT: int = _env_int("IMAP_PORT", 993)

    SENDER_NAME: str = os.getenv(
        "SENDER_NAME", "Shahedul Islam | InSight AI Consultancy"
    ).strip()
    REPLY_TO: str = os.getenv("REPLY_TO", "").strip() or os.getenv("SMTP_USER", "").strip()
    DEFAULT_CALENDAR_LINK: str = os.getenv(
        "DEFAULT_CALENDAR_LINK",
        "https://calendly.com/shahedul-islam-upskillconsultancy/30min",
    ).strip()
    COMPANY_ADDRESS: str = os.getenv(
        "COMPANY_ADDRESS",
        "UpSkill Consultancy Inc., Suite-LL11, 82-11 37th Avenue, Jackson Heights, NY 11372",
    ).strip()

    LEADS_CSV: str = os.getenv("LEADS_CSV", "data/leads.csv").strip()
    SUPPRESSION_CSV: str = os.getenv("SUPPRESSION_CSV", "data/suppression.csv").strip()
    STATE_DB: str = os.getenv("STATE_DB", "email_state.db").strip()
    TEMPLATE_DIR: str = os.getenv("TEMPLATE_DIR", "templates/dist").strip()

    DAYS_BETWEEN_EMAILS: int = _env_int("DAYS_BETWEEN_EMAILS", 3)
    MAX_SEQUENCE_STEPS: int = _env_int("MAX_SEQUENCE_STEPS", 3)
    DAILY_SEND_LIMIT: int = _env_int("DAILY_SEND_LIMIT", 45)
    MIN_DELAY_SECONDS: int = _env_int("MIN_DELAY_SECONDS", 8)
    MAX_DELAY_SECONDS: int = _env_int("MAX_DELAY_SECONDS", 18)
    DRY_RUN: bool = _env_bool("DRY_RUN", True)
    CHECK_REPLY_WINDOW_DAYS: int = _env_int("CHECK_REPLY_WINDOW_DAYS", 14)

    @classmethod
    def from_env(cls) -> "Config":
        smtp_user = os.getenv("SMTP_USER", "").strip()
        return cls(
            SMTP_SERVER=os.getenv("SMTP_SERVER", "smtp.gmail.com").strip(),
            SMTP_PORT=_env_int("SMTP_PORT", 587),
            SMTP_USER=smtp_user,
            SMTP_PASS=os.getenv("SMTP_PASS", "").strip(),
            IMAP_SERVER=os.getenv("IMAP_SERVER", "imap.gmail.com").strip(),
            IMAP_PORT=_env_int("IMAP_PORT", 993),
            SENDER_NAME=os.getenv(
                "SENDER_NAME", "Shahedul Islam | InSight AI Consultancy"
            ).strip(),
            REPLY_TO=os.getenv("REPLY_TO", "").strip() or smtp_user,
            DEFAULT_CALENDAR_LINK=os.getenv(
                "DEFAULT_CALENDAR_LINK",
                "https://calendly.com/shahedul-islam-upskillconsultancy/30min",
            ).strip(),
            COMPANY_ADDRESS=os.getenv(
                "COMPANY_ADDRESS",
                "UpSkill Consultancy Inc., Suite-LL11, 82-11 37th Avenue, Jackson Heights, NY 11372",
            ).strip(),
            LEADS_CSV=os.getenv("LEADS_CSV", "data/leads.csv").strip(),
            SUPPRESSION_CSV=os.getenv("SUPPRESSION_CSV", "data/suppression.csv").strip(),
            STATE_DB=os.getenv("STATE_DB", "email_state.db").strip(),
            TEMPLATE_DIR=os.getenv("TEMPLATE_DIR", "templates/dist").strip(),
            DAYS_BETWEEN_EMAILS=_env_int("DAYS_BETWEEN_EMAILS", 3),
            MAX_SEQUENCE_STEPS=_env_int("MAX_SEQUENCE_STEPS", 3),
            DAILY_SEND_LIMIT=_env_int("DAILY_SEND_LIMIT", 45),
            MIN_DELAY_SECONDS=_env_int("MIN_DELAY_SECONDS", 8),
            MAX_DELAY_SECONDS=_env_int("MAX_DELAY_SECONDS", 18),
            DRY_RUN=_env_bool("DRY_RUN", True),
            CHECK_REPLY_WINDOW_DAYS=_env_int("CHECK_REPLY_WINDOW_DAYS", 14),
        )
