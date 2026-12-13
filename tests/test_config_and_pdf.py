"""Tests for settings, texts, keyboards, channel utils, PDF delivery/caching, assets & packaging."""

import ast
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
import yaml
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.types import FSInputFile

from elinanutrition_bot.bot import main as bot_main, run as bot_run
from elinanutrition_bot.config import settings, texts
from elinanutrition_bot.utils import channel, keyboards, pdf


# ---------------------------------------------------------------------------
# Security, Assets, Packaging & Docker audit tests
# ---------------------------------------------------------------------------


def test_env_example_has_no_leaked_secrets_and_documents_vars(repo_root: Path) -> None:
    content = (repo_root / ".env.example").read_text(encoding="utf-8")
    assert "7995614104" not in content
    assert "-1002631269180" not in content
    for required_var in (
        "TELEGRAM_BOT_TOKEN",
        "CHANNEL_ID",
        "CHANNEL_USERNAME",
        "ADMIN_IDS",
        "DB_PATH",
        "NEW_YEAR_PDF_PATH",
        "NEW_YEAR_PDF_URL",
        "NEW_YEAR_IMAGE_PATH",
        "BREAKFAST_PDF_PATH",
        "BREAKFAST_PDF_URL",
        "BREAKFAST_IMAGE_PATH",
    ):
        assert required_var in content


def test_admin_py_has_no_hardcoded_admin_ids(repo_root: Path) -> None:
    admin_src = (
        repo_root / "src" / "elinanutrition_bot" / "handlers" / "admin.py"
    ).read_text(encoding="utf-8")
    assert "1017596699" not in admin_src
    assert "ADMIN_IDS = [" not in admin_src


def test_assets_exist_and_legacy_root_images_removed(repo_root: Path) -> None:
    breakfast_cover = repo_root / "assets" / "breakfast_cover.png"
    new_year_cover = repo_root / "assets" / "new_year_cover.jpg"
    assert breakfast_cover.is_file() and breakfast_cover.stat().st_size > 0
    assert new_year_cover.is_file() and new_year_cover.stat().st_size > 0
    assert not (repo_root / "1.png").exists()
    assert not (repo_root / "28a5c3a2-1abe-44cf-84a9-b043ab9df8c8.png").exists()


def test_docker_and_packaging_files(repo_root: Path) -> None:
    # Entry points importable and callable
    assert callable(bot_run)
    assert callable(bot_main)

    # setup.py syntax & console_scripts entry point
    setup_src = (repo_root / "setup.py").read_text(encoding="utf-8")
    ast.parse(setup_src)
    assert "elinanutrition-bot=elinanutrition_bot.bot:run" in setup_src
    assert "Python :: 3.12" in setup_src

    # Dockerfile checks
    dockerfile = (repo_root / "Dockerfile").read_text(encoding="utf-8")
    assert "FROM python:3.12-slim" in dockerfile
    assert "USER botuser" in dockerfile
    assert 'CMD ["python", "main.py"]' in dockerfile

    # docker-compose.yml checks
    compose = yaml.safe_load((repo_root / "docker-compose.yml").read_text(encoding="utf-8"))
    bot_svc = compose["services"]["bot"]
    assert bot_svc["container_name"] == "elinanutrition-bot"
    assert bot_svc["restart"] == "unless-stopped"
    assert bot_svc["env_file"] == ".env"
    assert "DB_PATH=/app/data/users.db" in bot_svc["environment"]
    assert "./data:/app/data" in bot_svc["volumes"]
    assert "./files:/app/files:ro" in bot_svc["volumes"]
    assert bot_svc["logging"]["driver"] == "json-file"

    # .dockerignore & .gitignore checks
    dockerignore = (repo_root / ".dockerignore").read_text(encoding="utf-8")
    assert ".env" in dockerignore
    assert "tests/" in dockerignore
    gitignore = (repo_root / ".gitignore").read_text(encoding="utf-8")
    assert "data/" in gitignore
    assert "files/" in gitignore


