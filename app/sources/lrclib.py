"""LRCLIB lyrics source. Free REST API, no API key required.

See https://lrclib.net/docs
"""

from __future__ import annotations

import re

import requests

from .base import LyricsSource, clean_lyrics, normalize

API = "https://lrclib.net/api/get"
SEARCH_API = "https://lrclib.net/api/search"

_TS_RE = re.compile(r"^\s*\[\d{1,3}:\d{2}(?:[.:]\d{1,3})?\]")


class LRCLibSource(LyricsSource):
    name = "LRCLIB"

    def search(
        self,
        artist: str,
        title: str,
        album: str | None = None,
        duration: float | None = None,
    ) -> str | None:
        params = {
            "artist_name": artist,
            "track_name": title,
        }
        if album:
            params["album_name"] = album
        if duration and int(duration) > 0:
            params["duration"] = int(duration)

        # /api/get returns 404 when the stored duration does not match the
        # submitted one, so retry without a duration before giving up.
        attempts = [
            dict(params),
            {k: v for k, v in params.items() if k != "duration"},
        ]
        data = None
        for attempt in attempts:
            try:
                resp = self._get(API, params=attempt)
            except requests.exceptions.RequestException:
                return None
            if resp.status_code == 200:
                try:
                    data = resp.json()
                except ValueError:
                    return None
                break
            if resp.status_code == 404:
                continue
            return None

        if data is None:
            data = self._search_fallback(artist, title, duration)
        if data is None:
            return None

        lyrics = self._extract(data)
        if lyrics:
            return clean_lyrics(lyrics)
        return None

    def _search_fallback(
        self, artist: str, title: str, duration: float | None = None
    ) -> dict | None:
        try:
            resp = self._get(
                SEARCH_API,
                params={"track_name": title, "artist_name": artist},
            )
        except requests.exceptions.RequestException:
            return None
        if resp.status_code != 200:
            return None
        try:
            items = resp.json()
        except ValueError:
            return None
        if not isinstance(items, list) or not items:
            return None

        best = None
        best_score = -1
        for item in items:
            if not isinstance(item, dict):
                continue
            score = self._match_score(item, artist, title, duration)
            if score > best_score:
                best, best_score = item, score
        return best if best_score >= 0 else None

    @staticmethod
    def _match_score(
        item: dict, artist: str, title: str, duration: float | None = None
    ) -> int:
        n_artist = normalize(artist)
        n_title = normalize(title)
        ra = normalize(item.get("artistName", ""))
        rt = normalize(item.get("trackName", ""))
        score = 0
        if n_title and rt and (rt == n_title or n_title in rt or rt in n_title):
            score += 3
        if n_artist and ra and (ra == n_artist or n_artist in ra or ra in n_artist):
            score += 2
        if duration and item.get("duration"):
            score += max(0, 2 - abs(duration - item["duration"]) / 30)
        if score >= 3 and item.get("instrumental") is not True:
            if item.get("plainLyrics") or item.get("syncedLyrics"):
                return score
        return -1

    @staticmethod
    def _extract(data: dict) -> str | None:
        if data.get("instrumental"):
            return None
        plain = data.get("plainLyrics")
        if plain and plain.strip():
            return plain
        synced = data.get("syncedLyrics")
        if synced:
            lines = [
                _TS_RE.sub("", line).strip() for line in synced.splitlines()
            ]
            text = "\n".join(lines).strip()
            if text:
                return text
        return None
