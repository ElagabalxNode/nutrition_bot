"""Database models for user tracking."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class User:
    """Модель пользователя."""

    user_id: int
    username: Optional[str] = None
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    is_subscribed: bool = False
    pdf_received: bool = False
    pdf_received_at: Optional[datetime] = None
    source: str = "organic"  # источник трафика (instagram, youtube, tiktok, organic)
    source_asked: bool = False
    collections: list[str] = field(default_factory=list)
    created_at: Optional[datetime] = None
    last_activity: Optional[datetime] = None


@dataclass
class UserStats:
    """Статистика пользователей."""

    total_users: int
    subscribed_users: int
    pdf_received_users: int
    users_by_source: dict[str, int]
    collections_by_key: dict[str, int] = field(default_factory=dict)