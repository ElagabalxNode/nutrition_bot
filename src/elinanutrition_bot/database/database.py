"""Database operations for user tracking."""

import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime
from typing import AsyncIterator, Optional

import aiosqlite

from ..config.settings import DB_PATH
from .models import User, UserStats

logger = logging.getLogger(__name__)


def _parse_datetime(value: Optional[str]) -> Optional[datetime]:
    """Safely parse ISO datetime strings stored in SQLite."""
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        logger.warning("Unable to parse datetime value from DB: %r", value)
        return None


def _row_to_user(row: tuple, collections: list[str]) -> User:
    """Convert a SELECT row from the users table into a User dataclass."""
    return User(
        user_id=row[0],
        username=row[1],
        first_name=row[2],
        last_name=row[3],
        is_subscribed=bool(row[4]),
        pdf_received=bool(row[5]),
        pdf_received_at=_parse_datetime(row[6]),
        source=row[7] or "organic",
        source_asked=bool(row[8]),
        collections=collections,
        created_at=_parse_datetime(row[9]),
        last_activity=_parse_datetime(row[10]),
    )


class Database:
    """Класс для работы с базой данных пользователей."""

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = str(db_path) if db_path else DB_PATH

    @asynccontextmanager
    async def _connect(self) -> AsyncIterator[aiosqlite.Connection]:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("PRAGMA foreign_keys = ON")
            yield db

    async def init_db(self) -> None:
        """Инициализация базы данных, создание таблиц и мягкая миграция."""
        parent_dir = os.path.dirname(self.db_path)
        if parent_dir:
            os.makedirs(parent_dir, exist_ok=True)

        async with self._connect() as db:
            await db.execute("PRAGMA journal_mode = WAL")
            await db.execute("PRAGMA foreign_keys = ON")

            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY,
                    username TEXT,
                    first_name TEXT,
                    last_name TEXT,
                    is_subscribed BOOLEAN DEFAULT FALSE,
                    pdf_received BOOLEAN DEFAULT FALSE,
                    pdf_received_at TEXT,
                    source TEXT DEFAULT 'organic',
                    source_asked BOOLEAN DEFAULT FALSE,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    last_activity TEXT DEFAULT CURRENT_TIMESTAMP
                )
                """
            )

            # Soft migration for existing databases created before source_asked existed
            cursor = await db.execute("PRAGMA table_info(users)")
            columns = {row[1] for row in await cursor.fetchall()}
            if "source_asked" not in columns:
                await db.execute(
                    "ALTER TABLE users ADD COLUMN source_asked BOOLEAN DEFAULT FALSE"
                )
                logger.info("Applied DB migration: added column users.source_asked")

            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS user_collections (
                    user_id INTEGER NOT NULL,
                    collection_key TEXT NOT NULL,
                    received_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (user_id, collection_key),
                    FOREIGN KEY (user_id) REFERENCES users(user_id)
                )
                """
            )

            # Idempotent backfill: legacy users with pdf_received=1 get 'breakfast'
            await db.execute(
                """
                INSERT OR IGNORE INTO user_collections (user_id, collection_key, received_at)
                SELECT user_id, 'breakfast', COALESCE(pdf_received_at, last_activity, CURRENT_TIMESTAMP)
                FROM users
                WHERE pdf_received = 1
                  AND NOT EXISTS (
                      SELECT 1 FROM user_collections uc WHERE uc.user_id = users.user_id
                  )
                """
            )

            await db.commit()
            logger.info("База данных инициализирована (%s)", self.db_path)

    async def upsert_user(
        self,
        user_id: int,
        username: Optional[str] = None,
        first_name: Optional[str] = None,
        last_name: Optional[str] = None,
        source: Optional[str] = None,
    ) -> bool:
        """Добавить нового пользователя или обновить существующего без затирания источника."""
        normalized_source = source.strip() if isinstance(source, str) else source
        if normalized_source == "":
            normalized_source = None

        try:
            async with self._connect() as db:
                if normalized_source is None:
                    await db.execute(
                        """
                        INSERT INTO users (
                            user_id, username, first_name, last_name, source, source_asked
                        )
                        VALUES (?, ?, ?, ?, 'organic', FALSE)
                        ON CONFLICT(user_id) DO UPDATE SET
                            username = excluded.username,
                            first_name = excluded.first_name,
                            last_name = excluded.last_name,
                            last_activity = CURRENT_TIMESTAMP
                        """,
                        (user_id, username, first_name, last_name),
                    )
                else:
                    initial_source_asked = normalized_source != "organic"
                    await db.execute(
                        """
                        INSERT INTO users (
                            user_id, username, first_name, last_name, source, source_asked
                        )
                        VALUES (?, ?, ?, ?, ?, ?)
                        ON CONFLICT(user_id) DO UPDATE SET
                            username = excluded.username,
                            first_name = excluded.first_name,
                            last_name = excluded.last_name,
                            source = excluded.source,
                            source_asked = TRUE,
                            last_activity = CURRENT_TIMESTAMP
                        """,
                        (
                            user_id,
                            username,
                            first_name,
                            last_name,
                            normalized_source,
                            initial_source_asked,
                        ),
                    )
                await db.commit()
                logger.info(
                    "Сохранен пользователь %s (source=%s)", user_id, normalized_source
                )
                return True
        except Exception:
            logger.exception("Ошибка при сохранении пользователя %s", user_id)
            return False

    async def add_user(
        self,
        user_id: int,
        username: Optional[str] = None,
        first_name: Optional[str] = None,
        last_name: Optional[str] = None,
        source: Optional[str] = None,
    ) -> bool:
        """Обратно совместимая обёртка над upsert_user."""
        return await self.upsert_user(
            user_id=user_id,
            username=username,
            first_name=first_name,
            last_name=last_name,
            source=source,
        )

    async def update_user_source(
        self, user_id: int, source: str, mark_asked: bool = True
    ) -> bool:
        """Обновить только источник пользователя (не затрагивая профиль)."""
        try:
            async with self._connect() as db:
                if mark_asked:
                    cursor = await db.execute(
                        """
                        UPDATE users
                        SET source = ?,
                            source_asked = TRUE,
                            last_activity = CURRENT_TIMESTAMP
                        WHERE user_id = ?
                        """,
                        (source, user_id),
                    )
                else:
                    cursor = await db.execute(
                        """
                        UPDATE users
                        SET source = ?,
                            last_activity = CURRENT_TIMESTAMP
                        WHERE user_id = ?
                        """,
                        (source, user_id),
                    )
                await db.commit()
                updated = cursor.rowcount > 0
                if updated:
                    logger.info("Обновлен источник пользователя %s: %s", user_id, source)
                return updated
        except Exception:
            logger.exception("Ошибка при обновлении источника пользователя %s", user_id)
            return False

    async def mark_source_asked(self, user_id: int) -> bool:
        """Отметить, что пользователю уже задавался вопрос об источнике."""
        try:
            async with self._connect() as db:
                cursor = await db.execute(
                    """
                    UPDATE users
                    SET source_asked = TRUE,
                        last_activity = CURRENT_TIMESTAMP
                    WHERE user_id = ?
                    """,
                    (user_id,),
                )
                await db.commit()
                return cursor.rowcount > 0
        except Exception:
            logger.exception("Ошибка при отметке source_asked для %s", user_id)
            return False

    async def update_subscription_status(
        self, user_id: int, is_subscribed: bool
    ) -> bool:
        """Обновить статус подписки пользователя."""
        try:
            async with self._connect() as db:
                cursor = await db.execute(
                    """
                    UPDATE users
                    SET is_subscribed = ?,
                        last_activity = CURRENT_TIMESTAMP
                    WHERE user_id = ?
                    """,
                    (is_subscribed, user_id),
                )
                await db.commit()
                logger.info(
                    "Обновлен статус подписки для %s: %s", user_id, is_subscribed
                )
                return cursor.rowcount > 0
        except Exception:
            logger.exception("Ошибка при обновлении подписки для %s", user_id)
            return False

    async def mark_collection_received(
        self, user_id: int, collection_key: str
    ) -> bool:
        """Отметить получение конкретного сборника пользователем."""
        try:
            async with self._connect() as db:
                cursor = await db.execute(
                    """
                    UPDATE users
                    SET pdf_received = TRUE,
                        pdf_received_at = CURRENT_TIMESTAMP,
                        last_activity = CURRENT_TIMESTAMP
                    WHERE user_id = ?
                    """,
                    (user_id,),
                )
                if cursor.rowcount == 0:
                    return False

                await db.execute(
                    """
                    INSERT INTO user_collections (user_id, collection_key, received_at)
                    VALUES (?, ?, CURRENT_TIMESTAMP)
                    ON CONFLICT(user_id, collection_key)
                    DO UPDATE SET received_at = CURRENT_TIMESTAMP
                    """,
                    (user_id, collection_key),
                )
                await db.commit()
                logger.info(
                    "Пользователь %s получил сборник %s", user_id, collection_key
                )
                return True
        except Exception:
            logger.exception(
                "Ошибка при отметке получения сборника %s для %s",
                collection_key,
                user_id,
            )
            return False

    async def mark_pdf_received(
        self, user_id: int, collection_key: str = "breakfast"
    ) -> bool:
        """Отметить, что пользователь получил PDF (делегирует в mark_collection_received)."""
        return await self.mark_collection_received(user_id, collection_key)

    async def get_user_collections(self, user_id: int) -> list[str]:
        """Получить список ключей сборников, полученных пользователем."""
        try:
            async with self._connect() as db:
                cursor = await db.execute(
                    """
                    SELECT collection_key
                    FROM user_collections
                    WHERE user_id = ?
                    ORDER BY received_at ASC, collection_key ASC
                    """,
                    (user_id,),
                )
                rows = await cursor.fetchall()
                return [row[0] for row in rows]
        except Exception:
            logger.exception("Ошибка при получении сборников пользователя %s", user_id)
            return []

    async def get_user(self, user_id: int) -> Optional[User]:
        """Получить информацию о пользователе вместе со списком его сборников."""
        try:
            async with self._connect() as db:
                cursor = await db.execute(
                    """
                    SELECT user_id, username, first_name, last_name, is_subscribed,
                           pdf_received, pdf_received_at, source, source_asked,
                           created_at, last_activity
                    FROM users
                    WHERE user_id = ?
                    """,
                    (user_id,),
                )
                row = await cursor.fetchone()
                if not row:
                    return None

                col_cursor = await db.execute(
                    """
                    SELECT collection_key
                    FROM user_collections
                    WHERE user_id = ?
                    ORDER BY received_at ASC, collection_key ASC
                    """,
                    (user_id,),
                )
                collections = [r[0] for r in await col_cursor.fetchall()]
                return _row_to_user(row, collections)
        except Exception:
            logger.exception("Ошибка при получении пользователя %s", user_id)
            return None

    async def get_all_users(self) -> list[User]:
        """Получить всех пользователей (без N+1 запросов для сборников)."""
        try:
            async with self._connect() as db:
                cursor = await db.execute(
                    """
                    SELECT user_id, username, first_name, last_name, is_subscribed,
                           pdf_received, pdf_received_at, source, source_asked,
                           created_at, last_activity
                    FROM users
                    ORDER BY created_at DESC
                    """
                )
                rows = await cursor.fetchall()
                if not rows:
                    return []

                col_cursor = await db.execute(
                    """
                    SELECT user_id, collection_key
                    FROM user_collections
                    ORDER BY received_at ASC, collection_key ASC
                    """
                )
                collections_by_user: dict[int, list[str]] = {}
                for uid, key in await col_cursor.fetchall():
                    collections_by_user.setdefault(uid, []).append(key)

                return [
                    _row_to_user(row, collections_by_user.get(row[0], []))
                    for row in rows
                ]
        except Exception:
            logger.exception("Ошибка при получении всех пользователей")
            return []

    async def get_users_by_source(self, source: str) -> list[User]:
        """Получить пользователей по источнику (без N+1 запросов для сборников)."""
        try:
            async with self._connect() as db:
                cursor = await db.execute(
                    """
                    SELECT user_id, username, first_name, last_name, is_subscribed,
                           pdf_received, pdf_received_at, source, source_asked,
                           created_at, last_activity
                    FROM users
                    WHERE source = ?
                    ORDER BY created_at DESC
                    """,
                    (source,),
                )
                rows = await cursor.fetchall()
                if not rows:
                    return []

                col_cursor = await db.execute(
                    """
                    SELECT uc.user_id, uc.collection_key
                    FROM user_collections uc
                    JOIN users u ON u.user_id = uc.user_id
                    WHERE u.source = ?
                    ORDER BY uc.received_at ASC, uc.collection_key ASC
                    """,
                    (source,),
                )
                collections_by_user: dict[int, list[str]] = {}
                for uid, key in await col_cursor.fetchall():
                    collections_by_user.setdefault(uid, []).append(key)

                return [
                    _row_to_user(row, collections_by_user.get(row[0], []))
                    for row in rows
                ]
        except Exception:
            logger.exception("Ошибка при получении пользователей по источнику %s", source)
            return []

    async def get_stats(self) -> UserStats:
        """Получить статистику пользователей, источников и выданных сборников."""
        try:
            async with self._connect() as db:
                cursor = await db.execute("SELECT COUNT(*) FROM users")
                total_users = (await cursor.fetchone())[0]

                cursor = await db.execute(
                    "SELECT COUNT(*) FROM users WHERE is_subscribed = TRUE"
                )
                subscribed_users = (await cursor.fetchone())[0]

                cursor = await db.execute(
                    "SELECT COUNT(*) FROM users WHERE pdf_received = TRUE"
                )
                pdf_received_users = (await cursor.fetchone())[0]

                cursor = await db.execute(
                    "SELECT source, COUNT(*) FROM users GROUP BY source"
                )
                users_by_source = {row[0]: row[1] for row in await cursor.fetchall()}

                cursor = await db.execute(
                    "SELECT collection_key, COUNT(*) FROM user_collections GROUP BY collection_key"
                )
                collections_by_key = {row[0]: row[1] for row in await cursor.fetchall()}

                return UserStats(
                    total_users=total_users,
                    subscribed_users=subscribed_users,
                    pdf_received_users=pdf_received_users,
                    users_by_source=users_by_source,
                    collections_by_key=collections_by_key,
                )
        except Exception:
            logger.exception("Ошибка при получении статистики")
            return UserStats(0, 0, 0, {}, {})