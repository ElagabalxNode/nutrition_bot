"""PDF collection delivery utilities with Telegram file_id caching."""

import html
import logging
import os
from typing import Optional

from aiogram.exceptions import TelegramBadRequest
from aiogram.types import FSInputFile, Message

from ..config.settings import get_collection
from ..config.texts import COLLECTION_UNAVAILABLE_TEMPLATE

logger = logging.getLogger(__name__)

# In-memory cache: f"{kind}:{path}:{mtime_ns}" -> Telegram file_id
_FILE_ID_CACHE: dict[str, str] = {}


def _cache_key(kind: str, path: str) -> str:
    """Build a cache key invalidated automatically when file mtime changes."""
    try:
        mtime_ns = os.stat(path).st_mtime_ns
    except OSError:
        mtime_ns = 0
    return f"{kind}:{path}:{mtime_ns}"


async def _send_photo_cached(
    message: Message,
    image_path: str,
    caption: str,
) -> None:
    """Send a local cover image using cached Telegram file_id when possible."""
    key = _cache_key("photo", image_path)
    cached_id = _FILE_ID_CACHE.get(key)
    if cached_id:
        try:
            await message.answer_photo(cached_id, caption=caption)
            return
        except TelegramBadRequest as exc:
            logger.warning(
                "Cached photo file_id rejected for %s, re-uploading: %s",
                image_path,
                exc,
            )
            _FILE_ID_CACHE.pop(key, None)

    sent = await message.answer_photo(FSInputFile(image_path), caption=caption)
    photos = getattr(sent, "photo", None)
    if photos:
        _FILE_ID_CACHE[key] = photos[-1].file_id


async def _send_document_cached(
    message: Message,
    pdf_path: str,
    filename: str,
    caption: Optional[str] = None,
) -> None:
    """Send a local PDF document using cached Telegram file_id when possible."""
    key = _cache_key("document", pdf_path)
    cached_id = _FILE_ID_CACHE.get(key)
    kwargs = {"caption": caption} if caption is not None else {}

    if cached_id:
        try:
            await message.answer_document(cached_id, **kwargs)
            return
        except TelegramBadRequest as exc:
            logger.warning(
                "Cached document file_id rejected for %s, re-uploading: %s",
                pdf_path,
                exc,
            )
            _FILE_ID_CACHE.pop(key, None)

    sent = await message.answer_document(
        FSInputFile(pdf_path, filename=filename),
        **kwargs,
    )
    document = getattr(sent, "document", None)
    if document and getattr(document, "file_id", None):
        _FILE_ID_CACHE[key] = document.file_id


async def send_collection(message: Message, collection_key: str) -> bool:
    """Отправляет выбранный сборник (локальный PDF или ссылку) с обложкой."""
    col = get_collection(collection_key)
    if col is None:
        logger.warning("Requested unknown collection key: %r", collection_key)
        return False

    safe_caption = html.escape(col.caption)
    has_image = bool(col.image_path and os.path.exists(col.image_path))

    try:
        if col.pdf_path and os.path.exists(col.pdf_path):
            if has_image:
                await _send_photo_cached(message, col.image_path, caption=safe_caption)
                await _send_document_cached(
                    message,
                    col.pdf_path,
                    filename=col.filename,
                )
            else:
                await _send_document_cached(
                    message,
                    col.pdf_path,
                    filename=col.filename,
                    caption=safe_caption,
                )
            return True

        if col.pdf_path and not os.path.exists(col.pdf_path):
            logger.warning(
                "PDF path for collection '%s' does not exist: %s",
                collection_key,
                col.pdf_path,
            )

        if col.pdf_url and col.pdf_url.strip():
            escaped_url = html.escape(col.pdf_url.strip(), quote=True)
            escaped_title = html.escape(col.title.lower())
            link_html = f'<a href="{escaped_url}">Скачать {escaped_title}</a>'
            full_text = f"{safe_caption}\n\n📥 Ссылка на скачивание:\n{link_html}"

            if has_image:
                await _send_photo_cached(message, col.image_path, caption=full_text)
            else:
                await message.answer(full_text)
            return True

        logger.error(
            "Collection '%s' is not configured: pdf_path=%r, pdf_url=%r",
            collection_key,
            col.pdf_path,
            col.pdf_url,
        )
        await message.answer(
            COLLECTION_UNAVAILABLE_TEMPLATE.format(title=html.escape(col.title))
        )
        return False
    except Exception:
        logger.exception("Failed to send collection '%s'", collection_key)
        return False


async def send_pdf(message: Message, collection_key: str = "breakfast") -> bool:
    """Backward-compatible helper delegating to send_collection."""
    return await send_collection(message, collection_key)