"""Tests for SQLite Database operations, soft migration, and per-collection tracking."""

from pathlib import Path

import aiosqlite
import pytest

from elinanutrition_bot.database.database import Database


@pytest.mark.asyncio
async def test_init_db_creates_parent_dir_and_schema(tmp_path: Path) -> None:
    db_path = tmp_path / "nested" / "dir" / "users.db"
    db = Database(str(db_path))
    await db.init_db()

    assert db_path.exists()

    async with aiosqlite.connect(str(db_path)) as conn:
        cur = await conn.execute("PRAGMA journal_mode")
        journal_mode = (await cur.fetchone())[0]
        assert journal_mode.lower() == "wal"

        cur = await conn.execute("PRAGMA table_info(users)")
        user_cols = {row[1] for row in await cur.fetchall()}
        assert {
            "user_id",
            "username",
            "first_name",
            "last_name",
            "is_subscribed",
            "pdf_received",
            "pdf_received_at",
            "source",
            "source_asked",
            "created_at",
            "last_activity",
        }.issubset(user_cols)

        cur = await conn.execute("PRAGMA table_info(user_collections)")
        col_cols = {row[1] for row in await cur.fetchall()}
        assert col_cols == {"user_id", "collection_key", "received_at"}


@pytest.mark.asyncio
async def test_legacy_db_soft_migration_and_idempotent_backfill(tmp_path: Path) -> None:
    """Legacy users.db without source_asked and user_collections migrates cleanly."""
    db_path = tmp_path / "legacy_users.db"

    async with aiosqlite.connect(str(db_path)) as conn:
        await conn.execute(
            """
            CREATE TABLE users (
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
            """
        )
        await conn.execute(
            """
            INSERT INTO users (
                user_id, username, first_name, last_name, is_subscribed,
                pdf_received, pdf_received_at, source, created_at, last_activity
            ) VALUES
            (1, 'alice', 'Alice', 'A', 1, 1, '2025-01-10 12:00:00', 'instagram', '2025-01-10 11:00:00', '2025-01-10 12:00:00'),
            (2, 'bob', 'Bob', 'B', 1, 1, NULL, 'organic', '2025-01-11 09:00:00', '2025-01-11 10:00:00'),
            (3, 'carol', 'Carol', 'C', 0, 0, NULL, 'youtube', '2025-01-12 08:00:00', '2025-01-12 08:00:00')
            """
        )
        await conn.commit()

    db = Database(str(db_path))
    await db.init_db()

    alice = await db.get_user(1)
    bob = await db.get_user(2)
    carol = await db.get_user(3)

    assert alice is not None
    assert alice.collections == ["breakfast"]
    assert alice.source == "instagram"
    assert alice.source_asked is False
    assert alice.pdf_received is True

    assert bob is not None
    assert bob.collections == ["breakfast"]
    assert bob.source == "organic"
    assert bob.source_asked is False

    assert carol is not None
    assert carol.collections == []
    assert carol.pdf_received is False

    # Now Carol receives only new_year; re-running init_db must NOT backfill breakfast for Carol
    assert await db.mark_collection_received(3, "new_year") is True
    await db.init_db()

    carol_after = await db.get_user(3)
    assert carol_after is not None
    assert carol_after.collections == ["new_year"]
    assert await db.get_user_collections(1) == ["breakfast"]
    assert await db.get_user_collections(2) == ["breakfast"]


