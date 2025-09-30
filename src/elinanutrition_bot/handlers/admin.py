"""Admin commands for user statistics and management."""

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramBadRequest
from ..database.database import Database

router = Router()

# ID администраторов (добавьте свои ID)
ADMIN_IDS = [1017596699]  # Замените на реальные ID администраторов
# Чтобы узнать свой ID, отправьте боту /start и посмотрите в логах


def is_admin(user_id: int) -> bool:
    """Проверяем, является ли пользователь администратором."""
    return user_id in ADMIN_IDS


MAX_LEN = 4096  # лимит Telegram


def chunk_text_by_lines(text: str, limit: int = MAX_LEN):
    """Режет текст по строкам так, чтобы не превышать лимит"""
    parts, cur, cur_len = [], [], 0
    for line in text.splitlines():
        add = len(line) + 1  # строка + \n
        if cur_len + add > limit:
            parts.append("\n".join(cur))
            cur, cur_len = [line], add
        else:
            cur.append(line)
            cur_len += add
    if cur:
        parts.append("\n".join(cur))
    return parts




@router.message(Command("stats"))
async def stats_command(message: Message):
    """Показать статистику пользователей."""
    if not is_admin(message.from_user.id):
        await message.answer("❌ У вас нет прав для выполнения этой команды.")
        return
    
    try:
        db = Database()
        stats = await db.get_stats()
        
        stats_text = (
            f"📊 <b>Статистика бота</b>\n\n"
            f"👥 Всего пользователей: <b>{stats.total_users}</b>\n"
            f"✅ Подписанных: <b>{stats.subscribed_users}</b>\n"
            f"📥 Получили PDF: <b>{stats.pdf_received_users}</b>\n\n"
            f"📈 <b>По источникам:</b>\n"
        )
        
        for source, count in stats.users_by_source.items():
            stats_text += f"• {source}: <b>{count}</b>\n"
        
        await message.answer(stats_text, parse_mode=ParseMode.HTML)
    except Exception as e:
        await message.answer(f"❌ Ошибка при получении статистики: {str(e)}")


@router.message(Command("users"))
async def users_command(message: Message):
    """Показать список пользователей."""
    if not is_admin(message.from_user.id):
        await message.answer("❌ У вас нет прав для выполнения этой команды.")
        return
    
    db = Database()
    users = await db.get_all_users()
    
    if not users:
        await message.answer("📭 Пользователей пока нет.")
        return
    
    lines = ["📋 <b>Список пользователей:</b>\n"]
    for user in users[:10]:  # Показываем только первых 10
        status_emoji = "✅" if user.is_subscribed else "❌"
        pdf_emoji = "📥" if user.pdf_received else "📭"
        
        # Безопасное отображение данных пользователя
        username = user.username or "без username"
        full_name = f"{user.first_name or ''} {user.last_name or ''}".strip() or "—"
        
        user_link = (f"@{username}" if username != "без username" 
                    else f"<a href='tg://user?id={user.user_id}'>{full_name}</a>")
        
        lines.append(
            f"{user_link} | ID: <code>{user.user_id}</code>\n"
            f"👤 Имя: {full_name}\n"
            f"📊 Подписка: {status_emoji} | PDF: {pdf_emoji}\n"
            f"📈 Источник: {user.source}\n"
            f"📅 Дата: {user.created_at.strftime('%d.%m.%Y %H:%M') if user.created_at else 'Неизвестно'}\n"
            f"---"
        )
    
    text = "\n".join(lines)
    if len(users) > 10:
        text += f"\n\n... и еще {len(users) - 10} пользователей"
    
    # Отправляем частями, если список слишком длинный
    for chunk in chunk_text_by_lines(text):
        try:
            await message.answer(chunk, parse_mode=ParseMode.HTML)
        except TelegramBadRequest:
            # fallback — отправляем как обычный текст
            await message.answer(chunk)


@router.message(Command("source"))
async def source_command(message: Message):
    """Показать пользователей по источнику."""
    if not is_admin(message.from_user.id):
        await message.answer("❌ У вас нет прав для выполнения этой команды.")
        return
    
    # Парсим команду: /source instagram
    parts = message.text.split(maxsplit=1)
    if len(parts) < 2:
        await message.answer("Использование: /source <источник>\nПример: /source instagram")
        return
    
    source = parts[1].lower()
    db = Database()
    users = await db.get_users_by_source(source)
    
    if not users:
        await message.answer(f"📭 Пользователей с источником '{source}' не найдено.")
        return
    
    lines = [f"👥 <b>Пользователи с источником '{source}':</b>\n"]
    for user in users[:10]:  # Показываем только первых 10
        status_emoji = "✅" if user.is_subscribed else "❌"
        pdf_emoji = "📥" if user.pdf_received else "📭"
        
        # Безопасное отображение данных пользователя
        username = user.username or "без username"
        full_name = f"{user.first_name or ''} {user.last_name or ''}".strip() or "—"
        
        user_link = (f"@{username}" if username != "без username" 
                    else f"<a href='tg://user?id={user.user_id}'>{full_name}</a>")
        
        lines.append(
            f"{user_link} | ID: <code>{user.user_id}</code>\n"
            f"👤 Имя: {full_name}\n"
            f"📊 Подписка: {status_emoji} | PDF: {pdf_emoji}\n"
            f"📅 Дата: {user.created_at.strftime('%d.%m.%Y %H:%M') if user.created_at else 'Неизвестно'}\n"
            f"---"
        )
    
    text = "\n".join(lines)
    if len(users) > 10:
        text += f"\n\n... и еще {len(users) - 10} пользователей"
    
    # Отправляем частями, если список слишком длинный
    for chunk in chunk_text_by_lines(text):
        try:
            await message.answer(chunk, parse_mode=ParseMode.HTML)
        except TelegramBadRequest:
            # fallback — отправляем как обычный текст
            await message.answer(chunk)


