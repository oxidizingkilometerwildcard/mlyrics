"""DarkLyrics lyrics source. No API, so the public site is scraped politely.

DarkLyrics has no server-side search and no API; its search box is client-side
only. We navigate instead: guess the band's page slug, parse the band page's
album/song listing to pick the best match, then fetch that album's lyrics page
and extract the song's block.

Requests are paced at ~1/sec and only the pages actually needed for a track are
fetched. Per DarkLyrics' disclaimer, lyrics may only be used for personal /
non-commercial purposes.
"""

from __future__ import annotations

import re
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

from .base import LyricsSource, RateLimiter, clean_lyrics, normalize

BASE = "http://www.darklyrics.com"
REQUEST_INTERVAL = 1.0

_dl_limiter = RateLimiter(REQUEST_INTERVAL)

_SLUG_RE = re.compile(r"[^a-z0-9]+")
_TITLE_NUM_RE = re.compile(r"^\s*\d+[. )]*")
_CREDIT_LINE_RE = re.compile(r"^\s*\[[^\]]*\]\s*$")
_BAND_LINK_RE = re.compile(r"^/?[a-z0-9#]+/[^/]+\.html$")


class DarkLyricsSource(LyricsSource):
    name = "DarkLyrics"

    def search(
        self,
        artist: str,
        title: str,
        album: str | None = None,
        duration: float | None = None,
    ) -> str | None:
        try:
            band_url = self._locate_band(artist)
            if band_url is None:
                return None
            song = self._find_song(band_url, artist, title, album)
            if song is None:
                return None
            lyrics = self._fetch_song(song)
        except requests.exceptions.RequestException:
            return None
        if lyrics:
            return lyrics
        return None

    def _request(self, url: str, kwargs: dict) -> requests.Response:
        _dl_limiter.wait()
        resp = self.session.get(url, **kwargs)
        if resp.encoding == "ISO-8859-1":
            # The server sends no charset; pages are actually UTF-8.
            resp.encoding = "utf-8"
        return resp

    def _locate_band(self, artist: str) -> str | None:
        """Return the band page URL, trying the guessed slug then the index."""
        guessed = self._band_page_url(artist)
        if guessed is None:
            return None
        try:
            resp = self._get(guessed)
        except requests.exceptions.RequestException:
            return None
        if resp.status_code == 200 and self._has_albums(resp.text):
            if self.log:
                self.log("DarkLyrics: found band page")
            return guessed

        index_url = self._letter_index_url(artist)
        if index_url is None:
            return None
        try:
            resp = self._get(index_url)
        except requests.exceptions.RequestException:
            return None
        if resp.status_code != 200:
            return None
        href = self._match_band_on_index(resp.text, artist)
        if href is None:
            return None
        band_url = urljoin(index_url, href)
        try:
            resp = self._get(band_url)
        except requests.exceptions.RequestException:
            return None
        if resp.status_code == 200:
            if self.log:
                self.log("DarkLyrics: found band via letter index")
            return band_url
        return None

    @staticmethod
    def _band_page_url(artist: str) -> str | None:
        letter = artist[:1].lower()
        if letter.isdigit():
            letter = "19"
        elif not letter.isalpha():
            return None
        slug = _SLUG_RE.sub("_", artist.lower()).strip("_")
        if not slug:
            return None
        return f"{BASE}/{letter}/{slug}.html"

    @staticmethod
    def _letter_index_url(artist: str) -> str | None:
        letter = artist[:1].lower()
        if letter.isdigit():
            letter = "19"
        elif not letter.isalpha():
            return None
        return f"{BASE}/{letter}.html"

    @staticmethod
    def _has_albums(html: str) -> bool:
        return "class=\"album\"" in html

    @staticmethod
    def _match_band_on_index(html: str, artist: str) -> str | None:
        """Find the band's page link on a letter index page."""
        soup = BeautifulSoup(html, "html.parser")
        n_artist = normalize(artist)
        if not n_artist:
            return None
        best = None
        best_score = -1
        for a in soup.find_all("a", href=True):
            href = a["href"]
            if not _BAND_LINK_RE.match(href):
                continue
            n_name = normalize(a.get_text(" ", strip=True))
            if not n_name:
                continue
            if n_name == n_artist:
                return href
            if n_name in n_artist or n_artist in n_name:
                score = 2
            else:
                overlap = len(set(n_artist.split()) & set(n_name.split()))
                score = 1 if overlap >= 2 else -1
            if score > best_score:
                best, best_score = href, score
        return best if best_score > 0 else None

    def _find_song(
        self, band_url: str, artist: str, title: str, album: str | None
    ) -> dict | None:
        """Return the best (lyrics_url, anchor, title) match from the band page."""
        try:
            resp = self._get(band_url)
        except requests.exceptions.RequestException:
            return None
        if resp.status_code != 200:
            return None
        n_artist = normalize(artist)
        n_title = normalize(title)
        n_album = normalize(album) if album else None
        best = None
        best_score = -1

        soup = BeautifulSoup(resp.text, "html.parser")
        for div in soup.find_all("div", class_="album"):
            album_title = None
            h2 = div.find("h2")
            if h2 is not None:
                strong = h2.find("strong")
                if strong is not None:
                    album_title = strong.get_text(" ", strip=True).strip("\"'")
            album_bonus = (
                n_album is not None
                and album_title is not None
                and self._title_score(album_title, album) >= 2
            )
            for a in div.find_all("a", href=True):
                href = a["href"]
                if "/lyrics/" not in href:
                    continue
                song_title = a.get_text(" ", strip=True)
                match = re.search(r"#(\d+)$", href)
                anchor = match.group(1) if match else None
                score = self._song_score(song_title, title)
                if score <= 0:
                    continue
                if album_bonus:
                    score += 1
                if score > best_score:
                    best = {
                        "url": urljoin(band_url, href),
                        "anchor": anchor,
                        "title": song_title,
                        "album": album_title,
                    }
                    best_score = score
        return best if best_score > 0 else None

    def _fetch_song(self, song: dict) -> str | None:
        try:
            resp = self._get(song["url"])
        except requests.exceptions.RequestException:
            return None
        if resp.status_code != 200:
            return None
        lyrics = self._parse_lyrics(resp.text, song["anchor"], song["title"])
        if lyrics:
            if self.log:
                self.log("DarkLyrics: lyrics found")
            return lyrics
        return None

    @staticmethod
    def _parse_lyrics(html: str, anchor: str | None, title: str) -> str | None:
        soup = BeautifulSoup(html, "html.parser")
        container = soup.find("div", class_="lyrics")
        if container is None:
            return None
        n_title = normalize(title)
        best = None
        best_score = -1
        for h3 in container.find_all("h3"):
            a = h3.find("a")
            if a is None or not a.get("name"):
                continue
            score = 0
            if anchor and a.get("name") == anchor:
                score += 4
            name = a.get_text(" ", strip=True)
            name = _TITLE_NUM_RE.sub("", name)
            n_name = normalize(name)
            if n_name and n_title:
                if n_name == n_title:
                    score += 3
                elif n_name in n_title or n_title in n_name:
                    score += 2
            if score <= 0:
                continue
            text = DarkLyricsSource._block_text(h3)
            lyrics = DarkLyricsSource._clean_block(text)
            if lyrics and score > best_score:
                best, best_score = lyrics, score
        return best if best_score > 0 else None

    @staticmethod
    def _block_text(h3) -> str:
        """Collect a song's lyrics text, using <br/> as the line break.

        The source HTML already puts a newline after every <br/>, so
        whitespace-only text nodes are dropped (not converted to line breaks)
        to avoid doubling each break into a blank line between lyric lines.
        """
        parts: list[str] = []
        node = h3.next_sibling
        while node is not None:
            if isinstance(node, str):
                stripped = node.strip()
                if stripped:
                    parts.append(stripped)
            elif node.name == "h3":
                break
            elif node.name == "br":
                parts.append("\n")
            else:
                stripped = node.get_text("", strip=False).strip()
                if stripped:
                    parts.append(stripped)
            node = node.next_sibling
        return "".join(parts)

    @staticmethod
    def _clean_block(text: str) -> str | None:
        lines = [ln.strip() for ln in text.splitlines()]
        while lines and not lines[0]:
            lines.pop(0)
        while lines and _CREDIT_LINE_RE.match(lines[0]):
            lines.pop(0)
        if not lines:
            return None
        return clean_lyrics("\n".join(lines))

    @staticmethod
    def _song_score(song_title: str, wanted: str) -> int:
        n_w = normalize(wanted)
        n_s = normalize(song_title)
        if not n_w or not n_s:
            return -1
        if n_s == n_w:
            return 3
        if n_w in n_s or n_s in n_w:
            return 2
        overlap = len(set(n_w.split()) & set(n_s.split()))
        return overlap if overlap >= 2 else -1

    @staticmethod
    def _title_score(candidate: str, wanted: str) -> int:
        n_w = normalize(wanted)
        n_c = normalize(candidate)
        if not n_w or not n_c:
            return -1
        if n_c == n_w:
            return 3
        if n_c in n_w or n_w in n_c:
            return 2
        return -1
