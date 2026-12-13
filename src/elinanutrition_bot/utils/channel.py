"""Channel-related utilities."""

import logging
from typing import Optional, Union

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError

from ..config.settings import CHANNEL_ID, CHANNEL_USERNAME

logger = logging.getLogger(__name__)


def _get_target_chat() -> Optional[Union[int, str]]:
    """Return configured channel chat identifier (numeric ID or @username)."""
    if CHANNEL_ID is not None:
        return CHANNEL_ID
    if CHANNEL_USERNAME:
        username = CHANNEL_USERNAME.strip()
        if username:
            return username if username.startswith("@") else f"@{username}"
    return None


async def check_bot_permissions(bot: Bot) -> bool:
    """Проверяем, имеет ли бот права администратора в канале."""
    target_chat = _get_target_chat()
    if target_chat is None:
        logger.warning("CHANNEL_ID и CHANNEL_USERNAME не указаны")
        return False

    try:
        logger.info("Проверяем права бота в канале %s", target_chat)
        bot_member = await bot.get_chat_member(chat_id=target_chat, user_id=bot.id)
        status = getattr(bot_member, "status", None)
        logger.info("Статус бота в канале: %s", status)

        if status in {"administrator", "creator"}:
            logger.info("Бот является администратором канала")
            return True

        logger.warning(
            "Бот НЕ является администратором канала. "
            "Для проверки подписки бот должен быть администратором канала."
        )
        return False
    except TelegramForbiddenError as exc:
        logger.error("Бот не имеет доступа к каналу %s: %s", target_chat, exc)
        return False
    except TelegramBadRequest as exc:
        logger.error("Ошибка запроса при проверке прав бота в канале %s: %s", target_chat, exc)
        return False
    except Exception:
        logger.exception("Неожиданная ошибка при проверке прав бота в канале %s", target_chat)
        return False


async def is_member(bot: Bot, user_id: int) -> bool:
    """Проверяем, состоит ли пользователь в канале."""
    target_chat = _get_target_chat()
    if target_chat is None:
        logger.warning("CHANNEL_ID и CHANNEL_USERNAME не указаны, считаем что подписка есть")
        return True

    try:
        logger.debug("Проверяем подписку пользователя %s в канале %s", user_id, target_chat)
        member = await bot.get_chat_member(chat_id=target_chat, user_id=user_id)
        status = getattr(member, "status", None)
        is_subscribed = status in {"member", "administrator", "creator"}
        logger.debug(
            "Пользователь %s в канале %s: status=%s, subscribed=%s",
            user_id,
            target_chat,
            status,
            is_subscribed,
        )
        return is_subscribed
    except TelegramForbiddenError as exc:
        logger.error(
            "Бот не имеет прав для проверки участников канала %s: %s",
            target_chat,
            exc,
        )
        return False
    except TelegramBadRequest as exc:
        logger.error(
            "Ошибка запроса при проверке подписки пользователя %s в канале %s: %s",
            user_id,
            target_chat,
            exc,
        )
        return False
    except Exception:
        logger.exception(
            "Неожиданная ошибка при проверке подписки пользователя %s в канале %s",
            user_id,
            target_chat,
        )
        return False