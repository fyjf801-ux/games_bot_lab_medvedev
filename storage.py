"""Хранение и загрузка пользовательских настроек и избранных игр в JSON."""

import json
import os
from typing import Any

from config import DEFAULT_USER_SETTINGS, USER_SETTINGS_PATH


class StorageError(Exception):
    """Исключение при ошибках сохранения пользовательских настроек."""


class UserStorage:
    """Менеджер персональных настроек и избранного для каждого Telegram user_id."""

    def __init__(self, path: str = USER_SETTINGS_PATH) -> None:
        self.path: str = path
        self._data: dict[str, dict[str, Any]] = self._load_all()

    def _load_all(self) -> dict[str, dict[str, Any]]:
        """Безопасно загрузить словарь настроек всех пользователей из JSON."""
        if not os.path.exists(self.path):
            return {}
        try:
            with open(self.path, "r", encoding="utf-8") as file:
                raw = json.load(file)
            return raw if isinstance(raw, dict) else {}
        except (OSError, json.JSONDecodeError):
            # При повреждении файла не допускаем падения бота
            return {}

    def _save_all(self) -> None:
        """Сохранить все пользовательские настройки в JSON-файл."""
        try:
            with open(self.path, "w", encoding="utf-8") as file:
                json.dump(self._data, file, ensure_ascii=False, indent=2)
        except OSError as exc:
            raise StorageError(f"Не удалось сохранить настройки: {exc}") from exc

    def get_user(self, user_id: int) -> dict[str, Any]:
        """Получить настройки конкретного пользователя (или создать по умолчанию)."""
        key = str(user_id)
        if key not in self._data:
            self._data[key] = {
                "genre": DEFAULT_USER_SETTINGS["genre"],
                "platform": DEFAULT_USER_SETTINGS["platform"],
                "min_rating": DEFAULT_USER_SETTINGS["min_rating"],
                "favorites": [],
            }
            self._save_all()
        return self._data[key]

    def update_setting(self, user_id: int, field: str, value: Any) -> dict[str, Any]:
        """Обновить конкретный параметр настроек пользователя и сохранить на диск."""
        user = self.get_user(user_id)
        user[field] = value
        self._save_all()
        return user

    def toggle_favorite(self, user_id: int, title: str) -> bool:
        """Добавить или удалить игру из списка избранного.

        Возвращает True, если игра была добавлена, и False, если удалена.
        """
        user = self.get_user(user_id)
        favs: list[str] = user.setdefault("favorites", [])
        if title in favs:
            favs.remove(title)
            self._save_all()
            return False
        favs.append(title)
        self._save_all()
        return True
