"""Genius lyrics source.

Authenticates with the OAuth client-credentials flow using the API client's
Client ID and Secret (https://genius.com/api-clients). The read-only access
token obtained at runtime is cached in memory and refreshed when it expires.
Search uses the JSON API; lyrics are scraped from the public song page.
"""

from __future__ import annotations

import time

import requests
from bs4 import BeautifulSoup

from .base import LyricsSource, clean_lyrics, normalize

TOKEN_URL = "https://api.genius.com/oauth/token"
SEARCH_URL = "https://api.genius.com/search"
SONG_URL = "https://genius.com/songs/{song_id}"
EMBED_URL = "https://genius.com{path}"

_DEFAULT_EXPIRES_IN = 3600
_REFRESH_EARLY = 300


class GeniusSource(LyricsSource):
    name = "Genius"

    def __init__(
        self,
        client_id: str | None = None,
        client_secret: str | None = None,
        proxy: dict | None = None,
    ):
        super().__init__(proxy)
        self.client_id = client_id or ""
        self.client_secret = client_secret or ""
        self._token = ""
        self._token_expires = 0.0

    def check_auth(self) -> tuple[bool, str]:
        """Verify credentials work. Returns (ok, human-readable message)."""
        try:
            ok = self._ensure_token()
        except RuntimeError as exc:
            return False, str(exc)
        if not ok:
            return False, "Set a Client ID and Client Secret in Settings."
        return True, "Connected. Genius access token obtained."

    def _ensure_token(self) -> bool:
        """Return True when a usable token is cached; fetch one if needed.

        Returns False when credentials are missing (callers should skip the
        source). Raises RuntimeError on genuine authentication failures.
        """
        if self._token and time.time() < self._token_expires:
            return True
        if not (self.client_id and self.client_secret):
            if self.log:
                self.log("Genius: no Client ID/Secret configured, skipping")
            return False
        if self.log:
            self.log("Genius: fetching access token\u2026")
        try:
            resp = self.session.post(
                TOKEN_URL,
                data={
                    "grant_type": "client_credentials",
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                },
                timeout=15,
            )
        except requests.exceptions.RequestException as exc:
            raise RuntimeError(f"Genius: could not reach the token endpoint ({exc}).")
        if resp.status_code != 200:
            raise RuntimeError(
                f"Genius: authentication failed (HTTP {resp.status_code})."
            )
        try:
            payload = resp.json()
        except ValueError:
            raise RuntimeError("Genius: invalid response from the token endpoint.")
        token = payload.get("access_token")
        if not token:
            raise RuntimeError("Genius: token endpoint returned no access token.")
        try:
            expires_in = max(0, int(payload.get("expires_in", _DEFAULT_EXPIRES_IN)))
        except (TypeError, ValueError):
            expires_in = _DEFAULT_EXPIRES_IN
        self._token = token
        self._token_expires = time.time() + expires_in - _REFRESH_EARLY
        if self.log:
            self.log("Genius: access token obtained")
        return True

    def _invalidate_token(self) -> None:
        self._token = ""
        self._token_expires = 0.0

    def search(
        self,
        artist: str,
        title: str,
        album: str | None = None,
        duration: float | None = None,
    ) -> str | None:
        try:
            ok = self._ensure_token()
        except RuntimeError as exc:
            raise RuntimeError(str(exc).replace("Genius: ", "", 1)) from None
        if not ok:
            return None
        headers = {"Authorization": f"Bearer {self._token}"}
        query = f"{artist} {title}".strip()

        resp = self._search_api(query, headers)
        if resp is None:
            return None
        if resp.status_code == 401 and (self.client_id and self.client_secret):
            if self.log:
                self.log("Genius: search rejected (401), refreshing token\u2026")
            self._invalidate_token()
            try:
                ok = self._ensure_token()
            except RuntimeError:
                return None
            if not ok:
                return None
            headers = {"Authorization": f"Bearer {self._token}"}  # fresh token!
            resp = self._search_api(query, headers)
            if resp is None:
                return None
        if resp.status_code != 200:
            if self.log:
                self.log(f"Genius: search HTTP {resp.status_code}")
            return None

        try:
            hits = resp.json()["response"]["hits"]
        except (ValueError, KeyError):
            return None
        if self.log:
            self.log(f"Genius: search returned {len(hits)} hit(s)")
        if not hits:
            return None

        best = self._pick_hit(hits, artist, title)
        if best is None:
            return None

        path = best.get("path")
        if not path:
            return None

        html = self._fetch_song_page(EMBED_URL.format(path=path))
        if html is None:
            return None
        lyrics = self._parse_lyrics(html)
        if lyrics:
            return clean_lyrics(lyrics)
        return None

    def _search_api(self, query: str, headers: dict):
        headers = dict(headers)
        headers["Accept"] = "application/json"
        try:
            return self._get(SEARCH_URL, params={"q": query}, headers=headers)
        except requests.exceptions.RequestException:
            return None

    def _pick_hit(self, hits: list, artist: str, title: str):
        n_artist = normalize(artist)
        n_title = normalize(title)
        scored = []
        for hit in hits:
            result = hit.get("result") or {}
            ra = normalize(result.get("primary_artist", {}).get("name", ""))
            rt = normalize(result.get("title", ""))
            if not rt:
                continue
            score = 0
            if n_title and rt:
                if rt == n_title:
                    score += 3
                elif n_title in rt or rt in n_title:
                    score += 2
            if n_artist and ra and (ra == n_artist or ra in n_artist or n_artist in ra):
                score += 1
            if score:
                scored.append((score, result))
        if not scored:
            return None
        scored.sort(key=lambda item: item[0], reverse=True)
        return scored[0][1]

    def _fetch_song_page(self, url: str) -> str | None:
        try:
            resp = self._get(url)
        except requests.exceptions.RequestException:
            return None
        if resp.status_code != 200:
            return None
        return resp.text

    @staticmethod
    def _parse_lyrics(html: str) -> str | None:
        soup = BeautifulSoup(html, "html.parser")
        containers = soup.select('div[data-lyrics-container="true"]')
        if containers:
            parts = []
            for div in containers:
                for br in div.find_all("br"):
                    br.replace_with("\n")
                parts.append(div.get_text())
            text = "\n".join(parts)
            if text.strip():
                return text
        legacy = soup.select_one("div.lyrics")
        if legacy is not None:
            for br in legacy.find_all("br"):
                br.replace_with("\n")
            text = legacy.get_text()
            if text.strip():
                return text
        return None
