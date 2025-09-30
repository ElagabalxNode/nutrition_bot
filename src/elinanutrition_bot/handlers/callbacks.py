"""Callback query handlers."""

from aiogram import Router, Bot, F
from aiogram.types import CallbackQuery
from aiogram.exceptions import TelegramBadRequest
from ..utils.channel import is_member
from ..utils.keyboards import kb_join_and_check, kb_get_pdf
from ..utils.pdf import send_pdf
from ..database.database import Database

router = Router()


@router.callback_query(F.data == "check")
async def check(call: CallbackQuery, bot: Bot):
    """Обработчик проверки подписки на канал."""
    ok = await is_member(bot, call.from_user.id)
    
    # Обновляем статус подписки в базе данных
    db = Database()
    await db.update_subscription_status(call.from_user.id, ok)
    
    if ok:
        await call.message.edit_text(
            "Отлично! Подписку вижу ✅\nНажми кнопку ниже, чтобы получить PDF.",
            reply_markup=kb_get_pdf()
        )
    else:
        await call.answer("Пока не вижу подписки. Вступи и нажми «Проверить» снова.", show_alert=True)
        try:
            await call.message.edit_reply_markup(reply_markup=kb_join_and_check())
        except TelegramBadRequest:
            pass


@router.callback_query(F.data.startswith("source_"))
async def source_selection(call: CallbackQuery):
    """Обработчик выбора источника трафика."""
    # Извлекаем источник из callback_data: source_instagram -> instagram
    source = call.data.replace("source_", "")
    
    # Добавляем пользователя в базу данных с выбранным источником
    db = Database()
    await db.add_user(
        user_id=call.from_user.id,
        username=call.from_user.username,
        first_name=call.from_user.first_name,
        last_name=call.from_user.last_name,
        source=source
    )
    
    # Показываем основное приветствие
    hello = (
        "Привет!\n"
        "Меня зовут Элина, я современный нутрициолог, поэтому я не поддерживаю \"попить витаминчики для поднятия иммунитета\", отказ от сахара и строгий подсчет калорий.\n"
        "Здоровое питание должно быть вкусное и понятное, поэтому скачивайте бесплатный сборник завтраков 👇🎁\n\n"
        "1) Подпишись на телеграм канал [Ложка смысла 🍋](https://t.me/elinanutri)\n"
        "2) Нажми «Проверить подписку»\n"
        "3) Получи PDF по кнопке «Получить сборник»"
        "\n\n"
        "Где еще посмотреть мои рецепты:\n"
        "[📺 YouTube](https://www.youtube.com/channel/UCGr929vYvTGWhCWK_rEvMsg)\n"
        "[📷 Instagram](https://www.instagram.com/elinanutrition/)\n"
        "[🎵 TikTok](https://www.tiktok.com/@elinanutrition?_t=ZM-908BijUX2x2&_r=1)\n"
    )
    
    await call.message.edit_text(hello, reply_markup=kb_join_and_check())
    await call.answer(f"✅ Источник записан: {source}")


@router.callback_query(F.data == "pdf")
async def pdf(call: CallbackQuery):
    """Обработчик получения PDF."""
    # Отмечаем, что пользователь получил PDF
    db = Database()
    await db.mark_pdf_received(call.from_user.id)
    
    await send_pdf(call.message)