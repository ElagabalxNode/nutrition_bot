"""Admin commands for user statistics and management."""

import csv
import html
import io
import logging
from typing import Optional

from aiogram import Router
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.types import BufferedInputFile, Message

from ..config.settings import ADMIN_IDS, COLLECTION_ORDER, COLLECTIONS
from ..database.database import Database
from ..database.models import User

logger = logging.getLogger(__name__)
router = Router()

MAX_LEN = 4096  # лимит Telegram

_COLLECTION_BADGES: dict[str, str] = {
    "new_year": "🥗",
    "breakfast": "🥞",
}

_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def is_admin(user_id: int) -> bool:
    """Проверяем, является ли пользователь администратором."""
    return user_id in ADMIN_IDS


def chunk_text_by_lines(text: str, limit: int = MAX_LEN) -> list[str]:
    """Режет текст по строкам так, чтобы не превышать лимит."""
    parts: list[str] = []
    cur: list[str] = []
    cur_len = 0
    for line in text.splitlines():
        add = len(line) + (1 if cur else 0)
        if cur and cur_len + add > limit:
            parts.append("\n".join(cur))
            cur = [line]
            cur_len = len(line)
        else:
            cur.append(line)
            cur_len += add
    if cur:
        parts.append("\n".join(cur))
    return parts


async def _send_html_chunks(message: Message, text: str) -> None:
    """Отправляет длинное HTML-сообщение частями с безопасным plain-text fallback."""
    for chunk in chunk_text_by_lines(text):
        try:
            await message.answer(chunk, parse_mode=ParseMode.HTML)
        except TelegramBadRequest:
            await message.answer(chunk, parse_mode=None)


def _format_user_collections(collections: list[str]) -> str:
    """Форматирует список полученных пользователем сборников."""
    if not collections:
        return "—"
    ordered = [k for k in COLLECTION_ORDER if k in collections]
    extras = [k for k in collections if k not in COLLECTION_ORDER]
    badges: list[str] = []
    for key in ordered + extras:
        if key in _COLLECTION_BADGES:
            badges.append(_COLLECTION_BADGES[key])
        elif key in COLLECTIONS:
            badges.append(html.escape(COLLECTIONS[key].title))
        else:
            badges.append(html.escape(key))
    return ", ".join(badges)


def _format_users_list(title: str, users: list[User], limit: int = 10) -> str:
    """Форматирует список пользователей с экранированием HTML."""
    lines = [f"{title}\n"]
    for user in users[:limit]:
        status_emoji = "✅" if user.is_subscribed else "❌"
        pdf_emoji = "📥" if user.pdf_received else "📭"

        raw_full_name = f"{user.first_name or ''} {user.last_name or ''}".strip() or "—"
        safe_full_name = html.escape(raw_full_name)

        if user.username:
            user_link = f"@{html.escape(user.username)}"
        else:
            user_link = f'<a href="tg://user?id={user.user_id}">{safe_full_name}</a>'

        safe_source = html.escape(user.source or "organic")
        collections_str = _format_user_collections(user.collections)
        created_str = (
            user.created_at.strftime("%d.%m.%Y %H:%M")
            if user.created_at
            else "Неизвестно"
        )

        lines.append(
            f"{user_link} | ID: <code>{user.user_id}</code>\n"
            f"👤 Имя: {safe_full_name}\n"
            f"📊 Подписка: {status_emoji} | PDF: {pdf_emoji} ({collections_str})\n"
            f"📈 Источник: {safe_source}\n"
            f"📅 Дата: {created_str}\n"
            f"---"
        )

    text = "\n".join(lines)
    if len(users) > limit:
        text += f"\n\n... и еще {len(users) - limit} пользователей"
    return text


def _sanitize_csv_cell(value: Optional[str]) -> str:
    """Нейтрализует CSV formula injection в текстовых ячейках."""
    if value is None:
        return ""
    text = str(value)
    if not text:
        return ""
    if text[0] in _CSV_FORMULA_PREFIXES or text.lstrip().startswith(_CSV_FORMULA_PREFIXES):
        return f"'{text}"
    return text


