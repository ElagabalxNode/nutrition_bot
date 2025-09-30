"""Channel-related utilities."""

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from ..config.settings import CHANNEL_ID


async def check_bot_permissions(bot: Bot) -> bool:
    """Проверяем, имеет ли бот права администратора в канале."""
    try:
        if not CHANNEL_ID:
            print("⚠️ CHANNEL_ID не указан")
            return False
            
        print(f"🔍 Проверяем права бота в канале {CHANNEL_ID}")
        bot_member = await bot.get_chat_member(chat_id=CHANNEL_ID, user_id=bot.id)
        status = getattr(bot_member, "status", None)
        
        print(f"📊 Статус бота в канале: {status}")
        
        if status in {"administrator", "creator"}:
            print("✅ Бот является администратором канала")
            return True
        else:
            print("❌ Бот НЕ является администратором канала")
            print("   Для проверки подписки бот должен быть администратором с правами 'Просматривать сообщения'")
            return False
            
    except TelegramForbiddenError as e:
        print(f"❌ Бот не имеет доступа к каналу: {e}")
        return False
    except TelegramBadRequest as e:
        print(f"❌ Ошибка запроса: {e}")
        return False
    except Exception as e:
        print(f"❌ Неожиданная ошибка при проверке прав бота: {e}")
        return False


async def is_member(bot: Bot, user_id: int) -> bool:
    """Проверяем, состоит ли пользователь в канале."""
    try:
        if not CHANNEL_ID:
            # Если не указан CHANNEL_ID, проверять нечего — считаем, что подписка есть.
            print("⚠️ CHANNEL_ID не указан, считаем что подписка есть")
            return True
        
        print(f"🔍 Проверяем подписку пользователя {user_id} в канале {CHANNEL_ID}")
        member = await bot.get_chat_member(chat_id=CHANNEL_ID, user_id=user_id)
        status = getattr(member, "status", None)
        print(f"📊 Статус пользователя: {status}")
        
        is_subscribed = status in {"member", "administrator", "creator"}
        print(f"✅ Результат проверки: {'подписан' if is_subscribed else 'не подписан'}")
        return is_subscribed
        
    except TelegramForbiddenError as e:
        print(f"❌ Ошибка доступа: Бот не имеет прав для проверки участников канала")
        print(f"   Детали: {e}")
        return False
    except TelegramBadRequest as e:
        print(f"❌ Ошибка запроса: {e}")
        return False
    except Exception as e:
        print(f"❌ Неожиданная ошибка при проверке подписки: {e}")
        return False