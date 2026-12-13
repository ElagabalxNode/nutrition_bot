"""Tests for smart user flow handlers (/start, callbacks, /get, Dispatcher wiring)."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram import Dispatcher
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import CommandObject

from elinanutrition_bot.config import texts
from elinanutrition_bot.database.database import Database
from elinanutrition_bot.handlers import admin, callbacks, commands, start


def _make_user(
    user_id: int = 101,
    username: str = "testuser",
    first_name: str = "Test",
    last_name: str = "User",
) -> SimpleNamespace:
    return SimpleNamespace(
        id=user_id,
        username=username,
        first_name=first_name,
        last_name=last_name,
    )


def _make_message(user: SimpleNamespace | None = None, text: str = "/start") -> MagicMock:
    msg = MagicMock()
    msg.from_user = user or _make_user()
    msg.text = text
    msg.answer = AsyncMock()
    msg.edit_text = AsyncMock()
    msg.edit_reply_markup = AsyncMock()
    return msg


def _make_callback(data: str, user: SimpleNamespace | None = None) -> MagicMock:
    call = MagicMock()
    call.data = data
    call.from_user = user or _make_user()
    call.answer = AsyncMock()
    call.message = _make_message(call.from_user)
    return call


def _button_callbacks(markup) -> list[str | None]:
    return [btn.callback_data for row in markup.inline_keyboard for btn in row]


# ---------------------------------------------------------------------------
# /start tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_start_unsubscribed_and_subscribed_flows(
    db: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    bot = MagicMock()
    user = _make_user(101, "anna", "Anna", "K")

    # 1. Unsubscribed user -> New Year welcome + join/check keyboard
    monkeypatch.setattr(start, "is_member", AsyncMock(return_value=False))
    monkeypatch.setattr(start, "get_invite_url", lambda: "https://t.me/lozhka")
    msg1 = _make_message(user)
    await start.start(msg1, CommandObject(command="start", args=None), bot, db)

    db_user = await db.get_user(101)
    assert db_user is not None
    assert db_user.is_subscribed is False
    assert db_user.source == "organic"
    assert db_user.source_asked is False

    text_sent = msg1.answer.call_args.args[0]
    markup = msg1.answer.call_args.kwargs["reply_markup"]
    assert "Новый год - это про уют" in text_sent
    assert '<a href="https://t.me/lozhka">Ложка смысла 🍋</a>' in text_sent
    assert "check" in _button_callbacks(markup)

    # 2. Subscribed user with one already received collection -> straight to collections menu!
    await db.mark_collection_received(101, "new_year")
    monkeypatch.setattr(start, "is_member", AsyncMock(return_value=True))
    msg2 = _make_message(user)
    await start.start(msg2, CommandObject(command="start", args=None), bot, db)

    db_user = await db.get_user(101)
    assert db_user is not None and db_user.is_subscribed is True
    text_sub = msg2.answer.call_args.args[0]
    markup_sub = msg2.answer.call_args.kwargs["reply_markup"]
    assert "Вижу, что ты уже в канале" in text_sub
    assert _button_callbacks(markup_sub) == ["pdf:new_year", "pdf:breakfast", "pdf:all"]
    assert markup_sub.inline_keyboard[0][0].text.endswith(" ✓")
    assert not markup_sub.inline_keyboard[1][0].text.endswith(" ✓")


@pytest.mark.asyncio
async def test_start_deep_link_sanitization_and_preservation(
    db: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    bot = MagicMock()
    monkeypatch.setattr(start, "is_member", AsyncMock(return_value=False))
    monkeypatch.setattr(start, "get_invite_url", lambda: None)

    user = _make_user(202, "bob")
    # Deep-link with uppercase, extra words, special chars
    await start.start(
        _make_message(user),
        CommandObject(command="start", args="  Insta_Gram-2026!@# extra "),
        bot,
        db,
    )
    u = await db.get_user(202)
    assert u is not None
    assert u.source == "insta_gram-2026"
    assert u.source_asked is True

    # Subsequent /start without args must NOT wipe source!
    await start.start(
        _make_message(user),
        CommandObject(command="start", args="!!!"),
        bot,
        db,
    )
    u2 = await db.get_user(202)
    assert u2 is not None
    assert u2.source == "insta_gram-2026"


# ---------------------------------------------------------------------------
# check callback tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_check_callback_success_and_failure(
    db: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    bot = MagicMock()
    user = _make_user(303, "check_user")
    await db.upsert_user(303, "check_user", "Check", "User", source="youtube")

    # Failure: answers with alert, updates DB, refreshes join/check markup
    monkeypatch.setattr(callbacks, "is_member", AsyncMock(return_value=False))
    call_fail = _make_callback("check", user)
    await callbacks.check(call_fail, bot, db)

    call_fail.answer.assert_awaited_once_with(
        texts.SUBSCRIPTION_NOT_FOUND_ALERT, show_alert=True
    )
    call_fail.message.edit_reply_markup.assert_awaited_once()
    u = await db.get_user(303)
    assert u is not None and u.is_subscribed is False and u.source == "youtube"

    # Success: answers callback, updates DB, edits message straight into collections menu
    monkeypatch.setattr(callbacks, "is_member", AsyncMock(return_value=True))
    call_ok = _make_callback("check", user)
    await callbacks.check(call_ok, bot, db)

    call_ok.answer.assert_awaited_once()
    call_ok.message.edit_text.assert_awaited_once()
    assert call_ok.message.edit_text.call_args.args[0] == texts.SUBSCRIPTION_CONFIRMED_TEXT
    assert _button_callbacks(call_ok.message.edit_text.call_args.kwargs["reply_markup"]) == [
        "pdf:new_year",
        "pdf:breakfast",
        "pdf:all",
    ]
    u = await db.get_user(303)
    assert u is not None and u.is_subscribed is True and u.source == "youtube"

    # Guard TelegramBadRequest on edit_text without crashing
    call_bad = _make_callback("check", user)
    call_bad.message.edit_text.side_effect = TelegramBadRequest(
        method=MagicMock(), message="message is not modified"
    )
    await callbacks.check(call_bad, bot, db)
    call_bad.answer.assert_awaited_once()


# ---------------------------------------------------------------------------
# pdf / pdf:* / pdf:all callback tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_pdf_callback_rechecks_subscription_before_sending(
    db: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    bot = MagicMock()
    user = _make_user(401)
    await db.upsert_user(401, "unsub")
    await db.update_subscription_status(401, True)

    monkeypatch.setattr(callbacks, "is_member", AsyncMock(return_value=False))
    send_mock = AsyncMock(return_value=True)
    monkeypatch.setattr(callbacks, "send_collection", send_mock)

    call = _make_callback("pdf:new_year", user)
    await callbacks.pdf(call, bot, db)

    call.answer.assert_awaited_once_with(
        texts.SUBSCRIPTION_NOT_FOUND_ALERT, show_alert=True
    )
    send_mock.assert_not_awaited()
    call.message.edit_reply_markup.assert_awaited_once()
    u = await db.get_user(401)
    assert u is not None and u.is_subscribed is False and u.pdf_received is False


@pytest.mark.asyncio
async def test_pdf_callback_organic_delivery_cross_sell_and_one_time_poll(
    db: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    bot = MagicMock()
    user = _make_user(402, "organic_u")
    await db.upsert_user(402, "organic_u", source=None)

    monkeypatch.setattr(callbacks, "is_member", AsyncMock(return_value=True))
    send_mock = AsyncMock(return_value=True)
    monkeypatch.setattr(callbacks, "send_collection", send_mock)

    # 1. Request new_year -> sends new_year, records DB, offers breakfast, asks source poll ONCE
    call1 = _make_callback("pdf:new_year", user)
    await callbacks.pdf(call1, bot, db)

    call1.answer.assert_awaited_once_with(texts.SENDING_COLLECTION_TOAST)
    send_mock.assert_awaited_once_with(call1.message, "new_year")

    u = await db.get_user(402)
    assert u is not None
    assert u.collections == ["new_year"]
    assert u.pdf_received is True
    assert u.source_asked is True

    assert call1.message.answer.await_count == 2
    # First extra message: offer remaining breakfast
    offer_call = call1.message.answer.call_args_list[0]
    assert _button_callbacks(offer_call.kwargs["reply_markup"]) == ["pdf:breakfast"]
    # Second extra message: optional source poll
    poll_call = call1.message.answer.call_args_list[1]
    assert poll_call.args[0] == texts.SOURCE_POLL_TEXT
    assert _button_callbacks(poll_call.kwargs["reply_markup"]) == [
        "source:instagram",
        "source:youtube",
        "source:tiktok",
        "source:organic",
    ]

    # 2. Request breakfast -> sends breakfast, NO remaining offer, NO second source poll!
    send_mock.reset_mock()
    call2 = _make_callback("pdf:breakfast", user)
    await callbacks.pdf(call2, bot, db)

    send_mock.assert_awaited_once_with(call2.message, "breakfast")
    call2.message.answer.assert_not_awaited()
    u2 = await db.get_user(402)
    assert u2 is not None and set(u2.collections) == {"new_year", "breakfast"}


@pytest.mark.asyncio
async def test_pdf_callback_all_legacy_non_organic_and_failure_handling(
    db: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    bot = MagicMock()
    monkeypatch.setattr(callbacks, "is_member", AsyncMock(return_value=True))

    # Non-organic user gets pdf:all -> sends both, no cross-sell, NO source poll
    u_ig = _make_user(403, "ig_u")
    await db.upsert_user(403, "ig_u", source="instagram")
    send_mock = AsyncMock(return_value=True)
    monkeypatch.setattr(callbacks, "send_collection", send_mock)

    call_all = _make_callback("pdf:all", u_ig)
    await callbacks.pdf(call_all, bot, db)
    assert [c.args[1] for c in send_mock.call_args_list] == ["new_year", "breakfast"]
    call_all.message.answer.assert_not_awaited()
    assert set(await db.get_user_collections(403)) == {"new_year", "breakfast"}

    # Legacy "pdf" callback delivers breakfast & offers new_year
    u_leg = _make_user(404, "leg_u")
    await db.upsert_user(404, "leg_u", source="youtube")
    send_mock.reset_mock()
    call_leg = _make_callback("pdf", u_leg)
    await callbacks.pdf(call_leg, bot, db)
    send_mock.assert_awaited_once_with(call_leg.message, "breakfast")
    assert await db.get_user_collections(404) == ["breakfast"]
    assert call_leg.message.answer.await_count == 1
    assert _button_callbacks(call_leg.message.answer.call_args.kwargs["reply_markup"]) == [
        "pdf:new_year"
    ]

    # send_collection returning False must NOT record receipt or send follow-ups
    u_fail = _make_user(405, "fail_u")
    await db.upsert_user(405, "fail_u", source=None)
    monkeypatch.setattr(callbacks, "send_collection", AsyncMock(return_value=False))
    call_fail = _make_callback("pdf:new_year", u_fail)
    await callbacks.pdf(call_fail, bot, db)
    u_fail_db = await db.get_user(405)
    assert u_fail_db is not None
    assert u_fail_db.pdf_received is False
    assert u_fail_db.collections == []
    assert u_fail_db.source_asked is False
    call_fail.message.answer.assert_not_awaited()

    # Partial failure on pdf:all -> only succeeded collection marked received
    u_part = _make_user(406, "part_u")
    await db.upsert_user(406, "part_u", source="tiktok")
    monkeypatch.setattr(
        callbacks,
        "send_collection",
        AsyncMock(side_effect=[True, False]),
    )
    call_part = _make_callback("pdf:all", u_part)
    await callbacks.pdf(call_part, bot, db)
    assert await db.get_user_collections(406) == ["new_year"]
    assert _button_callbacks(call_part.message.answer.call_args.kwargs["reply_markup"]) == [
        "pdf:breakfast"
    ]

    # Unknown collection key -> alert toast, no send
    call_unknown = _make_callback("pdf:unknown_key", u_part)
    await callbacks.pdf(call_unknown, bot, db)
    call_unknown.answer.assert_awaited_once()
    assert call_unknown.answer.call_args.kwargs.get("show_alert") is True


# ---------------------------------------------------------------------------
# source:* callback tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_source_selection_callbacks(db: Database) -> None:
    u = _make_user(501, "poll_user", "Polina", "S")
    await db.upsert_user(501, "poll_user", "Polina", "S", source=None)

    call = _make_callback("source:instagram", u)
    await callbacks.source_selection(call, db)

    call.answer.assert_awaited_once()
    call.message.edit_text.assert_awaited_once_with(
        texts.SOURCE_SAVED_TEXT, reply_markup=None
    )
    db_u = await db.get_user(501)
    assert db_u is not None
    assert db_u.source == "instagram"
    assert db_u.source_asked is True
    assert db_u.first_name == "Polina"

    # Legacy source_ prefix also supported
    call_legacy = _make_callback("source_youtube", u)
    await callbacks.source_selection(call_legacy, db)
    db_u2 = await db.get_user(501)
    assert db_u2 is not None and db_u2.source == "youtube"


# ---------------------------------------------------------------------------
# /get command tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_command_flows(db: Database, monkeypatch: pytest.MonkeyPatch) -> None:
    bot = MagicMock()
    u = _make_user(601, "getter")

    # 1. Unsubscribed -> updates DB and prompts to subscribe
    monkeypatch.setattr(commands, "is_member", AsyncMock(return_value=False))
    msg_unsub = _make_message(u, "/get")
    await commands.get_cmd(msg_unsub, CommandObject(command="get", args=None), bot, db)
    db_u = await db.get_user(601)
    assert db_u is not None and db_u.is_subscribed is False
    assert msg_unsub.answer.call_args.args[0] == texts.NEED_SUBSCRIPTION_TEXT

    # 2. Subscribed without args -> updates DB and shows collection menu
    monkeypatch.setattr(commands, "is_member", AsyncMock(return_value=True))
    msg_menu = _make_message(u, "/get")
    await commands.get_cmd(msg_menu, CommandObject(command="get", args=None), bot, db)
    db_u = await db.get_user(601)
    assert db_u is not None and db_u.is_subscribed is True
    assert msg_menu.answer.call_args.args[0] == texts.CHOOSE_COLLECTION_TEXT
    assert _button_callbacks(msg_menu.answer.call_args.kwargs["reply_markup"]) == [
        "pdf:new_year",
        "pdf:breakfast",
        "pdf:all",
    ]

    # 3. Subscribed with /get new_year -> sends and records receipt ONLY on True
    send_mock = AsyncMock(return_value=True)
    monkeypatch.setattr(commands, "send_collection", send_mock)
    msg_ny = _make_message(u, "/get new_year")
    await commands.get_cmd(msg_ny, CommandObject(command="get", args="new_year"), bot, db)
    send_mock.assert_awaited_once_with(msg_ny, "new_year")
    assert await db.get_user_collections(601) == ["new_year"]

    # 4. Subscribed with /get breakfast when send fails -> NOT recorded
    monkeypatch.setattr(commands, "send_collection", AsyncMock(return_value=False))
    msg_fail = _make_message(u, "/get breakfast")
    await commands.get_cmd(msg_fail, CommandObject(command="get", args="breakfast"), bot, db)
    assert await db.get_user_collections(601) == ["new_year"]

    # 5. Subscribed with /get all -> sends both and records both
    send_all = AsyncMock(return_value=True)
    monkeypatch.setattr(commands, "send_collection", send_all)
    msg_all = _make_message(u, "/get all")
    await commands.get_cmd(msg_all, CommandObject(command="get", args="all"), bot, db)
    assert [c.args[1] for c in send_all.call_args_list] == ["new_year", "breakfast"]
    assert set(await db.get_user_collections(601)) == {"new_year", "breakfast"}


@pytest.mark.asyncio
async def test_dispatcher_router_wiring_and_di(
    db: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify all routers attach to a real aiogram Dispatcher and resolve DI & filters."""
    from datetime import datetime, timezone
    from aiogram import Bot
    from aiogram.types import CallbackQuery, Chat, Message, Update, User as TgUser

    dp = Dispatcher()
    dp["db"] = db
    routers = [start.router, callbacks.router, commands.router, admin.router]
    for r in routers:
        r._parent_router = None
        dp.include_router(r)

    bot = AsyncMock(spec=Bot)
    bot.id = 123456
    bot.return_value = True

    monkeypatch.setattr(start, "is_member", AsyncMock(return_value=False))
    monkeypatch.setattr(callbacks, "is_member", AsyncMock(return_value=True))
    monkeypatch.setattr(callbacks, "send_collection", AsyncMock(return_value=True))
    monkeypatch.setattr(commands, "is_member", AsyncMock(return_value=True))

    tg_user = TgUser(id=9001, is_bot=False, first_name="Real", username="real_u")
    chat = Chat(id=9001, type="private")
    now = datetime.now(timezone.utc)

    try:
        assert len(dp.sub_routers) == 4

        # Dispatch real /start youtube update
        upd_start = Update(
            update_id=1,
            message=Message(
                message_id=10,
                date=now,
                chat=chat,
                from_user=tg_user,
                text="/start youtube",
            ),
        )
        await dp.feed_update(bot, upd_start)
        u = await db.get_user(9001)
        assert u is not None
        assert u.source == "youtube"
        assert u.is_subscribed is False

        # Dispatch real callback query "check"
        upd_check = Update(
            update_id=2,
            callback_query=CallbackQuery(
                id="cb1",
                from_user=tg_user,
                chat_instance="ci1",
                data="check",
                message=Message(
                    message_id=11,
                    date=now,
                    chat=chat,
                    from_user=tg_user,
                    text="welcome",
                ),
            ),
        )
        await dp.feed_update(bot, upd_check)
        u_after_check = await db.get_user(9001)
        assert u_after_check is not None
        assert u_after_check.is_subscribed is True

        # Dispatch real callback query "pdf:new_year"
        upd_pdf = Update(
            update_id=3,
            callback_query=CallbackQuery(
                id="cb2",
                from_user=tg_user,
                chat_instance="ci1",
                data="pdf:new_year",
                message=Message(
                    message_id=12,
                    date=now,
                    chat=chat,
                    from_user=tg_user,
                    text="menu",
                ),
            ),
        )
        await dp.feed_update(bot, upd_pdf)
        assert await db.get_user_collections(9001) == ["new_year"]

        # Dispatch real callback query "source:tiktok"
        upd_source = Update(
            update_id=4,
            callback_query=CallbackQuery(
                id="cb3",
                from_user=tg_user,
                chat_instance="ci1",
                data="source:tiktok",
                message=Message(
                    message_id=13,
                    date=now,
                    chat=chat,
                    from_user=tg_user,
                    text="poll",
                ),
            ),
        )
        await dp.feed_update(bot, upd_source)
        u_after_src = await db.get_user(9001)
        assert u_after_src is not None and u_after_src.source == "tiktok"

        # Dispatch real /get update
        upd_get = Update(
            update_id=5,
            message=Message(
                message_id=14,
                date=now,
                chat=chat,
                from_user=tg_user,
                text="/get",
            ),
        )
        await dp.feed_update(bot, upd_get)
        assert bot.await_count >= 5
    finally:
        for r in routers:
            r._parent_router = None
