"""Telegram-бот «Quakesim Games» — современный справочник компьютерных игр и рейтингов (ЛР № 4)."""

import html
import logging
import os
from typing import Any

from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InputMediaPhoto,
    KeyboardButton,
    ReplyKeyboardMarkup,
    Update,
)
from telegram.constants import ParseMode
from telegram.error import TelegramError
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from api_client import GameAPIError, GamesAPIClient
from config import (
    BOT_TOKEN,
    DEFAULT_USER_SETTINGS,
    FALLBACK_COVER_PATH,
    GENRES,
    MIN_RATINGS,
    PLATFORMS,
    WELCOME_BANNER_PATH,
)
from storage import StorageError, UserStorage

logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

api_client = GamesAPIClient()
storage = UserStorage()

# Компактная нижняя панель быстрого доступа
BTN_HOME = "🏠 Главная"
BTN_TOP = "🏆 Топ игр"
BTN_ONLINE = "🌐 Онлайн"
BTN_SETTINGS = "⚙️ Фильтры"

PAGE_SIZE = 5


def esc(value: Any) -> str:
    """Безопасно экранировать HTML-символы из внешних API."""
    return html.escape(str(value or ""))


def rating_bar(score_100: int | float) -> str:
    """Построить визуальную шкалу рейтинга из 10 сегментов."""
    val = max(0, min(100, int(round(score_100))))
    filled = round(val / 10)
    block = "🟩" if val >= 80 else ("🟨" if val >= 65 else "🟥")
    return block * filled + "⬜" * (10 - filled)


def bottom_keyboard() -> ReplyKeyboardMarkup:
    """Компактная нижняя клавиатура для мгновенного возврата в основные разделы."""
    return ReplyKeyboardMarkup(
        [
            [KeyboardButton(BTN_HOME), KeyboardButton(BTN_TOP)],
            [KeyboardButton(BTN_ONLINE), KeyboardButton(BTN_SETTINGS)],
        ],
        resize_keyboard=True,
        input_field_placeholder="Напишите название игры для поиска...",
    )


def build_home_caption(first_name: str, cfg: dict[str, Any]) -> str:
    """Сформировать современную приветственную карточку главного экрана."""
    genre = esc(cfg.get("genre", "Все"))
    platform = esc(PLATFORMS.get(cfg.get("platform", "all"), "Все платформы"))
    min_r = cfg.get("min_rating", 0)
    fav_count = len(cfg.get("favorites", []))
    catalog_count = len(api_client.custom_games)

    return (
        f"🎮 <b>QUAKESIM GAMES</b>  ·  <i>Игровой хаб</i>\n\n"
        f"Привет, <b>{esc(first_name)}</b>! Напиши название любой игры прямо в чат — "
        f"я найду обложку, оценки, описание и ссылку.\n\n"
        f"<blockquote>"
        f"<b>Активные фильтры:</b>\n"
        f"• Жанр: <code>{genre}</code>\n"
        f"• Платформа: <code>{platform}</code>\n"
        f"• Рейтинг: <code>{min_r}+</code>  ·  Избранное: <code>{fav_count}</code>\n"
        f"• Источники: Steam API · FreeToGame · База ({catalog_count})"
        f"</blockquote>\n"
        f"<i>Выбери раздел ниже или просто отправь название игры:</i>"
    )


def build_home_keyboard(cfg: dict[str, Any]) -> InlineKeyboardMarkup:
    """Современное двухколоночное Inline-меню главного экрана."""
    fav_count = len(cfg.get("favorites", []))
    fav_label = f"⭐ Избранное ({fav_count})" if fav_count else "⭐ Избранное"
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🔍 Поиск игры", callback_data="nav:search"),
            InlineKeyboardButton("🏆 Топ рейтинга", callback_data="top:0"),
        ],
        [
            InlineKeyboardButton("🌐 Онлайн-игры", callback_data="online:0"),
            InlineKeyboardButton("🎲 Мне повезёт", callback_data="nav:random"),
        ],
        [
            InlineKeyboardButton(fav_label, callback_data="nav:favorites"),
            InlineKeyboardButton("⚙️ Фильтры", callback_data="nav:settings"),
        ],
        [InlineKeyboardButton("ℹ️ О боте и командах", callback_data="nav:about")],
    ])


