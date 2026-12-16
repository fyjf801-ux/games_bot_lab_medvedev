"""Конфигурация Telegram-бота, константы, пути к ассетам и настройки по умолчанию."""

import os

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    _env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    if os.path.exists(_env_path):
        with open(_env_path, "r", encoding="utf-8") as _f:
            for _line in _f:
                _line = _line.strip()
                if _line and not _line.startswith("#") and "=" in _line:
                    _k, _v = _line.split("=", 1)
                    os.environ.setdefault(_k.strip(), _v.strip().strip('"').strip("'"))

BOT_TOKEN: str = os.getenv("BOT_TOKEN", "").strip()

# Пути к файлам данных и графическим ресурсам
BASE_DIR: str = os.path.dirname(os.path.abspath(__file__))
CUSTOM_GAMES_PATH: str = os.path.join(BASE_DIR, "data", "custom_games.json")
USER_SETTINGS_PATH: str = os.path.join(BASE_DIR, "user_settings.json")
WELCOME_BANNER_PATH: str = os.path.join(BASE_DIR, "assets", "welcome_banner.png")
FALLBACK_COVER_PATH: str = os.path.join(BASE_DIR, "assets", "fallback_cover.png")

# Внешние бесплатные API без необходимости регистрации ключей
STEAM_SEARCH_URL: str = "https://store.steampowered.com/api/storesearch/"
STEAM_DETAILS_URL: str = "https://store.steampowered.com/api/appdetails"
FREETOGAME_API_URL: str = "https://www.freetogame.com/api/games"
REQUEST_TIMEOUT: int = 8

# Доступные жанры и платформы для фильтрации в настройках пользователя
GENRES: list[str] = [
    "Все",
    "RPG",
    "Shooter",
    "MOBA",
    "Action-Adventure",
    "Sandbox",
    "MMORPG",
    "Roguelike",
    "Puzzle",
]
PLATFORMS: dict[str, str] = {
    "all": "Все платформы",
    "pc": "Только ПК",
    "browser": "Браузерные",
}
MIN_RATINGS: list[int] = [0, 70, 80, 90]

DEFAULT_USER_SETTINGS: dict = {
    "genre": "Все",
    "platform": "all",
    "min_rating": 0,
    "favorites": [],
}
