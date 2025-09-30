"""Command handlers."""

from aiogram import Router, Bot
from aiogram.filters import Command
from aiogram.types import Message
from ..utils.channel import is_member
from ..utils.pdf import send_pdf

router = Router()


@router.message(Command("get"))
async def get_cmd(message: Message, bot: Bot):
    """Обработчик команды /get для получения PDF."""
    if await is_member(bot, message.from_user.id):
        await send_pdf(message)
    else:
        await message.answer("Сначала подпишись на канал и вернись — нажми «Проверить подписку».")