"""Common plumbing for lyrics sources: session, pacing, cleaning, base class."""

from __future__ import annotations

import re
import threading
import time
from abc import ABC, abstractmethod

import requests

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0 Safari/537.36 mlyrics/0.1"
)

TIMEOUT = 15
RETRIES = 2

# Minimum gap between outbound requests. LRCLIB asks clients to space batch
# requests 200-500ms apart and to honor 429/Retry-After or risk a temporary ban.
REQUEST_INTERVAL = 0.25
MAX_429_RETRIES = 3
MAX_BACKOFF = 60


class RateLimiter:
    """Thread-safe global pacing so concurrent workers never burst the API."""

    def __init__(self, min_interval: float):
        self._min_interval = min_interval
        self._lock = threading.Lock()
        self._last = 0.0

    def wait(self) -> None:
        with self._lock:
            now = time.monotonic()
            delay = self._last + self._min_interval - now
            if delay > 0:
                time.sleep(delay)
            self._last = time.monotonic()


_limiter = RateLimiter(REQUEST_INTERVAL)


def proxy_url(proxy: dict | None = None) -> str | None:
    """Return a usable proxy URL, or None when the proxy is not usable.

    A proxy only counts as usable when it is enabled and has a non-empty
    host and a port in the valid range. Anything else would produce a
    malformed URL that breaks every request, so it is treated as absent.
    """
    if not proxy or not proxy.get("enabled"):
        return None
    host = str(proxy.get("host") or "").strip()
    try:
        port = int(proxy.get("port", 0))
    except (TypeError, ValueError):
        port = 0
    if not host or not 1 <= port <= 65535:
        return None
    scheme = "socks5h" if proxy.get("type") == "socks5" else "http"
    return f"{scheme}://{host}:{port}"


def build_session(proxy: dict | None = None) -> requests.Session:
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})
    url = proxy_url(proxy)
    if url is not None:
        session.proxies = {"http": url, "https": url}
    adapter = requests.adapters.HTTPAdapter(max_retries=RETRIES)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


def _retry_after(resp: requests.Response) -> float | None:
    header = resp.headers.get("Retry-After")
    if not header:
        return None
    try:
        return max(0.0, float(header))
    except ValueError:
        return None


def normalize(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def clean_lyrics(text: str, strip_parenthesized: bool = False) -> str:
    """Normalize scraped lyrics: trim lines, collapse blank runs to one blank line.

    Keeps a single blank line between verses and drops leading/trailing blanks.
    """
    out: list[str] = []
    pending_blank = False
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            pending_blank = True
            continue
        if strip_parenthesized and line.startswith("(") and line.endswith(")"):
            continue
        if pending_blank and out:
            out.append("")
        out.append(line)
        pending_blank = False
    return "\n".join(out)


class LyricsSource(ABC):
    """One lyrics provider. search() returns plain text or None."""

    name: str = "base"

    def __init__(self, proxy: dict | None = None):
        self.session = build_session(proxy)
        self.log = None  # optional callable(str); wired up by SearchTask

    @abstractmethod
    def search(
        self,
        artist: str,
        title: str,
        album: str | None = None,
        duration: float | None = None,
    ) -> str | None:
        ...

    def _get(self, url: str, **kwargs) -> requests.Response:
        kwargs.setdefault("timeout", TIMEOUT)
        resp = self._request(url, kwargs)
        retries = 0
        while resp.status_code == 429 and retries < MAX_429_RETRIES:
            retries += 1
            retry_after = _retry_after(resp)
            backoff = (
                retry_after
                if retry_after is not None
                else float(2 ** retries)
            )
            time.sleep(min(backoff, MAX_BACKOFF))
            resp = self._request(url, kwargs)
        return resp

    def _request(self, url: str, kwargs: dict) -> requests.Response:
        _limiter.wait()
        return self.session.get(url, **kwargs)
