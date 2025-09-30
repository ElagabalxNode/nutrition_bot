"""Keyboard utilities for the bot."""

from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from ..config.settings import CHANNEL_USERNAME


def get_invite_url() -> str:
    """Ссылка 'Вступить в канал' — если знаем @username, используем его;
    иначе просто показываем @username как текст (кнопка без url не отрисуется)."""
    if CHANNEL_USERNAME and CHANNEL_USERNAME.startswith("@"):
        return f"https://t.me/{CHANNEL_USERNAME[1:]}"
    return None


def kb_join_and_check() -> InlineKeyboardMarkup:
    """Создает клавиатуру с кнопками 'Вступить в канал' и 'Проверить подписку'."""
    url = get_invite_url()
    buttons = []
    if url:
        buttons.append([InlineKeyboardButton(text="✅ Вступить в канал", url=url)])
    buttons.append([InlineKeyboardButton(text="🔄 Проверить подписку", callback_data="check")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def kb_get_pdf() -> InlineKeyboardMarkup:
    """Создает клавиатуру с кнопкой 'Получить сборник'."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📥 Получить сборник", callback_data="pdf")]
    ])


def kb_source_selection() -> InlineKeyboardMarkup:
    """Создает клавиатуру для выбора источника трафика."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📷 Instagram", callback_data="source_instagram")],
        [InlineKeyboardButton(text="📺 YouTube", callback_data="source_youtube")],
        [InlineKeyboardButton(text="🎵 TikTok", callback_data="source_tiktok")],
        [InlineKeyboardButton(text="🔍 Обычный переход", callback_data="source_organic")]
    ])