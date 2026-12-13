"""Start command handler."""

import re
from typing import Optional

from aiogram import Bot, Router
from aiogram.filters import CommandObject, CommandStart
from aiogram.types import Message

from ..config.texts import get_welcome_not_subscribed, get_welcome_subscribed
from ..database.database import Database
from ..utils.channel import is_member
from ..utils.keyboards import get_invite_url, kb_collections, kb_join_and_check

router = Router()


def _parse_start_source(args: Optional[str]) -> Optional[str]:
    """Extract and sanitize optional deep-link source argument from /start."""
    if not args:
        return None
    stripped = args.strip().lower()
    if not stripped:
        return None
    token = stripped.split()[0]
    sanitized = re.sub(r"[^a-z0-9_-]", "", token)[:32]
    return sanitized or None


@router.message(CommandStart())
async def start(
    message: Message,
    command: CommandObject,
    bot: Bot,
    db: Database,
) -> None:
    """Обработчик команды /start с мгновенной проверкой подписки."""
    if not message.from_user:
        return

    source = _parse_start_source(command.args if command else None)

    await db.upsert_user(
        user_id=message.from_user.id,
        username=message.from_user.username,
        first_name=message.from_user.first_name,
        last_name=message.from_user.last_name,
        source=source,
    )

    subscribed = await is_member(bot, message.from_user.id)
    await db.update_subscription_status(message.from_user.id, subscribed)

    channel_url = get_invite_url()
    if subscribed:
        received = set(await db.get_user_collections(message.from_user.id))
        await message.answer(
            get_welcome_subscribed(channel_url),
            reply_markup=kb_collections(received),
        )
    else:
        await message.answer(
            get_welcome_not_subscribed(channel_url),
            reply_markup=kb_join_and_check(),
        )