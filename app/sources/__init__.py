"""Build the enabled lyrics sources from user settings."""

from __future__ import annotations

from .base import LyricsSource
from .darklyrics import DarkLyricsSource
from .genius import GeniusSource
from .lrclib import LRCLibSource

DEFAULT_ORDER = ["LRCLIB", "Genius", "DarkLyrics"]


def proxy_from_settings(settings) -> dict:
    return {
        "enabled": bool(settings.get("proxy/enabled", False)),
        "type": settings.get("proxy/type", "http"),
        "host": settings.get("proxy/host", ""),
        "port": settings.get("proxy/port", 0),
    }


def build_sources(settings) -> list[LyricsSource]:
    """Return source instances in the configured order."""
    proxy = proxy_from_settings(settings)
    order = settings.get("sources/order", DEFAULT_ORDER)
    enabled = settings.get("sources/enabled", DEFAULT_ORDER)

    factories = {
        "LRCLIB": lambda: LRCLibSource(proxy=proxy),
        "Genius": lambda: GeniusSource(
            client_id=settings.get("genius/client_id", ""),
            client_secret=settings.get("genius/client_secret", ""),
            proxy=proxy,
        ),
        "DarkLyrics": lambda: DarkLyricsSource(proxy=proxy),
    }

    sources: list[LyricsSource] = []
    for name in order:
        if name in enabled and name in factories:
            try:
                sources.append(factories[name]())
            except Exception:
                continue
    return sources
