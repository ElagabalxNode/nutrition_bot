"""Main entry point for Elinanutrition Bot."""

import asyncio
import sys
import os
from pathlib import Path

# Add src directory to Python path
src_path = Path(__file__).parent / "src"
sys.path.insert(0, str(src_path))

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from elinanutrition_bot.config.settings import TOKEN
from elinanutrition_bot.handlers import start, callbacks, commands, admin
from elinanutrition_bot.utils.channel import check_bot_permissions
from elinanutrition_bot.database.database import Database


async def main():
    """Main function to start the bot."""
    if not TOKEN:
        raise RuntimeError("Не задан TELEGRAM_BOT_TOKEN в .env")
    
    bot = Bot(TOKEN, default=DefaultBotProperties(parse_mode="Markdown"))
    dp = Dispatcher()
    
    # Инициализируем базу данных
    print("🗄️ Инициализируем базу данных...")
    db = Database()
    await db.init_db()
    
    # Include routers
    dp.include_router(start.router)
    dp.include_router(callbacks.router)
    dp.include_router(commands.router)
    dp.include_router(admin.router)
    
    # Проверяем права бота в канале
    print("🔧 Проверяем настройки бота...")
    await check_bot_permissions(bot)
    
    print("Bot started. Ctrl+C to stop.")
    try:
        await dp.start_polling(bot)
    except KeyboardInterrupt:
        print("Bot stopped by user.")
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())