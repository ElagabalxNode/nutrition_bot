"""HTML-formatted user-facing messages and templates for the bot."""

import html
from typing import Optional

CHANNEL_TITLE = "Ложка смысла 🍋"

NEW_YEAR_GREETING = (
    "Привет!\n\n"
    "Новый год - это про уют, близких рядом и вкусный стол. "
    "Как нутрициолог, я знаю, что праздничная еда может быть одновременно нарядной и полезной, "
    "без крайностей, запретов и тяжести после. Поэтому я собрала для вас сборник новогодних "
    "салатов без пресной «пп-шности», в балансе вкуса и пользы 👌🏼"
)

SOCIAL_LINKS_HTML = (
    "Где еще посмотреть мои рецепты:\n\n"
    '📺 <a href="https://youtube.com/@elinanutrition">YouTube</a>\n\n'
    '📷 <a href="https://www.instagram.com/elinanutrition">Instagram</a>\n\n'
    '🎵 <a href="https://www.tiktok.com/@elinanutrition">TikTok</a>'
)

SUBSCRIPTION_CONFIRMED_TEXT = (
    "Отлично! Подписку вижу ✅\n\n"
    "Выбирай, какой сборник хочешь получить (можно забрать оба 🎁):"
)
SUBSCRIPTION_NOT_FOUND_ALERT = (
    "Пока не вижу подписки. Вступи в канал и нажми «Проверить подписку» снова."
)
NEED_SUBSCRIPTION_TEXT = "Сначала подпишись на канал и нажми «Проверить подписку» 👇"
CHOOSE_COLLECTION_TEXT = "Выбирай нужный сборник ниже 👇"
SOURCE_POLL_TEXT = (
    "Кстати, откуда ты узнал(а) обо мне? Это займёт секунду и очень поможет мне 💛"
)
SOURCE_SAVED_TEXT = "Спасибо! Ответ сохранён 💛"
SENDING_COLLECTION_TOAST = "Отправляю сборник... ⏳"
COLLECTION_UNAVAILABLE_TEMPLATE = (
    "Сборник «{title}» временно недоступен — скоро добавим! 💛"
)


def _format_channel_link(channel_url: Optional[str]) -> str:
    """Format the channel title as an HTML link when URL is given, else bold text."""
    if channel_url and channel_url.strip():
        escaped_url = html.escape(channel_url.strip(), quote=True)
        return f'<a href="{escaped_url}">{CHANNEL_TITLE}</a>'
    return f"<b>{CHANNEL_TITLE}</b>"


def get_welcome_not_subscribed(channel_url: Optional[str]) -> str:
    """Build the HTML welcome message for users not yet subscribed to the channel."""
    channel_link = _format_channel_link(channel_url)
    return (
        f"{NEW_YEAR_GREETING}\n\n"
        f"Для начала подпишись на мой телеграм канал {channel_link}\n\n"
        "Нажми «Проверить подписку»\n\n"
        "Получи PDF сборник по кнопке «Получить сборник» 💛\n\n"
        f"{SOCIAL_LINKS_HTML}"
    )


def get_welcome_subscribed(channel_url: Optional[str]) -> str:
    """Build the HTML welcome message for users already subscribed to the channel."""
    channel_link = _format_channel_link(channel_url)
    return (
        f"{NEW_YEAR_GREETING}\n\n"
        f"✅ Вижу, что ты уже в канале {channel_link}!\n\n"
        "Выбирай, какой сборник хочешь забрать ниже (можно взять оба 🎁):\n\n"
        f"{SOCIAL_LINKS_HTML}"
    )


def get_after_delivery_text(remaining_keys: list[str]) -> str:
    """Build prompt offering the remaining undelivered collection(s)."""
    if len(remaining_keys) > 1:
        return "Хочешь забрать и другие сборники? Нажми кнопку ниже 👇"
    return "Хочешь забрать и другой сборник? Нажми кнопку ниже 👇"
