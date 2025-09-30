"""Start command handler."""

from aiogram import Router, Bot
from aiogram.filters import CommandStart
from aiogram.types import Message
from ..utils.keyboards import kb_join_and_check, kb_source_selection
from ..database.database import Database

router = Router()


@router.message(CommandStart())
async def start(message: Message, bot: Bot):
    """Обработчик команды /start."""
    # Опционально парсим источник: /start instagram  →  "instagram"
    parts = (message.text or "").split(maxsplit=1)
    source = parts[1].lower() if len(parts) == 2 else None

    if source:
        # Если источник указан в команде, сразу регистрируем пользователя
        db = Database()
        await db.add_user(
            user_id=message.from_user.id,
            username=message.from_user.username,
            first_name=message.from_user.first_name,
            last_name=message.from_user.last_name,
            source=source
        )
        
        # Показываем приветствие с кнопками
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
        await message.answer(hello, reply_markup=kb_join_and_check())
    else:
        # Если источник не указан, показываем меню выбора источника
        welcome_text = (
            "👋 Привет! Добро пожаловать!\n\n"
            "Меня зовут Элина, я современный нутрициолог.\n"
            "Сначала расскажи, откуда ты узнал обо мне?"
        )
        await message.answer(welcome_text, reply_markup=kb_source_selection())