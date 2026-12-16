"""Клиент для получения справочной информации и обложек игр через API и локальную базу."""

import json
import os
import random
import re
from typing import Any

import requests

from config import (
    CUSTOM_GAMES_PATH,
    FREETOGAME_API_URL,
    REQUEST_TIMEOUT,
    STEAM_DETAILS_URL,
    STEAM_SEARCH_URL,
)


class GameAPIError(Exception):
    """Исключение при сетевой или логической ошибке обращения к игровым API."""


class GamesAPIClient:
    """Объединяет локальный каталог любимых игр, Steam Store API и FreeToGame API."""

    def __init__(self, custom_games_path: str = CUSTOM_GAMES_PATH) -> None:
        self.custom_games_path: str = custom_games_path
        self._cache: dict[str, dict[str, Any]] = {}
        self.custom_games: list[dict[str, Any]] = self._load_custom_games()
        self._index_games(self.custom_games)

    def _load_custom_games(self) -> list[dict[str, Any]]:
        """Загрузить локальную подборку игр из JSON-файла."""
        if not os.path.exists(self.custom_games_path):
            return []
        try:
            with open(self.custom_games_path, "r", encoding="utf-8") as file:
                data = json.load(file)
            return data if isinstance(data, list) else []
        except (OSError, json.JSONDecodeError):
            return []

    def _index_games(self, games: list[dict[str, Any]]) -> None:
        """Сохранить карточки игр в локальный кэш для быстрого открытия по кнопкам."""
        for game in games:
            gid = str(game.get("id", "")).strip()
            if gid:
                self._cache[gid] = game

    def reload_custom_games(self) -> int:
        """Перечитать локальный файл custom_games.json без перезапуска бота."""
        self.custom_games = self._load_custom_games()
        self._index_games(self.custom_games)
        return len(self.custom_games)

    def get_game_by_id(self, game_id: str) -> dict[str, Any] | None:
        """Получить карточку игры по её короткому идентификатору."""
        if game_id in self._cache:
            return self._cache[game_id]
        if game_id.startswith("steam_"):
            try:
                appid = int(game_id.split("_", 1)[1])
                details = self._get_steam_details(appid, fallback_name=f"Steam App #{appid}")
                self._index_games([details])
                return details
            except ValueError:
                return None
        return None

    def find_by_title(self, title: str) -> dict[str, Any] | None:
        """Найти карточку по точному или частичному названию (из кэша или через поиск)."""
        norm = title.strip().lower()
        for game in self._cache.values():
            if str(game.get("title", "")).strip().lower() == norm:
                return game
        try:
            hits = self.search_game(title)
            return hits[0] if hits else None
        except (ValueError, GameAPIError):
            return None

    @staticmethod
    def _clean_html(text: str) -> str:
        """Удалить HTML-теги и лишние пробелы из описания Steam API."""
        cleaned = re.sub(r"<[^>]+>", " ", text)
        return re.sub(r"\s+", " ", cleaned).strip()

    def search_local(self, query: str) -> list[dict[str, Any]]:
        """Поиск игры в локальной базе по названию и синонимам (RU/EN)."""
        q = query.strip().lower()
        if not q:
            return []
        matches = []
        for game in self.custom_games:
            title = str(game.get("title", "")).lower()
            aliases = [str(a).lower() for a in game.get("aliases", [])]
            if q in title or any(q in alias for alias in aliases):
                matches.append(game)
        return matches

    def search_steam(self, query: str, limit: int = 4) -> list[dict[str, Any]]:
        """Найти игры в открытом Steam Store API с обложками и описаниями на русском."""
        try:
            resp = requests.get(
                STEAM_SEARCH_URL,
                params={"term": query, "l": "russian", "cc": "ru"},
                timeout=REQUEST_TIMEOUT,
            )
            resp.raise_for_status()
            items = resp.json().get("items", [])[:limit]
        except (requests.RequestException, ValueError) as exc:
            raise GameAPIError(f"Ошибка обращения к Steam API: {exc}") from exc

        results: list[dict[str, Any]] = []
        for item in items:
            appid = item.get("id")
            if not appid:
                continue
            details = self._get_steam_details(
                appid,
                fallback_name=item.get("name", "Без названия"),
                fallback_image=item.get("tiny_image", ""),
            )
            results.append(details)
        self._index_games(results)
        return results

    def _get_steam_details(
        self,
        appid: int,
        fallback_name: str,
        fallback_image: str = "",
    ) -> dict[str, Any]:
        """Получить расширенную карточку игры из Steam AppDetails API."""
        default_header = f"https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/{appid}/header.jpg"
        try:
            resp = requests.get(
                STEAM_DETAILS_URL,
                params={"appids": str(appid), "l": "russian"},
                timeout=REQUEST_TIMEOUT,
            )
            resp.raise_for_status()
            payload = resp.json().get(str(appid), {})
            if not payload.get("success"):
                raise ValueError("Нет данных по appid")
            info = payload.get("data", {})
        except (requests.RequestException, ValueError):
            return {
                "id": f"steam_{appid}",
                "title": fallback_name,
                "genre": "Не указан",
                "platforms": ["PC"],
                "is_online": False,
                "release_year": "—",
                "developer": "Не указан",
                "metacritic": None,
                "user_score": None,
                "price": "См. в Steam",
                "playtime": "—",
                "tags": ["Steam"],
                "image_url": fallback_image or default_header,
                "url": f"https://store.steampowered.com/app/{appid}/",
                "source": "Steam API",
                "description": "Подробное описание временно недоступно.",
            }

        genres = [g.get("description", "") for g in info.get("genres", []) if g.get("description")]
        categories = [c.get("description", "") for c in info.get("categories", []) if c.get("description")]
        cat_lower = [c.lower() for c in categories]
        is_online = any("сетев" in c or "multi" in c or "mmo" in c or "кооп" in c for c in cat_lower)
        metacritic = info.get("metacritic", {}).get("score")
        price_info = info.get("price_overview", {})
        price_text = "Бесплатная (F2P)" if info.get("is_free") else price_info.get("final_formatted", "Уточняется")

        platforms_dict = info.get("platforms", {})
        platforms = [
            name
            for name, key in (("Windows", "windows"), ("Mac", "mac"), ("Linux", "linux"))
            if platforms_dict.get(key)
        ]

        desc = self._clean_html(info.get("short_description", "")) or "Описание отсутствует."
        if len(desc) > 360:
            desc = desc[:357].rstrip() + "..."

        return {
            "id": f"steam_{appid}",
            "title": info.get("name", fallback_name),
            "genre": ", ".join(genres[:3]) if genres else "Не указан",
            "platforms": platforms or ["PC"],
            "is_online": is_online,
            "release_year": info.get("release_date", {}).get("date", "—"),
            "developer": ", ".join(info.get("developers", [])[:2]) or "Не указан",
            "metacritic": metacritic,
            "user_score": None,
            "price": price_text,
            "playtime": "Зависит от стиля игры",
            "tags": categories[:3] or genres[:3],
            "image_url": info.get("header_image") or fallback_image or default_header,
            "url": f"https://store.steampowered.com/app/{appid}/",
            "source": "Steam API",
            "description": desc,
        }

    def search_game(self, query: str) -> list[dict[str, Any]]:
        """Комбинированный поиск: локальный каталог + Steam Store API."""
        cleaned = query.strip()
        if not cleaned:
            raise ValueError("Пустой поисковый запрос.")

        local_hits = self.search_local(cleaned)
        steam_hits: list[dict[str, Any]] = []
        try:
            steam_hits = self.search_steam(cleaned, limit=4)
        except GameAPIError:
            if not local_hits:
                raise

        seen: set[str] = set()
        combined: list[dict[str, Any]] = []
        for game in local_hits + steam_hits:
            norm = str(game.get("title", "")).strip().lower()
            if norm and norm not in seen:
                seen.add(norm)
                combined.append(game)
        self._index_games(combined)
        return combined[:5]

    def get_online_games(self, platform: str = "all", genre: str = "Все", limit: int = 15) -> list[dict[str, Any]]:
        """Получить список популярных онлайн-игр из FreeToGame API с обложками."""
        params: dict[str, str] = {}
        if platform in ("pc", "browser"):
            params["platform"] = platform

        genre_map = {
            "Shooter": "shooter",
            "MMORPG": "mmorpg",
            "MOBA": "moba",
            "RPG": "action-rpg",
            "Strategy": "strategy",
        }
        if genre in genre_map:
            params["category"] = genre_map[genre]

        try:
            resp = requests.get(FREETOGAME_API_URL, params=params, timeout=REQUEST_TIMEOUT)
            resp.raise_for_status()
            data = resp.json()
            if not isinstance(data, list):
                return []
        except (requests.RequestException, ValueError) as exc:
            fallback = [g for g in self.custom_games if g.get("is_online")]
            if genre != "Все":
                fallback = [g for g in fallback if genre.lower() in str(g.get("genre", "")).lower()]
            if fallback:
                return fallback[:limit]
            raise GameAPIError(f"Не удалось получить список онлайн-игр: {exc}") from exc

        formatted: list[dict[str, Any]] = []
        for item in data[:limit]:
            formatted.append({
                "id": f"ftg_{item.get('id')}",
                "title": item.get("title", "Без названия"),
                "genre": item.get("genre", "Online"),
                "platforms": [item.get("platform", "PC")],
                "is_online": True,
                "release_year": item.get("release_date", "—"),
                "developer": item.get("developer", "Не указан"),
                "metacritic": None,
                "user_score": None,
                "price": "Бесплатная (F2P)",
                "playtime": "Онлайн-сессии",
                "tags": [item.get("genre", "Online"), "Free-to-Play"],
                "image_url": item.get("thumbnail", ""),
                "url": item.get("game_url", "https://www.freetogame.com/"),
                "source": "FreeToGame API",
                "description": item.get("short_description", "Онлайн-игра."),
            })
        self._index_games(formatted)
        return formatted

    def get_top_rated(self, genre: str = "Все", min_rating: int = 0, limit: int = 20) -> list[dict[str, Any]]:
        """Вернуть рейтинг лучших игр из каталога с учётом фильтров пользователя."""
        games = list(self.custom_games)
        if genre != "Все":
            games = [g for g in games if genre.lower() in str(g.get("genre", "")).lower()]
        if min_rating > 0:
            games = [g for g in games if (g.get("metacritic") or 0) >= min_rating]
        games.sort(key=lambda item: (item.get("metacritic") or 0, item.get("user_score") or 0), reverse=True)
        return games[:limit]

    def get_random_game(self, genre: str = "Все", min_rating: int = 0) -> dict[str, Any] | None:
        """Выбрать случайную игру с учётом фильтров пользователя."""
        pool = self.get_top_rated(genre=genre, min_rating=min_rating, limit=100)
        if not pool:
            pool = list(self.custom_games)
        return random.choice(pool) if pool else None