@router.message(Command("export"))
async def export_command(message: Message):
    """Экспорт данных пользователей в CSV."""
    if not is_admin(message.from_user.id):
        await message.answer("❌ У вас нет прав для выполнения этой команды.")
        return
    
    db = Database()
    users = await db.get_all_users()
    
    if not users:
        await message.answer("📭 Нет данных для экспорта.")
        return
    
    # Создаем CSV данные
    csv_data = "ID,Username,First Name,Last Name,Subscribed,PDF Received,Source,Created At\n"
    
    for user in users:
        csv_data += (
            f"{user.user_id},"
            f"{user.username or ''},"
            f"{user.first_name or ''},"
            f"{user.last_name or ''},"
            f"{user.is_subscribed},"
            f"{user.pdf_received},"
            f"{user.source},"
            f"{user.created_at.strftime('%Y-%m-%d %H:%M:%S') if user.created_at else ''}\n"
        )
    
    # Отправляем как файл
    from aiogram.types import BufferedInputFile
    file = BufferedInputFile(csv_data.encode('utf-8'), filename="users_export.csv")
    await message.answer_document(file, caption="📊 Экспорт данных пользователей")


@router.message(Command("update_source"))
async def update_source_command(message: Message):
    """Обновить источник пользователя."""
    if not is_admin(message.from_user.id):
        await message.answer("❌ У вас нет прав для выполнения этой команды.")
        return
    
    # Парсим команду: /update_source <user_id> <новый_источник>
    parts = message.text.split(maxsplit=2)
    if len(parts) < 3:
        await message.answer(
            "Использование: /update_source <user_id> <источник>\n"
            "Пример: /update_source 123456789 instagram"
        )
        return
    
    try:
        user_id = int(parts[1])
        new_source = parts[2].lower()
    except ValueError:
        await message.answer("❌ Неверный формат user_id. Должно быть число.")
        return
    
    db = Database()
    
    # Проверяем, существует ли пользователь
    users = await db.get_all_users()
    user_exists = any(user.user_id == user_id for user in users)
    
    if not user_exists:
        await message.answer(f"❌ Пользователь с ID {user_id} не найден.")
        return
    
    # Обновляем источник
    success = await db.add_user(
        user_id=user_id,
        source=new_source
    )
    
    if success:
        await message.answer(
            f"✅ Источник пользователя {user_id} обновлен на <b>{new_source}</b>",
            parse_mode=ParseMode.HTML
        )
    else:
        await message.answer("❌ Ошибка при обновлении источника.")


@router.message(Command("admin"))
async def admin_help_command(message: Message):
    """Показать список админских команд."""
    if not is_admin(message.from_user.id):
        await message.answer("❌ У вас нет прав для выполнения этой команды.")
        return
    
    help_text = (
        "🛠 <b>Админские команды:</b>\n\n"
        "📊 <b>/stats</b> — показать статистику пользователей\n"
        "👥 <b>/users</b> — список всех зарегистрированных пользователей\n"
        "🔍 <b>/source &lt;источник&gt;</b> — показать пользователей по источнику\n"
        "📝 <b>/update_source &lt;user_id&gt; &lt;источник&gt;</b> — обновить источник пользователя\n"
        "📤 <b>/export</b> — экспорт данных пользователей в CSV файл\n"
        "🪪 <b>/myid</b> — узнать свой Telegram ID\n\n"
        "<b>Примеры использования:</b>\n"
        "• <code>/source instagram</code> — показать пользователей из Instagram\n"
        "• <code>/update_source 123456789 youtube</code> — изменить источник пользователя\n"
        "• <code>/export</code> — скачать файл с данными всех пользователей\n\n"
        "💡 <b>Совет:</b> Используйте <code>/myid</code> чтобы узнать ID пользователя для команд"
    )
    
    await message.answer(help_text, parse_mode=ParseMode.HTML)


@router.message(Command("myid"))
async def myid_command(message: Message):
    """Показать свой ID пользователя."""
    await message.answer(
        f"🪪 Твой Telegram ID: <code>{message.from_user.id}</code>",
        parse_mode=ParseMode.HTML
    )