def build_game_caption(game: dict[str, Any]) -> str:
    """Сформировать стильную карточку игры с визуальной шкалой и сворачиваемым описанием."""
    title = esc(game.get("title", "Без названия"))
    source = esc(game.get("source", "Quakesim Games"))
    genre = esc(game.get("genre", "Не указан"))
    dev = esc(game.get("developer", "Не указан"))
    year = esc(game.get("release_year", "—"))
    platforms = esc(", ".join(game.get("platforms", ["PC"])))
    mode = "Онлайн / Мультиплеер" if game.get("is_online") else "Одиночная кампания"
    price = esc(game.get("price", "Уточняется"))
    playtime = esc(game.get("playtime", "—"))
    desc = esc(game.get("description", "Описание отсутствует."))
    tags = [esc(t) for t in game.get("tags", [])[:4] if t]

    meta = game.get("metacritic")
    user_s = game.get("user_score")

    rating_lines: list[str] = []
    if meta is not None:
        rating_lines.append(f"{rating_bar(meta)}  <b>{meta}/100</b>  <i>Metacritic</i>")
    if user_s is not None:
        rating_lines.append(f"★ <b>{user_s}/10</b>  <i>Оценка игроков</i>")
    rating_block = "\n".join(rating_lines) if rating_lines else "<i>Оценки ещё формируются</i>"

    tags_line = "  ".join(f"<code>#{t.replace(' ', '_')}</code>" for t in tags) if tags else ""

    caption = (
        f"🎮 <b>{title}</b>   <code>{source}</code>\n\n"
        f"{rating_block}\n\n"
        f"<blockquote>"
        f"<b>Жанр:</b> {genre}\n"
        f"<b>Студия:</b> {dev} ({year})\n"
        f"<b>Платформы:</b> {platforms}\n"
        f"<b>Режим:</b> {mode}\n"
        f"<b>Цена:</b> {price}  ·  <b>Время:</b> {playtime}"
        f"</blockquote>\n\n"
        f"<blockquote expandable>"
        f"<b>Об игре:</b>\n{desc}"
        f"{(chr(10) + chr(10) + tags_line) if tags_line else ''}"
        f"</blockquote>"
    )
    # Лимит подписи к фото в Telegram Bot API — 1024 символа
    if len(caption) > 1000:
        caption = caption[:980].rstrip() + "...</blockquote>"
    return caption


def build_game_keyboard(
    game: dict[str, Any],
    is_fav: bool,
    extra_matches: list[dict[str, Any]] | None = None,
    back_cb: str = "nav:home",
) -> InlineKeyboardMarkup:
    """Построить Inline-кнопки управления под карточкой игры."""
    gid = str(game.get("id", ""))[:48]
    fav_label = "✅ В избранном" if is_fav else "⭐ В избранное"

    rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(fav_label, callback_data=f"fav:{gid}"),
            InlineKeyboardButton("🎲 Случайная", callback_data="nav:random"),
        ]
    ]

    url = game.get("url")
    if url:
        rows.append([InlineKeyboardButton("🔗 Открыть страницу игры", url=str(url))])

    # Если при поиске нашлись другие игры — выводим их аккуратными кликабельными кнопками
    if extra_matches:
        for alt in extra_matches[:3]:
            alt_id = str(alt.get("id", ""))[:48]
            alt_title = str(alt.get("title", "Игра"))[:34]
            rows.append([InlineKeyboardButton(f"🔎 {alt_title}", callback_data=f"game:{alt_id}")])

    rows.append([InlineKeyboardButton("🏠 Главное меню", callback_data=back_cb)])
    return InlineKeyboardMarkup(rows)


def build_settings_caption(cfg: dict[str, Any]) -> str:
    """Текст экрана персональных настроек."""
    genre = esc(cfg.get("genre", "Все"))
    platform = esc(PLATFORMS.get(cfg.get("platform", "all"), "Все платформы"))
    min_r = cfg.get("min_rating", 0)
    return (
        "⚙️ <b>ПЕРСОНАЛЬНЫЕ ФИЛЬТРЫ</b>\n\n"
        "<blockquote>"
        f"📂 <b>Жанр:</b> <code>{genre}</code>\n"
        f"🖥 <b>Платформа (онлайн):</b> <code>{platform}</code>\n"
        f"⭐ <b>Мин. рейтинг:</b> <code>{min_r}+</code>\n"
        f"💾 <b>Сохранение:</b> автоматическое (JSON)"
        "</blockquote>\n\n"
        "<i>Нажимай на кнопки ниже, чтобы переключить нужный фильтр:</i>"
    )


