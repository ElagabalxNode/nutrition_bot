"""Tests for admin commands: auth, HTML escaping, parse_mode=None fallback, CSV export."""

import csv
import io
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import BufferedInputFile

from elinanutrition_bot.database.database import Database
from elinanutrition_bot.handlers import admin


def _make_message(user_id: int, text: str) -> MagicMock:
    msg = MagicMock()
    msg.from_user = SimpleNamespace(
        id=user_id,
        username="admin_user",
        first_name="Admin",
        last_name="One",
    )
    msg.text = text
    msg.answer = AsyncMock()
    msg.answer_document = AsyncMock()
    return msg


@pytest.mark.asyncio
async def test_admin_access_control_and_myid(
    db: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(admin, "ADMIN_IDS", [777])

    non_admin_msg = _make_message(123, "/stats")
    await admin.stats_command(non_admin_msg, db)
    assert "нет прав" in non_admin_msg.answer.call_args.args[0]

    for fn_call in (
        lambda m: admin.users_command(m, db),
        lambda m: admin.source_command(m, db),
        lambda m: admin.export_command(m, db),
        lambda m: admin.update_source_command(m, db),
        lambda m: admin.admin_help_command(m),
    ):
        m = _make_message(123, "/cmd")
        await fn_call(m)
        assert "нет прав" in m.answer.call_args.args[0]

    # /myid works for non-admin
    myid_msg = _make_message(123, "/myid")
    await admin.myid_command(myid_msg)
    assert "<code>123</code>" in myid_msg.answer.call_args.args[0]

    # /admin works for admin
    help_msg = _make_message(777, "/admin")
    await admin.admin_help_command(help_msg)
    assert "/stats" in help_msg.answer.call_args.args[0]
    assert "&lt;user_id&gt;" in help_msg.answer.call_args.args[0]


@pytest.mark.asyncio
async def test_stats_command_shows_per_collection_and_escapes_html(
    db: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(admin, "ADMIN_IDS", [777])

    await db.upsert_user(1, "u1", "A", None, source="<script>alert(1)</script>")
    await db.upsert_user(2, "u2", "B", None, source="instagram")
    await db.update_subscription_status(1, True)
    await db.mark_collection_received(1, "new_year")
    await db.mark_collection_received(1, "breakfast")
    await db.mark_collection_received(2, "new_year")

    msg = _make_message(777, "/stats")
    await admin.stats_command(msg, db)

    text = msg.answer.call_args.args[0]
    assert msg.answer.call_args.kwargs["parse_mode"] == ParseMode.HTML
    assert "Всего пользователей: <b>2</b>" in text
    assert "Подписанных: <b>1</b>" in text
    assert "Получили PDF: <b>2</b>" in text
    assert "Новогодние салаты: <b>2</b>" in text
    assert "Сборник завтраков: <b>1</b>" in text
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in text
    assert "<script>" not in text


@pytest.mark.asyncio
async def test_users_and_source_escape_html_and_fallback_parse_mode_none(
    db: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(admin, "ADMIN_IDS", [777])

    await db.upsert_user(
        10,
        username="bad_<user>&name",
        first_name="<b>Eva</b>",
        last_name="A&B",
        source="ig_<tag>",
    )
    await db.upsert_user(
        11,
        username=None,
        first_name="No<User>",
        last_name=None,
        source="ig_<tag>",
    )
    await db.mark_collection_received(10, "new_year")
    await db.mark_collection_received(10, "breakfast")

    # /users: HTML escaped + collection badges
    msg_users = _make_message(777, "/users")
    await admin.users_command(msg_users, db)
    text_users = msg_users.answer.call_args.args[0]
    assert "@bad_&lt;user&gt;&amp;name" in text_users
    assert "&lt;b&gt;Eva&lt;/b&gt; A&amp;B" in text_users
    assert "ig_&lt;tag&gt;" in text_users
    assert "🥗, 🥞" in text_users
    assert '<a href="tg://user?id=11">No&lt;User&gt;</a>' in text_users

    # Fallback on TelegramBadRequest MUST pass parse_mode=None!
    msg_fallback = _make_message(777, "/users")
    msg_fallback.answer = AsyncMock(
        side_effect=[
            TelegramBadRequest(method=MagicMock(), message="can't parse entities"),
            None,
        ]
    )
    await admin.users_command(msg_fallback, db)
    assert msg_fallback.answer.await_count == 2
    assert msg_fallback.answer.call_args_list[0].kwargs["parse_mode"] == ParseMode.HTML
    assert msg_fallback.answer.call_args_list[1].kwargs["parse_mode"] is None

    # /source without args -> escaped usage
    msg_src_usage = _make_message(777, "/source")
    await admin.source_command(msg_src_usage, db)
    assert "&lt;источник&gt;" in msg_src_usage.answer.call_args.args[0]

    # /source with nonexistent HTML-like source -> escaped empty message
    msg_src_empty = _make_message(777, "/source <unknown>")
    await admin.source_command(msg_src_empty, db)
    assert "&lt;unknown&gt;" in msg_src_empty.answer.call_args.args[0]

    # /source with matching users -> escaped + fallback works
    msg_src_ok = _make_message(777, "/source ig_<tag>")
    msg_src_ok.answer = AsyncMock(
        side_effect=[
            TelegramBadRequest(method=MagicMock(), message="bad html"),
            None,
        ]
    )
    await admin.source_command(msg_src_ok, db)
    assert msg_src_ok.answer.await_count == 2
    assert msg_src_ok.answer.call_args_list[1].kwargs["parse_mode"] is None


@pytest.mark.asyncio
async def test_update_source_uses_get_user_and_preserves_profile(
    db: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(admin, "ADMIN_IDS", [777])
    await db.upsert_user(55, "keep_me", "Elena", "Smirnova", source="organic")

    # Usage message escapes angle brackets
    msg_usage = _make_message(777, "/update_source 55")
    await admin.update_source_command(msg_usage, db)
    assert "&lt;user_id&gt; &lt;источник&gt;" in msg_usage.answer.call_args.args[0]

    # Invalid user_id
    msg_bad_id = _make_message(777, "/update_source abc instagram")
    await admin.update_source_command(msg_bad_id, db)
    assert "Неверный формат" in msg_bad_id.answer.call_args.args[0]

    # Nonexistent user
    msg_missing = _make_message(777, "/update_source 99999 instagram")
    await admin.update_source_command(msg_missing, db)
    assert "не найден" in msg_missing.answer.call_args.args[0]

    # Valid update preserves username/first_name/last_name and escapes HTML in confirmation
    get_all_spy = AsyncMock(side_effect=AssertionError("Must not call get_all_users"))
    monkeypatch.setattr(db, "get_all_users", get_all_spy)

    msg_ok = _make_message(777, "/update_source 55 <tg_ads>")
    await admin.update_source_command(msg_ok, db)
    assert "&lt;tg_ads&gt;" in msg_ok.answer.call_args.args[0]
    assert "<tg_ads>" not in msg_ok.answer.call_args.args[0]

    updated = await db.get_user(55)
    assert updated is not None
    assert updated.source == "<tg_ads>"
    assert updated.username == "keep_me"
    assert updated.first_name == "Elena"
    assert updated.last_name == "Smirnova"


@pytest.mark.asyncio
async def test_export_csv_bom_quoting_and_formula_injection_neutralization(
    db: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(admin, "ADMIN_IDS", [777])

    # Empty DB
    msg_empty = _make_message(777, "/export")
    await admin.export_command(msg_empty, db)
    assert "Нет данных" in msg_empty.answer.call_args.args[0]

    # Populate tricky rows: commas, quotes, newlines, and formula-injection payloads
    await db.upsert_user(
        1,
        username='=HYPERLINK("http://evil")',
        first_name='Alice, "The Boss"\nLine2',
        last_name="+12345",
        source="-malicious",
    )
    await db.upsert_user(
        2,
        username="@handle",
        first_name="\t=cmd",
        last_name="  =leading_space",
        source="+payload",
    )
    await db.upsert_user(
        3,
        username="cr_user",
        first_name="\r=cr_payload",
        last_name="Normal",
        source="organic",
    )
    await db.update_subscription_status(1, True)
    await db.mark_collection_received(1, "new_year")
    await db.mark_collection_received(1, "breakfast")
    await db.mark_collection_received(2, "breakfast")

    msg = _make_message(777, "/export")
    await admin.export_command(msg, db)

    msg.answer_document.assert_awaited_once()
    doc = msg.answer_document.call_args.args[0]
    assert isinstance(doc, BufferedInputFile)
    assert doc.filename == "users_export.csv"

    raw_bytes = doc.data
    assert raw_bytes.startswith(b"\xef\xbb\xbf")  # UTF-8 BOM

    decoded = raw_bytes.decode("utf-8-sig")
    rows = list(csv.reader(io.StringIO(decoded, newline="")))
    assert rows[0] == [
        "ID",
        "Username",
        "First Name",
        "Last Name",
        "Subscribed",
        "PDF Received",
        "Collections",
        "New Year Received",
        "Breakfast Received",
        "Source",
        "Created At",
        "Last Activity",
    ]
    assert len(rows) == 4

    by_id = {row[0]: row for row in rows[1:]}

    r1 = by_id["1"]
    assert r1[1] == '\'=HYPERLINK("http://evil")'
    assert r1[2] == 'Alice, "The Boss"\nLine2'
    assert r1[3] == "'+12345"
    assert r1[4] == "True"
    assert r1[5] == "True"
    assert r1[6] == "new_year,breakfast"
    assert r1[7] == "True"
    assert r1[8] == "True"
    assert r1[9] == "'-malicious"

    r2 = by_id["2"]
    assert r2[1] == "'@handle"
    assert r2[2] == "'\t=cmd"
    assert r2[3] == "'  =leading_space"
    assert r2[6] == "breakfast"
    assert r2[7] == "False"
    assert r2[8] == "True"
    assert r2[9] == "'+payload"

    r3 = by_id["3"]
    assert r3[2] == "'\r=cr_payload"
    assert admin._sanitize_csv_cell("\r+payload") == "'\r+payload"
    assert admin._sanitize_csv_cell(None) == ""
    assert admin._sanitize_csv_cell("") == ""
    assert admin._sanitize_csv_cell("normal_text") == "normal_text"


def test_chunk_text_by_lines() -> None:
    lines = [f"line-{i:03d}" for i in range(20)]
    chunks = admin.chunk_text_by_lines("\n".join(lines), limit=30)
    assert len(chunks) > 1
    assert all(len(c) <= 30 for c in chunks)
    assert "\n".join(chunks) == "\n".join(lines)