@router.message(Command("stats"))
async def stats_command(message: Message, db: Database) -> None:
    """Показать статистику пользователей и выдач сборников."""
    if not message.from_user or not is_admin(message.from_user.id):
        await message.answer("❌ У вас нет прав для выполнения этой команды.")
        return

    try:
        stats = await db.get_stats()

        lines = [
            "📊 <b>Статистика бота</b>\n",
            f"👥 Всего пользователей: <b>{stats.total_users}</b>",
            f"✅ Подписанных: <b>{stats.subscribed_users}</b>",
            f"📥 Получили PDF: <b>{stats.pdf_received_users}</b>\n",
            "📚 <b>По сборникам:</b>",
        ]

        for key in COLLECTION_ORDER:
            col = COLLECTIONS.get(key)
            title = html.escape(col.title if col else key)
            count = stats.collections_by_key.get(key, 0)
            lines.append(f"• {title}: <b>{count}</b>")

        for key, count in stats.collections_by_key.items():
            if key not in COLLECTION_ORDER:
                lines.append(f"• {html.escape(key)}: <b>{count}</b>")

        lines.append("\n📈 <b>По источникам:</b>")
        if stats.users_by_source:
            for source, count in stats.users_by_source.items():
                lines.append(f"• {html.escape(str(source))}: <b>{count}</b>")
        else:
            lines.append("• Нет данных")

        await message.answer("\n".join(lines), parse_mode=ParseMode.HTML)
    except Exception as exc:
        logger.exception("Ошибка при получении статистики")
        await message.answer(
            f"❌ Ошибка при получении статистики: {html.escape(str(exc))}",
            parse_mode=ParseMode.HTML,
        )


@router.message(Command("users"))
async def users_command(message: Message, db: Database) -> None:
    """Показать список пользователей."""
    if not message.from_user or not is_admin(message.from_user.id):
        await message.answer("❌ У вас нет прав для выполнения этой команды.")
        return

    users = await db.get_all_users()
    if not users:
        await message.answer("📭 Пользователей пока нет.")
        return

    text = _format_users_list("📋 <b>Список пользователей:</b>", users)
    await _send_html_chunks(message, text)


@router.message(Command("source"))
async def source_command(message: Message, db: Database) -> None:
    """Показать пользователей по источнику."""
    if not message.from_user or not is_admin(message.from_user.id):
        await message.answer("❌ У вас нет прав для выполнения этой команды.")
        return

    parts = (message.text or "").split(maxsplit=1)
    if len(parts) < 2 or not parts[1].strip():
        await message.answer(
            "Использование: /source &lt;источник&gt;\nПример: /source instagram",
            parse_mode=ParseMode.HTML,
        )
        return

    source = parts[1].strip().lower()
    users = await db.get_users_by_source(source)
    if not users:
        await message.answer(
            f"📭 Пользователей с источником «{html.escape(source)}» не найдено.",
            parse_mode=ParseMode.HTML,
        )
        return

    text = _format_users_list(
        f"👥 <b>Пользователи с источником «{html.escape(source)}»:</b>",
        users,
    )
    await _send_html_chunks(message, text)


