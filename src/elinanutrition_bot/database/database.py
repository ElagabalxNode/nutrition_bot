"""Database operations for user tracking."""

import aiosqlite
import os
from datetime import datetime
from typing import Optional, List, Dict, Any
from .models import User, UserStats


class Database:
    """Класс для работы с базой данных пользователей."""
    
    def __init__(self, db_path: str = "users.db"):
        self.db_path = db_path
    
    async def init_db(self):
        """Инициализация базы данных и создание таблиц."""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY,
                    username TEXT,
                    first_name TEXT,
                    last_name TEXT,
                    is_subscribed BOOLEAN DEFAULT FALSE,
                    pdf_received BOOLEAN DEFAULT FALSE,
                    pdf_received_at TEXT,
                    source TEXT DEFAULT 'organic',
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    last_activity TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)
            await db.commit()
            print("✅ База данных инициализирована")
    
    async def add_user(self, user_id: int, username: str = None, 
                      first_name: str = None, last_name: str = None, 
                      source: str = "organic") -> bool:
        """Добавить нового пользователя или обновить существующего."""
        try:
            async with aiosqlite.connect(self.db_path) as db:
                # Проверяем, существует ли пользователь
                cursor = await db.execute(
                    "SELECT user_id FROM users WHERE user_id = ?", (user_id,)
                )
                existing_user = await cursor.fetchone()
                
                if existing_user:
                    # Обновляем информацию о пользователе, включая источник
                    await db.execute("""
                        UPDATE users 
                        SET username = ?, first_name = ?, last_name = ?, 
                            source = ?, last_activity = CURRENT_TIMESTAMP
                        WHERE user_id = ?
                    """, (username, first_name, last_name, source, user_id))
                    print(f"📝 Обновлен пользователь {user_id} (источник: {source})")
                else:
                    # Добавляем нового пользователя
                    await db.execute("""
                        INSERT INTO users (user_id, username, first_name, last_name, source)
                        VALUES (?, ?, ?, ?, ?)
                    """, (user_id, username, first_name, last_name, source))
                    print(f"👤 Добавлен новый пользователь {user_id} (источник: {source})")
                
                await db.commit()
                return True
        except Exception as e:
            print(f"❌ Ошибка при добавлении пользователя: {e}")
            return False
    
    async def update_subscription_status(self, user_id: int, is_subscribed: bool) -> bool:
        """Обновить статус подписки пользователя."""
        try:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute("""
                    UPDATE users 
                    SET is_subscribed = ?, last_activity = CURRENT_TIMESTAMP
                    WHERE user_id = ?
                """, (is_subscribed, user_id))
                await db.commit()
                print(f"📊 Обновлен статус подписки для {user_id}: {is_subscribed}")
                return True
        except Exception as e:
            print(f"❌ Ошибка при обновлении подписки: {e}")
            return False
    
    async def mark_pdf_received(self, user_id: int) -> bool:
        """Отметить, что пользователь получил PDF."""
        try:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute("""
                    UPDATE users 
                    SET pdf_received = TRUE, pdf_received_at = CURRENT_TIMESTAMP,
                        last_activity = CURRENT_TIMESTAMP
                    WHERE user_id = ?
                """, (user_id,))
                await db.commit()
                print(f"📥 Пользователь {user_id} получил PDF")
                return True
        except Exception as e:
            print(f"❌ Ошибка при отметке получения PDF: {e}")
            return False
    
    async def get_user(self, user_id: int) -> Optional[User]:
        """Получить информацию о пользователе."""
        try:
            async with aiosqlite.connect(self.db_path) as db:
                cursor = await db.execute("""
                    SELECT user_id, username, first_name, last_name, is_subscribed,
                           pdf_received, pdf_received_at, source, created_at, last_activity
                    FROM users WHERE user_id = ?
                """, (user_id,))
                row = await cursor.fetchone()
                
                if row:
                    return User(
                        user_id=row[0],
                        username=row[1],
                        first_name=row[2],
                        last_name=row[3],
                        is_subscribed=bool(row[4]),
                        pdf_received=bool(row[5]),
                        pdf_received_at=datetime.fromisoformat(row[6]) if row[6] else None,
                        source=row[7],
                        created_at=datetime.fromisoformat(row[8]) if row[8] else None,
                        last_activity=datetime.fromisoformat(row[9]) if row[9] else None
                    )
                return None
        except Exception as e:
            print(f"❌ Ошибка при получении пользователя: {e}")
            return None
    
    async def get_all_users(self) -> List[User]:
        """Получить всех пользователей."""
        try:
            async with aiosqlite.connect(self.db_path) as db:
                cursor = await db.execute("""
                    SELECT user_id, username, first_name, last_name, is_subscribed,
                           pdf_received, pdf_received_at, source, created_at, last_activity
                    FROM users ORDER BY created_at DESC
                """)
                rows = await cursor.fetchall()
                
                users = []
                for row in rows:
                    users.append(User(
                        user_id=row[0],
                        username=row[1],
                        first_name=row[2],
                        last_name=row[3],
                        is_subscribed=bool(row[4]),
                        pdf_received=bool(row[5]),
                        pdf_received_at=datetime.fromisoformat(row[6]) if row[6] else None,
                        source=row[7],
                        created_at=datetime.fromisoformat(row[8]) if row[8] else None,
                        last_activity=datetime.fromisoformat(row[9]) if row[9] else None
                    ))
                return users
        except Exception as e:
            print(f"❌ Ошибка при получении всех пользователей: {e}")
            return []
    
    async def get_stats(self) -> UserStats:
        """Получить статистику пользователей."""
        try:
            async with aiosqlite.connect(self.db_path) as db:
                # Общее количество пользователей
                cursor = await db.execute("SELECT COUNT(*) FROM users")
                total_users = (await cursor.fetchone())[0]
                
                # Подписанные пользователи
                cursor = await db.execute("SELECT COUNT(*) FROM users WHERE is_subscribed = TRUE")
                subscribed_users = (await cursor.fetchone())[0]
                
                # Пользователи, получившие PDF
                cursor = await db.execute("SELECT COUNT(*) FROM users WHERE pdf_received = TRUE")
                pdf_received_users = (await cursor.fetchone())[0]
                
                # Пользователи по источникам
                cursor = await db.execute("""
                    SELECT source, COUNT(*) FROM users GROUP BY source
                """)
                source_rows = await cursor.fetchall()
                users_by_source = {row[0]: row[1] for row in source_rows}
                
                return UserStats(
                    total_users=total_users,
                    subscribed_users=subscribed_users,
                    pdf_received_users=pdf_received_users,
                    users_by_source=users_by_source
                )
        except Exception as e:
            print(f"❌ Ошибка при получении статистики: {e}")
            return UserStats(0, 0, 0, {})
    
    async def get_users_by_source(self, source: str) -> List[User]:
        """Получить пользователей по источнику."""
        try:
            async with aiosqlite.connect(self.db_path) as db:
                cursor = await db.execute("""
                    SELECT user_id, username, first_name, last_name, is_subscribed,
                           pdf_received, pdf_received_at, source, created_at, last_activity
                    FROM users WHERE source = ? ORDER BY created_at DESC
                """, (source,))
                rows = await cursor.fetchall()
                
                users = []
                for row in rows:
                    users.append(User(
                        user_id=row[0],
                        username=row[1],
                        first_name=row[2],
                        last_name=row[3],
                        is_subscribed=bool(row[4]),
                        pdf_received=bool(row[5]),
                        pdf_received_at=datetime.fromisoformat(row[6]) if row[6] else None,
                        source=row[7],
                        created_at=datetime.fromisoformat(row[8]) if row[8] else None,
                        last_activity=datetime.fromisoformat(row[9]) if row[9] else None
                    ))
                return users
        except Exception as e:
            print(f"❌ Ошибка при получении пользователей по источнику: {e}")
            return []