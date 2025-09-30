"""PDF-related utilities."""

import os
from aiogram.types import Message, FSInputFile
from ..config.settings import PDF_PATH, PDF_URL


async def send_pdf(message: Message):
    """Отдаём файл либо ссылку с изображением."""
    caption = "Вот твой бесплатный сборник завтраков 🥞💪"
    
    # Хардкод для изображения
    image_path = "1.png"
    
    if PDF_PATH and os.path.exists(PDF_PATH):
        # Отправляем изображение с подписью
        if os.path.exists(image_path):
            await message.answer_photo(
                FSInputFile(image_path),
                caption=caption
            )
        # Затем отправляем PDF
        await message.answer_document(
            FSInputFile(PDF_PATH, filename="Сборник.pdf")
        )
    elif PDF_URL:
        # Отправляем изображение с подписью и ссылкой
        if os.path.exists(image_path):
            await message.answer_photo(
                FSInputFile(image_path),
                caption=f"{caption}\n\n📥 Ссылка на скачивание:\n[Скачать сборник завтраков]({PDF_URL})"
            )
        else:
            # Отправляем только ссылку
            await message.answer(f"Готово! 📥 Ссылка на скачивание:\n[Скачать сборник завтраков]({PDF_URL})")
    else:
        await message.answer("Файл не найден. Укажи PDF_PATH или PDF_URL в .env")