@router.message(Command("export"))
async def export_command(message: Message, db: Database) -> None:
    """Экспорт данных пользователей в CSV."""
    if not message.from_user or not is_admin(message.from_user.id):
        await message.answer("❌ У вас нет прав для выполнения этой команды.")
        return

    users = await db.get_all_users()
    if not users:
        await message.answer("📭 Нет данных для экспорта.")
        return

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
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
    )

    for user in users:
        user_collections = set(user.collections or [])
        ordered_collections = [
            k for k in COLLECTION_ORDER if k in user_collections
        ] + [k for k in (user.collections or []) if k not in COLLECTION_ORDER]

        writer.writerow(
            [
                user.user_id,
                _sanitize_csv_cell(user.username),
                _sanitize_csv_cell(user.first_name),
                _sanitize_csv_cell(user.last_name),
                user.is_subscribed,
                user.pdf_received,
                _sanitize_csv_cell(",".join(ordered_collections)),
                "new_year" in user_collections,
                "breakfast" in user_collections,
                _sanitize_csv_cell(user.source),
                user.created_at.strftime("%Y-%m-%d %H:%M:%S") if user.created_at else "",
                user.last_activity.strftime("%Y-%m-%d %H:%M:%S")
                if user.last_activity
                else "",
            ]
        )

    file = BufferedInputFile(
        output.getvalue().encode("utf-8-sig"),
        filename="users_export.csv",
    )
    await message.answer_document(file, caption="📊 Экспорт данных пользователей")


@router.message(Command("update_source"))
async def update_source_command(message: Message, db: Database) -> None:
    """Обновить источник пользователя."""
    if not message.from_user or not is_admin(message.from_user.id):
        await message.answer("❌ У вас нет прав для выполнения этой команды.")
        return

    parts = (message.text or "").split(maxsplit=2)
    if len(parts) < 3 or not parts[2].strip():
        await message.answer(
            "Использование: /update_source &lt;user_id&gt; &lt;источник&gt;\n"
            "Пример: /update_source 123456789 instagram",
            parse_mode=ParseMode.HTML,
        )
        return

    try:
        user_id = int(parts[1])
    except ValueError:
        await message.answer("❌ Неверный формат user_id. Должно быть число.")
        return

    new_source = parts[2].strip().lower()
    user = await db.get_user(user_id)
    if user is None:
        await message.answer(
            f"❌ Пользователь с ID <code>{user_id}</code> не найден.",
            parse_mode=ParseMode.HTML,
        )
        return

    success = await db.update_user_source(user_id, new_source)
    if success:
        await message.answer(
            f"✅ Источник пользователя <code>{user_id}</code> обновлен на "
            f"<b>{html.escape(new_source)}</b>",
            parse_mode=ParseMode.HTML,
        )
    else:
        await message.answer("❌ Ошибка при обновлении источника.")


@router.message(Command("admin"))
async def admin_help_command(message: Message) -> None:
    """Показать список админских команд."""
    if not message.from_user or not is_admin(message.from_user.id):
        await message.answer("❌ У вас нет прав для выполнения этой команды.")
        return

    help_text = (
        "🛠 <b>Админские команды:</b>\n\n"
        "📊 <b>/stats</b> — показать статистику пользователей и сборников\n"
        "👥 <b>/users</b> — список последних зарегистрированных пользователей\n"
        "🔍 <b>/source &lt;источник&gt;</b> — показать пользователей по источнику\n"
        "📝 <b>/update_source &lt;user_id&gt; &lt;источник&gt;</b> — обновить источник пользователя\n"
        "📤 <b>/export</b> — экспорт данных пользователей в CSV файл\n"
        "🪪 <b>/myid</b> — узнать свой Telegram ID\n\n"
        "<b>Примеры использования:</b>\n"
        "• <code>/source instagram</code> — показать пользователей из Instagram\n"
        "• <code>/update_source 123456789 youtube</code> — изменить источник пользователя\n"
        "• <code>/export</code> — скачать файл с данными всех пользователей\n\n"
        "💡 <b>Совет:</b> Используйте <code>/myid</code>, чтобы узнать ID пользователя для команд"
    )

    await message.answer(help_text, parse_mode=ParseMode.HTML)


@router.message(Command("myid"))
async def myid_command(message: Message) -> None:
    """Показать свой ID пользователя."""
    if not message.from_user:
        return

    await message.answer(
        f"🪪 Твой Telegram ID: <code>{message.from_user.id}</code>",
        parse_mode=ParseMode.HTML,
    )