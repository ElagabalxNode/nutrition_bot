"""Keyboard utilities for the bot."""

from typing import Iterable, Optional

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from ..config.settings import CHANNEL_USERNAME, COLLECTION_ORDER, COLLECTIONS


def get_invite_url() -> Optional[str]:
    """Возвращает ссылку на канал по CHANNEL_USERNAME или None."""
    username = (CHANNEL_USERNAME or "").strip().lstrip("@")
    if username:
        return f"https://t.me/{username}"
    return None


def kb_join_and_check() -> InlineKeyboardMarkup:
    """Создает клавиатуру с кнопками 'Вступить в канал' и 'Проверить подписку'."""
    url = get_invite_url()
    buttons: list[list[InlineKeyboardButton]] = []
    if url:
        buttons.append([InlineKeyboardButton(text="✅ Вступить в канал", url=url)])
    buttons.append(
        [InlineKeyboardButton(text="🔄 Проверить подписку", callback_data="check")]
    )
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def kb_collections(received: Optional[Iterable[str]] = None) -> InlineKeyboardMarkup:
    """Создает клавиатуру выбора сборников с отметками уже полученных."""
    received_set = set(received) if received else set()
    buttons: list[list[InlineKeyboardButton]] = []

    available_keys = [key for key in COLLECTION_ORDER if key in COLLECTIONS]
    for key in available_keys:
        col = COLLECTIONS[key]
        text = f"{col.button_text} ✓" if key in received_set else col.button_text
        buttons.append([InlineKeyboardButton(text=text, callback_data=f"pdf:{key}")])

    if len(available_keys) >= 2:
        buttons.append(
            [InlineKeyboardButton(text="🎁 Получить оба сборника", callback_data="pdf:all")]
        )

    return InlineKeyboardMarkup(inline_keyboard=buttons)


def kb_other_collection(remaining_keys: list[str]) -> Optional[InlineKeyboardMarkup]:
    """Создает клавиатуру с кнопками для оставшихся неполученных сборников."""
    buttons: list[list[InlineKeyboardButton]] = []
    for key in remaining_keys:
        col = COLLECTIONS.get(key)
        if col is None:
            continue
        buttons.append(
            [InlineKeyboardButton(text=col.button_text, callback_data=f"pdf:{key}")]
        )

    if not buttons:
        return None

    return InlineKeyboardMarkup(inline_keyboard=buttons)


def kb_source_selection() -> InlineKeyboardMarkup:
    """Создает клавиатуру для опционального опроса об источнике трафика."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📷 Instagram", callback_data="source:instagram")],
            [InlineKeyboardButton(text="📺 YouTube", callback_data="source:youtube")],
            [InlineKeyboardButton(text="🎵 TikTok", callback_data="source:tiktok")],
            [
                InlineKeyboardButton(
                    text="🔍 Поиск / от друзей",
                    callback_data="source:organic",
                )
            ],
        ]
    )