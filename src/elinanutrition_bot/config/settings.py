"""Configuration settings for the bot."""

import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# ─── НАСТРОЙКИ ИЗ .env ─────────────────────────────────────────────────────────
TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")               # обязательно
CHANNEL_ID = os.getenv("CHANNEL_ID")                  # -100xxxxxxxxxx  (лучше указать)
CHANNEL_USERNAME = os.getenv("CHANNEL_USERNAME", "")  # @your_public_channel (фоллбэк)
PDF_PATH = os.getenv("PDF_PATH", "")                  # локальный путь к PDF
PDF_URL = os.getenv("PDF_URL", "")                    # или публичная ссылка на PDF

# если CHANNEL_ID задан, приводим к int
if CHANNEL_ID:
    CHANNEL_ID = int(CHANNEL_ID)