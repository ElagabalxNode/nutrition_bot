"""Bot application assembly and entry point."""

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from .config.settings import TOKEN
from .database.database import Database
from .handlers import admin, callbacks, commands, start
from .utils.channel import check_bot_permissions

logger = logging.getLogger(__name__)


async def main() -> None:
    """Initialize database, routers, and run bot polling."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    if not TOKEN:
        raise RuntimeError("Не задан TELEGRAM_BOT_TOKEN в .env")

    bot = Bot(
        TOKEN,
        default=DefaultBotProperties(
            parse_mode=ParseMode.HTML,
            link_preview_is_disabled=True,
        ),
    )
    dp = Dispatcher()

    logger.info("Инициализируем базу данных...")
    db = Database()
    await db.init_db()
    dp["db"] = db

    dp.include_router(start.router)
    dp.include_router(callbacks.router)
    dp.include_router(commands.router)
    dp.include_router(admin.router)

    logger.info("Проверяем настройки бота...")
    await check_bot_permissions(bot)

    logger.info("Bot started. Ctrl+C to stop.")
    try:
        await dp.start_polling(bot)
    finally:
        await bot.session.close()


def run() -> None:
    """Synchronous entry point for CLI and console scripts."""
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Bot stopped by user.")