@pytest.mark.asyncio
async def test_upsert_user_source_preservation_and_updates(db: Database) -> None:
    # New user without source -> organic, source_asked=False
    assert await db.upsert_user(10, "u10", "First", "Last", source=None) is True
    u10 = await db.get_user(10)
    assert u10 is not None
    assert u10.source == "organic"
    assert u10.source_asked is False

    # New user with deep-link source -> source saved, source_asked=True
    assert await db.upsert_user(20, "u20", "Ann", "Lee", source="instagram") is True
    u20 = await db.get_user(20)
    assert u20 is not None
    assert u20.source == "instagram"
    assert u20.source_asked is True

    # Existing non-organic user revisited with source=None -> source MUST be preserved!
    assert await db.upsert_user(20, "u20_new", "Anna", "Lee2", source=None) is True
    u20_again = await db.get_user(20)
    assert u20_again is not None
    assert u20_again.username == "u20_new"
    assert u20_again.first_name == "Anna"
    assert u20_again.last_name == "Lee2"
    assert u20_again.source == "instagram"
    assert u20_again.source_asked is True

    # Backward-compatible add_user with source=None also preserves source
    assert await db.add_user(20, "u20_add", "Anna", "Lee2") is True
    u20_after_add = await db.get_user(20)
    assert u20_after_add is not None
    assert u20_after_add.source == "instagram"
    assert u20_after_add.username == "u20_add"

    # Existing organic user arriving via deep-link -> source updated and source_asked=True
    assert await db.upsert_user(10, "u10", "First", "Last", source="tiktok") is True
    u10_updated = await db.get_user(10)
    assert u10_updated is not None
    assert u10_updated.source == "tiktok"
    assert u10_updated.source_asked is True

    # New user explicitly passing source="organic" -> source_asked=False
    assert await db.upsert_user(30, "u30", "Org", None, source="organic") is True
    u30 = await db.get_user(30)
    assert u30 is not None
    assert u30.source == "organic"
    assert u30.source_asked is False


@pytest.mark.asyncio
async def test_update_user_source_preserves_profile_fields(db: Database) -> None:
    await db.upsert_user(100, "ivan_dev", "Ivan", "Petrov", source=None)

    assert await db.update_user_source(100, "youtube", mark_asked=False) is True
    user = await db.get_user(100)
    assert user is not None
    assert user.username == "ivan_dev"
    assert user.first_name == "Ivan"
    assert user.last_name == "Petrov"
    assert user.source == "youtube"
    assert user.source_asked is False

    assert await db.update_user_source(100, "instagram", mark_asked=True) is True
    user = await db.get_user(100)
    assert user is not None
    assert user.username == "ivan_dev"
    assert user.first_name == "Ivan"
    assert user.last_name == "Petrov"
    assert user.source == "instagram"
    assert user.source_asked is True

    # Nonexistent user returns False
    assert await db.update_user_source(999999, "tiktok") is False


@pytest.mark.asyncio
async def test_collections_subscription_and_stats(db: Database) -> None:
    await db.upsert_user(1, "u1", "One", None, source="instagram")
    await db.upsert_user(2, "u2", "Two", None, source="youtube")
    await db.upsert_user(3, "u3", "Three", None, source=None)

    assert await db.update_subscription_status(1, True) is True
    assert await db.update_subscription_status(2, True) is True
    assert await db.update_subscription_status(3, False) is True
    assert await db.update_subscription_status(999, True) is False

    assert await db.mark_source_asked(3) is True
    assert await db.mark_source_asked(999) is False
    u3 = await db.get_user(3)
    assert u3 is not None and u3.source_asked is True

    # Nonexistent user fails cleanly without FK crash
    assert await db.mark_collection_received(999, "new_year") is False

    # User 1 gets both collections (and duplicate receipt is idempotent)
    assert await db.mark_collection_received(1, "new_year") is True
    assert await db.mark_collection_received(1, "new_year") is True
    assert await db.mark_pdf_received(1) is True  # defaults to breakfast

    # User 2 gets only new_year
    assert await db.mark_collection_received(2, "new_year") is True

    u1_cols = set(await db.get_user_collections(1))
    assert u1_cols == {"new_year", "breakfast"}

    u1 = await db.get_user(1)
    assert u1 is not None
    assert u1.pdf_received is True
    assert u1.pdf_received_at is not None
    assert set(u1.collections) == {"new_year", "breakfast"}

    all_users = await db.get_all_users()
    assert len(all_users) == 3
    by_id = {u.user_id: u for u in all_users}
    assert set(by_id[1].collections) == {"new_year", "breakfast"}
    assert by_id[2].collections == ["new_year"]
    assert by_id[3].collections == []

    ig_users = await db.get_users_by_source("instagram")
    assert [u.user_id for u in ig_users] == [1]
    assert set(ig_users[0].collections) == {"new_year", "breakfast"}

    stats = await db.get_stats()
    assert stats.total_users == 3
    assert stats.subscribed_users == 2
    assert stats.pdf_received_users == 2
    assert stats.users_by_source == {"instagram": 1, "youtube": 1, "organic": 1}
    assert stats.collections_by_key == {"new_year": 2, "breakfast": 1}
