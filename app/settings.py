"""Persistent settings backed by QSettings."""

from __future__ import annotations

from PySide6.QtCore import QSettings

from .sources import DEFAULT_ORDER

DEFAULTS = {
    "genius/client_id": "",
    "genius/client_secret": "",
    "overwrite": False,
    "strip_parenthesized": False,
    "last_folder": "",
    "proxy/enabled": False,
    "proxy/type": "http",  # http | socks5
    "proxy/host": "",
    "proxy/port": 0,
    "sources/order": DEFAULT_ORDER,
    "sources/enabled": DEFAULT_ORDER,
}


BOOL_KEYS = {"overwrite", "strip_parenthesized", "proxy/enabled"}


class Settings:
    def __init__(self) -> None:
        self._qs = QSettings()
        self._migrate_sources()

    def _migrate_sources(self) -> None:
        """Make sure newly added sources appear in existing saved configs."""
        stored = self._qs.value("sources/order", DEFAULT_ORDER)
        stored_enabled = self._qs.value("sources/enabled", DEFAULT_ORDER)
        if not isinstance(stored, list) or not isinstance(stored_enabled, list):
            return
        order = list(stored)
        enabled = list(stored_enabled)
        known = set(stored)
        changed = False
        for name in DEFAULT_ORDER:
            if name not in order:
                order.append(name)
                changed = True
            if name not in known and name not in enabled:
                enabled.append(name)
                changed = True
        if changed:
            self._qs.setValue("sources/order", order)
            self._qs.setValue("sources/enabled", enabled)

    def get(self, key: str, default=None):
        value = self._qs.value(key, DEFAULTS.get(key, default))
        if key in BOOL_KEYS:
            return self._as_bool(value)
        return value

    @staticmethod
    def _as_bool(value) -> bool:
        if isinstance(value, str):
            return value.strip().lower() in ("1", "true", "yes", "on")
        return bool(value)

    def set(self, key: str, value) -> None:
        self._qs.setValue(key, value)

    def sync(self) -> None:
        self._qs.sync()

    def sources_list(self) -> list[str]:
        return list(self.get("sources/order", DEFAULT_ORDER))
