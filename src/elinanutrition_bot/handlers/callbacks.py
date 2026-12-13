"""Callback query handlers."""

import logging

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery

from ..config.settings import COLLECTION_ORDER, get_collection
from ..config.texts import (
    SENDING_COLLECTION_TOAST,
    SOURCE_POLL_TEXT,
    SOURCE_SAVED_TEXT,
    SUBSCRIPTION_CONFIRMED_TEXT,
    SUBSCRIPTION_NOT_FOUND_ALERT,
    get_after_delivery_text,
)
from ..database.database import Database
from ..utils.channel import is_member
from ..utils.keyboards import (
    kb_collections,
    kb_join_and_check,
    kb_other_collection,
    kb_source_selection,
)
from ..utils.pdf import send_collection

logger = logging.getLogger(__name__)
router = Router()


@router.callback_query(F.data == "check")
async def check(call: CallbackQuery, bot: Bot, db: Database) -> None:
    """Обработчик проверки подписки на канал."""
    if not call.from_user:
        return

    await db.upsert_user(
        user_id=call.from_user.id,
        username=call.from_user.username,
        first_name=call.from_user.first_name,
        last_name=call.from_user.last_name,
        source=None,
    )

    ok = await is_member(bot, call.from_user.id)
    await db.update_subscription_status(call.from_user.id, ok)

    if ok:
        await call.answer("Подписка подтверждена ✅")
        received = set(await db.get_user_collections(call.from_user.id))
        if call.message:
            try:
                await call.message.edit_text(
                    SUBSCRIPTION_CONFIRMED_TEXT,
                    reply_markup=kb_collections(received),
                )
            except TelegramBadRequest:
                logger.debug(
                    "Could not edit message after subscription confirmation",
                    exc_info=True,
                )
    else:
        await call.answer(SUBSCRIPTION_NOT_FOUND_ALERT, show_alert=True)
        if call.message:
            try:
                await call.message.edit_reply_markup(reply_markup=kb_join_and_check())
            except TelegramBadRequest:
                pass


@router.callback_query((F.data == "pdf") | F.data.startswith("pdf:"))
async def pdf(call: CallbackQuery, bot: Bot, db: Database) -> None:
    """Обработчик выдачи выбранного сборника или всех сборников."""
    if not call.from_user or not call.data:
        return

    await db.upsert_user(
        user_id=call.from_user.id,
        username=call.from_user.username,
        first_name=call.from_user.first_name,
        last_name=call.from_user.last_name,
        source=None,
    )

    ok = await is_member(bot, call.from_user.id)
    await db.update_subscription_status(call.from_user.id, ok)
    if not ok:
        await call.answer(SUBSCRIPTION_NOT_FOUND_ALERT, show_alert=True)
        if call.message:
            try:
                await call.message.edit_reply_markup(reply_markup=kb_join_and_check())
            except TelegramBadRequest:
                pass
        return

    if call.data == "pdf":
        target_keys = ["breakfast"]
    elif call.data == "pdf:all":
        target_keys = list(COLLECTION_ORDER)
    else:
        key = call.data.removeprefix("pdf:")
        if get_collection(key) is None:
            await call.answer("Сборник не найден.", show_alert=True)
            return
        target_keys = [key]

    await call.answer(SENDING_COLLECTION_TOAST)

    if not call.message:
        return

    sent_any = False
    for key in target_keys:
        if await send_collection(call.message, key):
            await db.mark_collection_received(call.from_user.id, key)
            sent_any = True

    if not sent_any:
        return

    user = await db.get_user(call.from_user.id)
    received_keys = set(user.collections) if user else set()
    remaining = [k for k in COLLECTION_ORDER if k not in received_keys]

    if remaining:
        kb_other = kb_other_collection(remaining)
        if kb_other is not None:
            await call.message.answer(
                get_after_delivery_text(remaining),
                reply_markup=kb_other,
            )

    if user and user.source == "organic" and not user.source_asked:
        await db.mark_source_asked(call.from_user.id)
        await call.message.answer(
            SOURCE_POLL_TEXT,
            reply_markup=kb_source_selection(),
        )


@router.callback_query(F.data.startswith("source:") | F.data.startswith("source_"))
async def source_selection(call: CallbackQuery, db: Database) -> None:
    """Обработчик опционального опроса об источнике трафика."""
    if not call.from_user or not call.data:
        return

    source = call.data.removeprefix("source:").removeprefix("source_").strip().lower()
    if not source:
        source = "organic"

    await db.upsert_user(
        user_id=call.from_user.id,
        username=call.from_user.username,
        first_name=call.from_user.first_name,
        last_name=call.from_user.last_name,
        source=None,
    )
    await db.update_user_source(call.from_user.id, source, mark_asked=True)
    await call.answer("Спасибо! 💛")

    if call.message:
        try:
            await call.message.edit_text(SOURCE_SAVED_TEXT, reply_markup=None)
        except TelegramBadRequest:
            pass