# ---------------------------------------------------------------------------
# Settings & Texts tests
# ---------------------------------------------------------------------------


def test_resolve_path_and_parse_admin_ids() -> None:
    assert settings.resolve_path("") == ""
    assert settings.resolve_path("   ") == ""
    assert settings.resolve_path("/abs/file.pdf") == "/abs/file.pdf"
    assert settings.resolve_path("assets/new_year_cover.jpg") == str(
        settings.BASE_DIR / "assets/new_year_cover.jpg"
    )

    assert settings.parse_admin_ids("") == []
    assert settings.parse_admin_ids(" 111 , 222, , invalid, 111, -333 ") == [111, 222, -333]


def test_load_collections_env_and_legacy_fallback(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    ny_pdf = tmp_path / "ny.pdf"
    ny_pdf.write_bytes(b"%PDF-1.4")

    monkeypatch.setenv("NEW_YEAR_PDF_PATH", str(ny_pdf))
    monkeypatch.delenv("NEW_YEAR_PDF_URL", raising=False)
    monkeypatch.delenv("NEW_YEAR_IMAGE_PATH", raising=False)

    monkeypatch.delenv("BREAKFAST_PDF_PATH", raising=False)
    monkeypatch.delenv("BREAKFAST_PDF_URL", raising=False)
    monkeypatch.setenv("PDF_PATH", "")
    monkeypatch.setenv("PDF_URL", "https://example.com/legacy-breakfast.pdf")
    monkeypatch.delenv("BREAKFAST_IMAGE_PATH", raising=False)

    cols = settings.load_collections()
    assert set(cols.keys()) == {"new_year", "breakfast"}
    assert cols["new_year"].is_configured() is True
    assert cols["new_year"].image_path.endswith("assets/new_year_cover.jpg")

    # Legacy PDF_URL fallback for breakfast
    assert cols["breakfast"].pdf_url == "https://example.com/legacy-breakfast.pdf"
    assert cols["breakfast"].is_configured() is True
    assert cols["breakfast"].image_path.endswith("assets/breakfast_cover.png")

    # BREAKFAST_PDF_URL overrides legacy PDF_URL
    monkeypatch.setenv("BREAKFAST_PDF_URL", "https://example.com/new-breakfast.pdf")
    cols2 = settings.load_collections()
    assert cols2["breakfast"].pdf_url == "https://example.com/new-breakfast.pdf"

    # Unconfigured collection returns False
    unconf = settings.CollectionConfig(
        key="test",
        title="Test",
        button_text="Test",
        filename="t.pdf",
        caption="cap",
        pdf_path=str(tmp_path / "missing.pdf"),
        pdf_url="",
        image_path="",
    )
    assert unconf.is_configured() is False


def test_texts_exact_new_year_greeting_and_social_links() -> None:
    expected_greeting = (
        "Привет!\n\n"
        "Новый год - это про уют, близких рядом и вкусный стол. "
        "Как нутрициолог, я знаю, что праздничная еда может быть одновременно нарядной и полезной, "
        "без крайностей, запретов и тяжести после. Поэтому я собрала для вас сборник новогодних "
        "салатов без пресной «пп-шности», в балансе вкуса и пользы 👌🏼"
    )

    msg_unsub = texts.get_welcome_not_subscribed("https://t.me/test_chan")
    assert expected_greeting in msg_unsub
    assert '<a href="https://t.me/test_chan">Ложка смысла 🍋</a>' in msg_unsub
    assert "Для начала подпишись на мой телеграм канал" in msg_unsub
    assert "Нажми «Проверить подписку»" in msg_unsub
    assert "Получи PDF сборник по кнопке «Получить сборник» 💛" in msg_unsub

    msg_sub = texts.get_welcome_subscribed(None)
    assert expected_greeting in msg_sub
    assert "<b>Ложка смысла 🍋</b>" in msg_sub
    assert "Вижу, что ты уже в канале" in msg_sub

    for url in (
        "https://youtube.com/@elinanutrition",
        "https://www.instagram.com/elinanutrition",
        "https://www.tiktok.com/@elinanutrition",
    ):
        assert url in msg_unsub
        assert url in msg_sub

    assert "другой сборник" in texts.get_after_delivery_text(["breakfast"])
    assert "другие сборники" in texts.get_after_delivery_text(["new_year", "breakfast"])


# ---------------------------------------------------------------------------
# Keyboards & Channel utilities tests
# ---------------------------------------------------------------------------


def test_keyboards(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(keyboards, "CHANNEL_USERNAME", "@my_channel")
    assert keyboards.get_invite_url() == "https://t.me/my_channel"

    kb_join = keyboards.kb_join_and_check()
    assert len(kb_join.inline_keyboard) == 2
    assert kb_join.inline_keyboard[0][0].url == "https://t.me/my_channel"
    assert kb_join.inline_keyboard[1][0].callback_data == "check"

    monkeypatch.setattr(keyboards, "CHANNEL_USERNAME", "")
    assert keyboards.get_invite_url() is None
    kb_join_no_url = keyboards.kb_join_and_check()
    assert len(kb_join_no_url.inline_keyboard) == 1
    assert kb_join_no_url.inline_keyboard[0][0].callback_data == "check"

    kb_cols = keyboards.kb_collections(received={"new_year"})
    flat = [row[0] for row in kb_cols.inline_keyboard]
    assert [b.callback_data for b in flat] == ["pdf:new_year", "pdf:breakfast", "pdf:all"]
    assert flat[0].text.endswith(" ✓")
    assert not flat[1].text.endswith(" ✓")

    assert keyboards.kb_other_collection([]) is None
    kb_other = keyboards.kb_other_collection(["breakfast"])
    assert kb_other is not None
    assert kb_other.inline_keyboard[0][0].callback_data == "pdf:breakfast"

    kb_src = keyboards.kb_source_selection()
    src_callbacks = [row[0].callback_data for row in kb_src.inline_keyboard]
    assert src_callbacks == [
        "source:instagram",
        "source:youtube",
        "source:tiktok",
        "source:organic",
    ]


@pytest.mark.asyncio
async def test_channel_utils_id_and_username_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    bot = MagicMock()
    bot.id = 999
    bot.get_chat_member = AsyncMock()

    # Numeric CHANNEL_ID takes priority
    monkeypatch.setattr(channel, "CHANNEL_ID", -100123456)
    monkeypatch.setattr(channel, "CHANNEL_USERNAME", "chan_name")
    bot.get_chat_member.return_value = SimpleNamespace(status="member")
    assert await channel.is_member(bot, 42) is True
    bot.get_chat_member.assert_awaited_with(chat_id=-100123456, user_id=42)

    bot.get_chat_member.return_value = SimpleNamespace(status="left")
    assert await channel.is_member(bot, 42) is False

    # Fallback to @CHANNEL_USERNAME when CHANNEL_ID is None
    monkeypatch.setattr(channel, "CHANNEL_ID", None)
    monkeypatch.setattr(channel, "CHANNEL_USERNAME", "chan_name")
    bot.get_chat_member.return_value = SimpleNamespace(status="administrator")
    assert await channel.check_bot_permissions(bot) is True
    bot.get_chat_member.assert_awaited_with(chat_id="@chan_name", user_id=999)

    # Error handling
    bot.get_chat_member.side_effect = TelegramForbiddenError(method=MagicMock(), message="forbidden")
    assert await channel.is_member(bot, 42) is False
    assert await channel.check_bot_permissions(bot) is False

    # Neither configured
    monkeypatch.setattr(channel, "CHANNEL_ID", None)
    monkeypatch.setattr(channel, "CHANNEL_USERNAME", "")
    assert await channel.is_member(bot, 42) is True
    assert await channel.check_bot_permissions(bot) is False


# ---------------------------------------------------------------------------
# PDF delivery & file_id caching tests
# ---------------------------------------------------------------------------


def _make_mock_message() -> MagicMock:
    msg = MagicMock()
    msg.answer = AsyncMock()
    msg.answer_photo = AsyncMock(
        return_value=SimpleNamespace(photo=[SimpleNamespace(file_id="photo_fid_1")])
    )
    msg.answer_document = AsyncMock(
        return_value=SimpleNamespace(document=SimpleNamespace(file_id="doc_fid_1"))
    )
    return msg


@pytest.mark.asyncio
async def test_send_collection_local_pdf_caching_mtime_and_stale_recovery(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    pdf._FILE_ID_CACHE.clear()
    pdf_file = tmp_path / "salads.pdf"
    img_file = tmp_path / "cover.jpg"
    pdf_file.write_bytes(b"%PDF-1.4 content")
    img_file.write_bytes(b"\xff\xd8\xff\xe0img")

    col = settings.CollectionConfig(
        key="new_year",
        title="Новогодние салаты",
        button_text="🥗 Новогодние салаты",
        filename="Сборник_новогодних_салатов.pdf",
        caption="Вот твой сборник 🎄",
        pdf_path=str(pdf_file),
        pdf_url="",
        image_path=str(img_file),
    )
    monkeypatch.setattr(pdf, "get_collection", lambda key: col if key == "new_year" else None)

    # 1. First send uploads via FSInputFile and caches file_ids
    msg1 = _make_mock_message()
    assert await pdf.send_collection(msg1, "new_year") is True
    assert isinstance(msg1.answer_photo.call_args.args[0], FSInputFile)
    assert isinstance(msg1.answer_document.call_args.args[0], FSInputFile)
    assert msg1.answer_document.call_args.args[0].filename == "Сборник_новогодних_салатов.pdf"
    assert len(pdf._FILE_ID_CACHE) == 2

    # 2. Second send reuses cached file_id strings
    msg2 = _make_mock_message()
    assert await pdf.send_collection(msg2, "new_year") is True
    assert msg2.answer_photo.call_args.args[0] == "photo_fid_1"
    assert msg2.answer_document.call_args.args[0] == "doc_fid_1"

    # 3. Stale cached file_id raises TelegramBadRequest -> evicts & re-uploads via FSInputFile
    msg3 = _make_mock_message()
    bad_req = TelegramBadRequest(method=MagicMock(), message="wrong file identifier")
    msg3.answer_photo = AsyncMock(
        side_effect=[
            bad_req,
            SimpleNamespace(photo=[SimpleNamespace(file_id="photo_fid_2")]),
        ]
    )
    msg3.answer_document = AsyncMock(
        side_effect=[
            bad_req,
            SimpleNamespace(document=SimpleNamespace(file_id="doc_fid_2")),
        ]
    )
    assert await pdf.send_collection(msg3, "new_year") is True
    assert msg3.answer_photo.await_count == 2
    assert isinstance(msg3.answer_photo.call_args_list[1].args[0], FSInputFile)
    assert msg3.answer_document.await_count == 2
    assert isinstance(msg3.answer_document.call_args_list[1].args[0], FSInputFile)

    # Verify new file_ids are cached
    msg4 = _make_mock_message()
    assert await pdf.send_collection(msg4, "new_year") is True
    assert msg4.answer_photo.call_args.args[0] == "photo_fid_2"
    assert msg4.answer_document.call_args.args[0] == "doc_fid_2"

    # 4. File mtime change invalidates cache automatically
    stat = os.stat(pdf_file)
    os.utime(pdf_file, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))
    msg5 = _make_mock_message()
    assert await pdf.send_collection(msg5, "new_year") is True
    assert isinstance(msg5.answer_document.call_args.args[0], FSInputFile)


@pytest.mark.asyncio
async def test_send_collection_fallbacks_and_errors(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    pdf._FILE_ID_CACHE.clear()
    pdf_file = tmp_path / "b.pdf"
    img_file = tmp_path / "b.png"
    pdf_file.write_bytes(b"%PDF-1.4")
    img_file.write_bytes(b"\x89PNG")

    # Local PDF with missing image -> sends document with caption, no photo
    col_no_img = settings.CollectionConfig(
        key="breakfast",
        title="Сборник завтраков",
        button_text="🥞 Сборник завтраков",
        filename="Сборник_завтраков.pdf",
        caption="Завтраки 🥞",
        pdf_path=str(pdf_file),
        pdf_url="",
        image_path=str(tmp_path / "nonexistent.png"),
    )
    monkeypatch.setattr(pdf, "get_collection", lambda k: col_no_img if k == "breakfast" else None)
    msg = _make_mock_message()
    assert await pdf.send_pdf(msg) is True
    msg.answer_photo.assert_not_awaited()
    assert msg.answer_document.call_args.kwargs["caption"] == "Завтраки 🥞"

    # Missing local PDF + pdf_url + image -> photo with HTML-escaped download link
    col_url_img = settings.CollectionConfig(
        key="breakfast",
        title="Сборник <завтраков>",
        button_text="🥞",
        filename="b.pdf",
        caption="Капшн",
        pdf_path=str(tmp_path / "missing.pdf"),
        pdf_url='https://example.com/dl?a=1&b="2"',
        image_path=str(img_file),
    )
    monkeypatch.setattr(pdf, "get_collection", lambda k: col_url_img)
    msg_url_img = _make_mock_message()
    assert await pdf.send_collection(msg_url_img, "breakfast") is True
    caption_sent = msg_url_img.answer_photo.call_args.kwargs["caption"]
    assert 'href="https://example.com/dl?a=1&amp;b=&quot;2&quot;"' in caption_sent
    assert "сборник &lt;завтраков&gt;" in caption_sent

    # Missing local PDF + pdf_url + missing image -> plain HTML message
    col_url_only = settings.CollectionConfig(
        key="breakfast",
        title="Сборник завтраков",
        button_text="🥞",
        filename="b.pdf",
        caption="Капшн",
        pdf_path="",
        pdf_url="https://example.com/b.pdf",
        image_path=str(tmp_path / "missing.png"),
    )
    monkeypatch.setattr(pdf, "get_collection", lambda k: col_url_only)
    msg_url_only = _make_mock_message()
    assert await pdf.send_collection(msg_url_only, "breakfast") is True
    msg_url_only.answer.assert_awaited_once()
    assert "https://example.com/b.pdf" in msg_url_only.answer.call_args.args[0]

    # Neither file nor URL -> sends unavailable message and returns False
    col_unavail = settings.CollectionConfig(
        key="breakfast",
        title="Сборник <тест>",
        button_text="🥞",
        filename="b.pdf",
        caption="Капшн",
        pdf_path=str(tmp_path / "missing.pdf"),
        pdf_url="",
        image_path="",
    )
    monkeypatch.setattr(pdf, "get_collection", lambda k: col_unavail)
    msg_unavail = _make_mock_message()
    assert await pdf.send_collection(msg_unavail, "breakfast") is False
    assert "Сборник &lt;тест&gt;" in msg_unavail.answer.call_args.args[0]

    # Unknown collection key -> returns False
    monkeypatch.setattr(pdf, "get_collection", lambda k: None)
    assert await pdf.send_collection(_make_mock_message(), "does_not_exist") is False

    # Unexpected runtime exception during send -> returns False
    monkeypatch.setattr(pdf, "get_collection", lambda k: col_url_only)
    msg_err = _make_mock_message()
    msg_err.answer.side_effect = RuntimeError("network down")
    assert await pdf.send_collection(msg_err, "breakfast") is False