def build_settings_keyboard(cfg: dict[str, Any]) -> InlineKeyboardMarkup:
    """Inline-клавиатура настроек фильтрации."""
    genre = cfg.get("genre", "Все")
    platform = PLATFORMS.get(cfg.get("platform", "all"), "Все платформы")
    min_r = cfg.get("min_rating", 0)
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(f"📂 Жанр: {genre}", callback_data="cfg:genre")],
        [InlineKeyboardButton(f"🖥 Платформа: {platform}", callback_data="cfg:platform")],
        [InlineKeyboardButton(f"⭐ Мин. рейтинг: {min_r}+", callback_data="cfg:rating")],
        [
            InlineKeyboardButton("♻️ Сбросить", callback_data="cfg:reset"),
            InlineKeyboardButton("🔄 Обновить базу", callback_data="cfg:reload"),
        ],
        [InlineKeyboardButton("🏠 Главное меню", callback_data="nav:home")],
    ])


async def send_photo_safe(
    message,
    photo_source: str,
    caption: str,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> None:
    """Отправить фото по URL или локальному пути с надёжным резервным вариантом."""
    try:
        if photo_source and photo_source.startswith(("http://", "https://")):
            await message.reply_photo(
                photo=photo_source,
                caption=caption,
                parse_mode=ParseMode.HTML,
                reply_markup=reply_markup,
            )
            return
        if photo_source and os.path.exists(photo_source):
            with open(photo_source, "rb") as img_file:
                await message.reply_photo(
                    photo=img_file,
                    caption=caption,
                    parse_mode=ParseMode.HTML,
                    reply_markup=reply_markup,
                )
            return
    except TelegramError as exc:
        logger.warning("Не удалось отправить фото (%s), пробую резервную обложку: %s", photo_source, exc)

    # Резерв №1 — локальная стильная обложка
    if os.path.exists(FALLBACK_COVER_PATH):
        try:
            with open(FALLBACK_COVER_PATH, "rb") as img_file:
                await message.reply_photo(
                    photo=img_file,
                    caption=caption,
                    parse_mode=ParseMode.HTML,
                    reply_markup=reply_markup,
                )
            return
        except TelegramError as exc:
            logger.warning("Резервная обложка не отправилась: %s", exc)

    # Резерв №2 — текстовая карточка
    await message.reply_text(
        caption,
        parse_mode=ParseMode.HTML,
        reply_markup=reply_markup,
    )


async def edit_to_photo_screen(
    query,
    photo_source: str,
    caption: str,
    reply_markup: InlineKeyboardMarkup,
) -> None:
    """Плавно обновить текущее сообщение на новый экран с обложкой (без спама в чате)."""
    try:
        if photo_source and photo_source.startswith(("http://", "https://")):
            media = InputMediaPhoto(media=photo_source, caption=caption, parse_mode=ParseMode.HTML)
            await query.edit_message_media(media=media, reply_markup=reply_markup)
            return
        if photo_source and os.path.exists(photo_source):
            with open(photo_source, "rb") as img_file:
                media = InputMediaPhoto(media=img_file, caption=caption, parse_mode=ParseMode.HTML)
                await query.edit_message_media(media=media, reply_markup=reply_markup)
            return
    except TelegramError as exc:
        if "not modified" in str(exc).lower():
            return
        logger.warning("Не удалось обновить media (%s), пробую fallback: %s", photo_source, exc)

    # Если внешняя картинка не прогрузилась — ставим локальный fallback_cover.png
    if os.path.exists(FALLBACK_COVER_PATH):
        try:
            with open(FALLBACK_COVER_PATH, "rb") as img_file:
                media = InputMediaPhoto(media=img_file, caption=caption, parse_mode=ParseMode.HTML)
                await query.edit_message_media(media=media, reply_markup=reply_markup)
            return
        except TelegramError:
            pass

    # Последний резерв — отправить новым сообщением
    await send_photo_safe(query.message, photo_source, caption, reply_markup)


# ==================== КОМАНДЫ ====================

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработчик команды /start — открывает визуальный дашборд с баннером."""
    if not update.effective_user or not update.message:
        return
    cfg = storage.get_user(update.effective_user.id)
    # Сначала мягко привязываем компактную нижнюю панель
    await update.message.reply_text("✨", reply_markup=bottom_keyboard())
    await send_photo_safe(
        update.message,
        WELCOME_BANNER_PATH,
        build_home_caption(update.effective_user.first_name, cfg),
        build_home_keyboard(cfg),
    )


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработчик команды /help."""
    if not update.message:
        return
    text = (
        "📖 <b>QUAKESIM GAMES — Справка</b>\n\n"
        "<blockquote>"
        "<code>/start</code> — главное меню с баннером\n"
        "<code>/search название</code> — поиск в Steam API и локальной базе\n"
        "<code>/top</code> — рейтинг лучших игр по фильтрам\n"
        "<code>/online</code> — популярные бесплатные онлайн-игры\n"
        "<code>/random</code> — случайная рекомендация\n"
        "<code>/favorites</code> — твои сохранённые игры\n"
        "<code>/settings</code> — настройка жанра, платформы и рейтинга"
        "</blockquote>\n\n"
        "<i>Совет: можешь просто написать название игры в чат без команд.</i>"
    )
    await update.message.reply_text(text, parse_mode=ParseMode.HTML)


async def perform_search(update: Update, query_text: str) -> None:
    """Найти игру и отправить красивую фото-карточку с кнопками совпадений."""
    if not update.effective_user or not update.message:
        return
    cfg = storage.get_user(update.effective_user.id)
    favs = set(cfg.get("favorites", []))

    status_msg = await update.message.reply_text(f"🔎 Ищу <b>{esc(query_text)}</b>...", parse_mode=ParseMode.HTML)
    try:
        games = api_client.search_game(query_text)
    except ValueError as exc:
        await status_msg.edit_text(f"⚠️ {esc(exc)}")
        return
    except GameAPIError as exc:
        logger.warning("API error: %s", exc)
        await status_msg.edit_text("⚠️ Игровой API временно не отвечает. Попробуй через пару секунд.")
        return

    if not games:
        await status_msg.edit_text(
            f"😕 По запросу «<b>{esc(query_text)}</b>» ничего не найдено.\n"
            "<i>Попробуй ввести название на английском или короче.</i>",
            parse_mode=ParseMode.HTML,
        )
        return

    try:
        await status_msg.delete()
    except TelegramError:
        pass

    first = games[0]
    is_fav = first["title"] in favs
    await send_photo_safe(
        update.message,
        first.get("image_url", ""),
        build_game_caption(first),
        build_game_keyboard(first, is_fav, extra_matches=games[1:]),
    )


async def cmd_search(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработчик команды /search <название>."""
    if not update.message:
        return
    query_text = " ".join(context.args).strip() if context.args else ""
    if not query_text:
        await update.message.reply_text(
            "🔎 Напиши название игры в чат или используй:\n<code>/search Cyberpunk 2077</code>",
            parse_mode=ParseMode.HTML,
        )
        return
    await perform_search(update, query_text)


def build_paged_list_screen(
    title_header: str,
    subtitle: str,
    games: list[dict[str, Any]],
    page: int,
    prefix: str,
    show_scores: bool = True,
) -> tuple[str, InlineKeyboardMarkup]:
    """Построить аккуратный постраничный экран списка игр с кликабельными кнопками."""
    total_pages = max(1, (len(games) + PAGE_SIZE - 1) // PAGE_SIZE)
    page = max(0, min(page, total_pages - 1))
    chunk = games[page * PAGE_SIZE : (page + 1) * PAGE_SIZE]

    medals = ["🥇", "🥈", "🥉"]
    lines: list[str] = []
    buttons: list[list[InlineKeyboardButton]] = []

    for offset, g in enumerate(chunk):
        rank = page * PAGE_SIZE + offset + 1
        badge = medals[rank - 1] if (show_scores and rank <= 3) else f"<b>{rank}.</b>"
        name = esc(g["title"])
        genre = esc(g.get("genre", "—"))
        if show_scores:
            meta = g.get("metacritic", "—")
            user_s = g.get("user_score", "—")
            lines.append(f"{badge} <b>{name}</b> — <code>{meta}/100</code> · ★{user_s}  <i>({genre})</i>")
        else:
            year = esc(g.get("release_year", "—"))
            lines.append(f"{badge} <b>{name}</b> — <i>{genre}</i> · <code>{year}</code>")

        gid = str(g.get("id", ""))[:48]
        short_btn = f"{rank}. {str(g['title'])[:32]}"
        buttons.append([InlineKeyboardButton(f"🎮 {short_btn}", callback_data=f"game:{gid}")])

    caption = (
        f"{title_header}\n"
        f"<i>{subtitle}</i>\n\n"
        f"<blockquote>" + "\n".join(lines) + "</blockquote>\n\n"
        f"<i>Нажми на игру ниже, чтобы открыть карточку с обложкой (стр. {page + 1}/{total_pages}):</i>"
    )

    nav_row: list[InlineKeyboardButton] = []
    if page > 0:
        nav_row.append(InlineKeyboardButton("◀️ Назад", callback_data=f"{prefix}:{page - 1}"))
    if page < total_pages - 1:
        nav_row.append(InlineKeyboardButton("Вперёд ▶️", callback_data=f"{prefix}:{page + 1}"))
    if nav_row:
        buttons.append(nav_row)

    buttons.append([
        InlineKeyboardButton("⚙️ Фильтры", callback_data="nav:settings"),
        InlineKeyboardButton("🏠 Меню", callback_data="nav:home"),
    ])
    return caption, InlineKeyboardMarkup(buttons)


async def cmd_top(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Команда /top."""
    if not update.effective_user or not update.message:
        return
    cfg = storage.get_user(update.effective_user.id)
    games = api_client.get_top_rated(genre=cfg["genre"], min_rating=cfg["min_rating"], limit=20)
    if not games:
        await update.message.reply_text("😕 По текущим фильтрам игр не найдено. Измени настройки в /settings.")
        return
    caption, kb = build_paged_list_screen(
        "🏆 <b>ТОП РЕЙТИНГА ИГР</b>",
        f"Жанр: {esc(cfg['genre'])} · Мин. рейтинг: {cfg['min_rating']}+",
        games,
        page=0,
        prefix="top",
        show_scores=True,
    )
    await send_photo_safe(update.message, WELCOME_BANNER_PATH, caption, kb)


async def cmd_online(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Команда /online."""
    if not update.effective_user or not update.message:
        return
    cfg = storage.get_user(update.effective_user.id)
    try:
        games = api_client.get_online_games(platform=cfg["platform"], genre=cfg["genre"], limit=15)
    except GameAPIError:
        await update.message.reply_text("⚠️ Не удалось загрузить список онлайн-игр. Проверь интернет.")
        return
    if not games:
        await update.message.reply_text("😕 Онлайн-игры по выбранным фильтрам не найдены.")
        return
    plat_name = PLATFORMS.get(cfg["platform"], "Все")
    caption, kb = build_paged_list_screen(
        "🌐 <b>ПОПУЛЯРНЫЕ ОНЛАЙН-ИГРЫ</b>",
        f"Платформа: {esc(plat_name)} · Жанр: {esc(cfg['genre'])}",
        games,
        page=0,
        prefix="online",
        show_scores=False,
    )
    await send_photo_safe(update.message, WELCOME_BANNER_PATH, caption, kb)


async def cmd_random(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Команда /random."""
    if not update.effective_user or not update.message:
        return
    cfg = storage.get_user(update.effective_user.id)
    game = api_client.get_random_game(genre=cfg["genre"], min_rating=cfg["min_rating"])
    if not game:
        await update.message.reply_text("😕 Каталог игр пуст.")
        return
    is_fav = game["title"] in cfg.get("favorites", [])
    await send_photo_safe(
        update.message,
        game.get("image_url", ""),
        build_game_caption(game),
        build_game_keyboard(game, is_fav),
    )


async def cmd_favorites(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Команда /favorites."""
    if not update.effective_user or not update.message:
        return
    cfg = storage.get_user(update.effective_user.id)
    caption, kb = _build_favorites_screen(cfg)
    await send_photo_safe(update.message, WELCOME_BANNER_PATH, caption, kb)


def _build_favorites_screen(cfg: dict[str, Any]) -> tuple[str, InlineKeyboardMarkup]:
    """Сформировать экран избранных игр с кликабельными карточками."""
    favs: list[str] = cfg.get("favorites", [])
    if not favs:
        caption = (
            "⭐ <b>ИЗБРАННЫЕ ИГРЫ</b>\n\n"
            "<blockquote>Список пока пуст. Открой любую игру и нажми «⭐ В избранное», "
            "чтобы быстро возвращаться к ней позже.</blockquote>"
        )
        kb = InlineKeyboardMarkup([
            [
                InlineKeyboardButton("🏆 Открыть Топ", callback_data="top:0"),
                InlineKeyboardButton("🎲 Случайная", callback_data="nav:random"),
            ],
            [InlineKeyboardButton("🏠 Главное меню", callback_data="nav:home")],
        ])
        return caption, kb

    lines = [f"<b>{i}.</b> {esc(name)}" for i, name in enumerate(favs, start=1)]
    caption = (
        f"⭐ <b>ИЗБРАННЫЕ ИГРЫ ({len(favs)})</b>\n\n"
        f"<blockquote>" + "\n".join(lines) + "</blockquote>\n\n"
        "<i>Нажми на игру ниже, чтобы открыть её карточку:</i>"
    )
    rows: list[list[InlineKeyboardButton]] = []
    for idx, name in enumerate(favs[:8]):
        rows.append([InlineKeyboardButton(f"🎮 {name[:34]}", callback_data=f"favopen:{idx}")])
    rows.append([InlineKeyboardButton("🏠 Главное меню", callback_data="nav:home")])
    return caption, InlineKeyboardMarkup(rows)


async def cmd_settings(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Команда /settings."""
    if not update.effective_user or not update.message:
        return
    cfg = storage.get_user(update.effective_user.id)
    await send_photo_safe(
        update.message,
        WELCOME_BANNER_PATH,
        build_settings_caption(cfg),
        build_settings_keyboard(cfg),
    )


# ==================== ОБРАБОТКА INLINE-КНОПОК ====================

async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Единый обработчик навигации, карточек, избранного и настроек."""
    query = update.callback_query
    if not query or not query.from_user or not query.data:
        return

    user_id = query.from_user.id
    first_name = query.from_user.first_name or "Игрок"
    data = query.data
    cfg = storage.get_user(user_id)

    try:
        # --- Главное меню и разделы ---
        if data == "nav:home":
            await query.answer()
            await edit_to_photo_screen(
                query,
                WELCOME_BANNER_PATH,
                build_home_caption(first_name, cfg),
                build_home_keyboard(cfg),
            )
            return

        if data == "nav:search":
            await query.answer("Напиши название игры в чат!")
            caption = (
                "🔍 <b>ПОИСК ИГР</b>\n\n"
                "<blockquote>Просто отправь в чат название любой игры на русском или английском.\n\n"
                "<b>Примеры запросов:</b>\n"
                "• <code>Ведьмак 3</code>  ·  <code>Elden Ring</code>\n"
                "• <code>Cyberpunk 2077</code>  ·  <code>CS2</code>\n"
                "• <code>Hollow Knight</code>  ·  <code>Valorant</code>"
                "</blockquote>\n\n"
                "<i>Я проверю личную базу и живой каталог Steam Store API.</i>"
            )
            kb = InlineKeyboardMarkup([[InlineKeyboardButton("🏠 Главное меню", callback_data="nav:home")]])
            await edit_to_photo_screen(query, WELCOME_BANNER_PATH, caption, kb)
            return

        if data == "nav:about":
            await query.answer()
            caption = (
                "ℹ️ <b>О БОТЕ QUAKESIM GAMES</b>\n\n"
                "<blockquote>"
                "Современный игровой справочник на Python (<code>python-telegram-bot</code>).\n\n"
                "<b>Источники данных:</b>\n"
                "• Steam Store API — десятки тысяч игр с обложками и оценками\n"
                "• FreeToGame API — каталог актуальных онлайн-игр\n"
                "• Локальная база — легко редактируется через <code>custom_games.json</code>\n\n"
                "<b>Команды:</b> /start, /search, /top, /online, /random, /favorites, /settings"
                "</blockquote>"
            )
            kb = InlineKeyboardMarkup([[InlineKeyboardButton("🏠 Главное меню", callback_data="nav:home")]])
            await edit_to_photo_screen(query, WELCOME_BANNER_PATH, caption, kb)
            return

        if data == "nav:random":
            await query.answer("Подбираю игру...")
            game = api_client.get_random_game(genre=cfg["genre"], min_rating=cfg["min_rating"])
            if not game:
                await query.answer("Каталог пуст!", show_alert=True)
                return
            is_fav = game["title"] in cfg.get("favorites", [])
            await edit_to_photo_screen(
                query,
                game.get("image_url", ""),
                build_game_caption(game),
                build_game_keyboard(game, is_fav),
            )
            return

        if data == "nav:favorites":
            await query.answer()
            caption, kb = _build_favorites_screen(cfg)
            await edit_to_photo_screen(query, WELCOME_BANNER_PATH, caption, kb)
            return

        if data == "nav:settings":
            await query.answer()
            await edit_to_photo_screen(
                query,
                WELCOME_BANNER_PATH,
                build_settings_caption(cfg),
                build_settings_keyboard(cfg),
            )
            return

        # --- Постраничный Топ и Онлайн-игры ---
        if data.startswith("top:"):
            await query.answer()
            page = int(data.split(":", 1)[1])
            games = api_client.get_top_rated(genre=cfg["genre"], min_rating=cfg["min_rating"], limit=20)
            if not games:
                await query.answer("Нет игр по выбранным фильтрам — сбрось фильтры!", show_alert=True)
                return
            caption, kb = build_paged_list_screen(
                "🏆 <b>ТОП РЕЙТИНГА ИГР</b>",
                f"Жанр: {esc(cfg['genre'])} · Мин. рейтинг: {cfg['min_rating']}+",
                games,
                page=page,
                prefix="top",
                show_scores=True,
            )
            await edit_to_photo_screen(query, WELCOME_BANNER_PATH, caption, kb)
            return

        if data.startswith("online:"):
            await query.answer("Загружаю онлайн-игры...")
            page = int(data.split(":", 1)[1])
            try:
                games = api_client.get_online_games(platform=cfg["platform"], genre=cfg["genre"], limit=15)
            except GameAPIError:
                await query.answer("API онлайн-игр временно недоступен.", show_alert=True)
                return
            if not games:
                await query.answer("Онлайн-игры по фильтрам не найдены.", show_alert=True)
                return
            plat_name = PLATFORMS.get(cfg["platform"], "Все")
            caption, kb = build_paged_list_screen(
                "🌐 <b>ПОПУЛЯРНЫЕ ОНЛАЙН-ИГРЫ</b>",
                f"Платформа: {esc(plat_name)} · Жанр: {esc(cfg['genre'])}",
                games,
                page=page,
                prefix="online",
                show_scores=False,
            )
            await edit_to_photo_screen(query, WELCOME_BANNER_PATH, caption, kb)
            return

        # --- Открытие конкретной карточки игры по ID ---
        if data.startswith("game:"):
            await query.answer()
            gid = data.split(":", 1)[1]
            game = api_client.get_game_by_id(gid)
            if not game:
                await query.answer("Карточка устарела, найди игру заново.", show_alert=True)
                return
            is_fav = game["title"] in cfg.get("favorites", [])
            await edit_to_photo_screen(
                query,
                game.get("image_url", ""),
                build_game_caption(game),
                build_game_keyboard(game, is_fav),
            )
            return

        # --- Открытие игры из списка избранного ---
        if data.startswith("favopen:"):
            await query.answer("Открываю карточку...")
            idx = int(data.split(":", 1)[1])
            favs = cfg.get("favorites", [])
            if 0 <= idx < len(favs):
                game = api_client.find_by_title(favs[idx])
                if game:
                    await edit_to_photo_screen(
                        query,
                        game.get("image_url", ""),
                        build_game_caption(game),
                        build_game_keyboard(game, is_fav=True, back_cb="nav:favorites"),
                    )
                    return
            await query.answer("Не удалось загрузить карточку.", show_alert=True)
            return

        # --- Добавление / удаление из избранного (мгновенное обновление кнопки!) ---
        if data.startswith("fav:"):
            gid = data.split(":", 1)[1]
            game = api_client.get_game_by_id(gid)
            if not game:
                await query.answer("Не удалось обновить избранное.", show_alert=True)
                return
            added = storage.toggle_favorite(user_id, game["title"])
            await query.answer("⭐ Добавлено в избранное!" if added else "💔 Убрано из избранного")
            await query.edit_message_reply_markup(reply_markup=build_game_keyboard(game, is_fav=added))
            return

        # --- Переключение настроек ---
        if data.startswith("cfg:"):
            action = data.split(":", 1)[1]
            if action == "genre":
                idx = (GENRES.index(cfg["genre"]) + 1) % len(GENRES) if cfg["genre"] in GENRES else 0
                cfg = storage.update_setting(user_id, "genre", GENRES[idx])
                await query.answer(f"Жанр: {cfg['genre']}")
            elif action == "platform":
                keys = list(PLATFORMS.keys())
                idx = (keys.index(cfg["platform"]) + 1) % len(keys) if cfg["platform"] in keys else 0
                cfg = storage.update_setting(user_id, "platform", keys[idx])
                await query.answer(f"Платформа: {PLATFORMS[cfg['platform']]}")
            elif action == "rating":
                idx = (MIN_RATINGS.index(cfg["min_rating"]) + 1) % len(MIN_RATINGS) if cfg["min_rating"] in MIN_RATINGS else 0
                cfg = storage.update_setting(user_id, "min_rating", MIN_RATINGS[idx])
                await query.answer(f"Мин. рейтинг: {cfg['min_rating']}+")
            elif action == "reset":
                storage.update_setting(user_id, "genre", DEFAULT_USER_SETTINGS["genre"])
                storage.update_setting(user_id, "platform", DEFAULT_USER_SETTINGS["platform"])
                cfg = storage.update_setting(user_id, "min_rating", DEFAULT_USER_SETTINGS["min_rating"])
                await query.answer("♻️ Фильтры сброшены")
            elif action == "reload":
                count = api_client.reload_custom_games()
                await query.answer(f"🔄 База обновлена: {count} игр", show_alert=True)
                return

            await edit_to_photo_screen(
                query,
                WELCOME_BANNER_PATH,
                build_settings_caption(cfg),
                build_settings_keyboard(cfg),
            )
            return

        await query.answer()
    except StorageError as exc:
        logger.error("Storage error: %s", exc)
        await query.answer("⚠️ Ошибка сохранения настроек.", show_alert=True)


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработать нажатия нижней панели и свободный текстовый поиск."""
    if not update.message or not update.message.text:
        return
    text = update.message.text.strip()

    if text == BTN_HOME:
        await cmd_start(update, context)
    elif text == BTN_TOP:
        await cmd_top(update, context)
    elif text == BTN_ONLINE:
        await cmd_online(update, context)
    elif text == BTN_SETTINGS:
        await cmd_settings(update, context)
    else:
        await perform_search(update, text)


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Глобальный перехватчик исключений, не допускающий падения бота."""
    logger.exception("Необработанная ошибка при обработке обновления: %s", context.error)
    if isinstance(update, Update) and update.effective_message:
        try:
            await update.effective_message.reply_text(
                "⚠️ Произошла ошибка при обработке запроса. Попробуй повторить чуть позже."
            )
        except Exception:
            pass


def main() -> None:
    """Точка входа: инициализация и запуск бота в режиме long polling."""
    if not BOT_TOKEN or "PASTE_YOUR" in BOT_TOKEN:
        raise RuntimeError(
            "Токен Telegram-бота не задан! Скопируйте .env.example в .env и укажите BOT_TOKEN от @BotFather."
        )

    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CommandHandler("search", cmd_search))
    app.add_handler(CommandHandler("top", cmd_top))
    app.add_handler(CommandHandler("online", cmd_online))
    app.add_handler(CommandHandler("random", cmd_random))
    app.add_handler(CommandHandler("favorites", cmd_favorites))
    app.add_handler(CommandHandler("settings", cmd_settings))
    app.add_handler(CallbackQueryHandler(handle_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    app.add_error_handler(error_handler)

    logger.info("Бот Quakesim Games успешно запущен (long polling)...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        logger.info("Бот остановлен пользователем.")
    except Exception as exc:
        logger.error("Ошибка запуска бота: %s", exc)
