"""Command handlers."""

from typing import Optional

from aiogram import Bot, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import Message

from ..config.settings import COLLECTION_ORDER, get_collection
from ..config.texts import CHOOSE_COLLECTION_TEXT, NEED_SUBSCRIPTION_TEXT
from ..database.database import Database
from ..utils.channel import is_member
from ..utils.keyboards import kb_collections, kb_join_and_check
from ..utils.pdf import send_collection

router = Router()


@router.message(Command("get"))
async def get_cmd(
    message: Message,
    command: Optional[CommandObject],
    bot: Bot,
    db: Database,
) -> None:
    """Обработчик команды /get для выбора или получения сборника."""
    if not message.from_user:
        return

    await db.upsert_user(
        user_id=message.from_user.id,
        username=message.from_user.username,
        first_name=message.from_user.first_name,
        last_name=message.from_user.last_name,
        source=None,
    )

    ok = await is_member(bot, message.from_user.id)
    await db.update_subscription_status(message.from_user.id, ok)
    if not ok:
        await message.answer(
            NEED_SUBSCRIPTION_TEXT,
            reply_markup=kb_join_and_check(),
        )
        return

    arg = (command.args if command and command.args else "").strip().lower()
    if arg == "all":
        target_keys = list(COLLECTION_ORDER)
    elif get_collection(arg) is not None:
        target_keys = [arg]
    else:
        received = set(await db.get_user_collections(message.from_user.id))
        await message.answer(
            CHOOSE_COLLECTION_TEXT,
            reply_markup=kb_collections(received),
        )
        return

    for key in target_keys:
        if await send_collection(message, key):
            await db.mark_collection_received(message.from_user.id, key)