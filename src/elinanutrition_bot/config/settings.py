"""Configuration settings for the bot."""

import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parents[3]


def resolve_path(raw: str) -> str:
    """Resolve a relative path against the repository root (BASE_DIR)."""
    cleaned = (raw or "").strip()
    if not cleaned:
        return ""
    p = Path(cleaned)
    return str(p) if p.is_absolute() else str(BASE_DIR / p)


def parse_admin_ids(raw: str) -> list[int]:
    """Parse comma-separated Telegram admin user IDs, skipping blanks and invalid entries."""
    result: list[int] = []
    if not raw:
        return result
    for token in raw.split(","):
        cleaned = token.strip()
        if not cleaned:
            continue
        try:
            admin_id = int(cleaned)
        except ValueError:
            logger.warning("Ignoring invalid admin ID in ADMIN_IDS: %r", cleaned)
            continue
        if admin_id not in result:
            result.append(admin_id)
    return result


def _parse_optional_int(raw: Optional[str], name: str) -> Optional[int]:
    cleaned = (raw or "").strip()
    if not cleaned:
        return None
    try:
        return int(cleaned)
    except ValueError:
        logger.warning("Ignoring invalid integer value for %s: %r", name, cleaned)
        return None


# Load environment variables from .env file
load_dotenv()

# Core Telegram & runtime settings
TOKEN: Optional[str] = os.getenv("TELEGRAM_BOT_TOKEN")
CHANNEL_ID: Optional[int] = _parse_optional_int(os.getenv("CHANNEL_ID"), "CHANNEL_ID")
CHANNEL_USERNAME: str = os.getenv("CHANNEL_USERNAME", "").strip()
ADMIN_IDS: list[int] = parse_admin_ids(os.getenv("ADMIN_IDS", ""))
DB_PATH: str = resolve_path(os.getenv("DB_PATH", "").strip() or "users.db")

# Legacy exports kept for backward compatibility
PDF_PATH: str = resolve_path(os.getenv("PDF_PATH", "").strip())
PDF_URL: str = os.getenv("PDF_URL", "").strip()


@dataclass(frozen=True)
class CollectionConfig:
    """Configuration for a single PDF recipe collection."""

    key: str
    title: str
    button_text: str
    filename: str
    caption: str
    pdf_path: str
    pdf_url: str
    image_path: str

    def is_configured(self) -> bool:
        """Return True if either an existing local PDF file or a fallback URL is set."""
        return bool(
            (self.pdf_path and os.path.exists(self.pdf_path))
            or (self.pdf_url and self.pdf_url.strip())
        )


COLLECTION_ORDER: tuple[str, ...] = ("new_year", "breakfast")


def load_collections() -> dict[str, CollectionConfig]:
    """Load collection configurations from environment variables."""
    new_year_image = (os.getenv("NEW_YEAR_IMAGE_PATH") or "").strip() or "assets/new_year_cover.jpg"
    breakfast_pdf_path = (os.getenv("BREAKFAST_PDF_PATH") or "").strip() or (
        os.getenv("PDF_PATH") or ""
    ).strip()
    breakfast_pdf_url = (os.getenv("BREAKFAST_PDF_URL") or "").strip() or (
        os.getenv("PDF_URL") or ""
    ).strip()
    breakfast_image = (
        os.getenv("BREAKFAST_IMAGE_PATH") or ""
    ).strip() or "assets/breakfast_cover.png"

    return {
        "new_year": CollectionConfig(
            key="new_year",
            title="Новогодние салаты",
            button_text="🥗 Новогодние салаты",
            filename="Сборник_новогодних_салатов.pdf",
            caption="Вот твой бесплатный сборник новогодних салатов 🎄🥗",
            pdf_path=resolve_path(os.getenv("NEW_YEAR_PDF_PATH", "").strip()),
            pdf_url=os.getenv("NEW_YEAR_PDF_URL", "").strip(),
            image_path=resolve_path(new_year_image),
        ),
        "breakfast": CollectionConfig(
            key="breakfast",
            title="Сборник завтраков",
            button_text="🥞 Сборник завтраков",
            filename="Сборник_завтраков.pdf",
            caption="Вот твой бесплатный сборник завтраков 🥞💪",
            pdf_path=resolve_path(breakfast_pdf_path),
            pdf_url=breakfast_pdf_url,
            image_path=resolve_path(breakfast_image),
        ),
    }


COLLECTIONS: dict[str, CollectionConfig] = load_collections()


def get_collection(key: str) -> Optional[CollectionConfig]:
    """Retrieve a collection config by its key."""
    return COLLECTIONS.get(key)