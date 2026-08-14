"""Headless logic tests for the Genius client-credentials auth flow.

Run with:

    python tests/logic_test.py

Network access is mocked; no requests leave the machine.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import requests

from app.sources.genius import EMBED_URL, SEARCH_URL, GeniusSource

FRAME = b"\xff\xfb\x90\x00" + b"\x00" * (417 - 4)

SONG_HTML = (
    '<div data-lyrics-container="true">'
    "<p>Listen to the wind blow<br/>Watch the sun rise</p>"
    "</div>"
)

HITS = {
    "response": {
        "hits": [
            {
                "result": {
                    "title": "The Chain",
                    "primary_artist": {"name": "Fleetwood Mac"},
                    "path": "/Fleetwood-mac-the-chain-lyrics",
                }
            }
        ]
    }
}


class FakeResponse:
    def __init__(self, status_code, json_data=None, text="", headers=None):
        self.status_code = status_code
        self._json = json_data or {}
        self.text = text
        self.headers = headers or {}

    def json(self):
        return self._json


def test_missing_credentials():
    src = GeniusSource()
    ok, msg = src.check_auth()
    assert not ok and "Client ID" in msg


def test_token_fetch_success():
    src = GeniusSource(client_id="cid", client_secret="csecret")

    class Post:
        status_code = 200

        def __init__(self, *a, **k):
            pass

        def json(self):
            return {"access_token": "tok", "expires_in": 3600}

    src.session.post = lambda *a, **k: Post()
    ok, msg = src.check_auth()
    assert ok, msg
    assert src._token == "tok"
    assert src._token_expires > time.time()


def test_token_fetch_rejected():
    src = GeniusSource(client_id="cid", client_secret="csecret")

    class Post:
        status_code = 401

        def __init__(self, *a, **k):
            pass

        def json(self):
            return {"error": "invalid_client"}

    src.session.post = lambda *a, **k: Post()
    ok, msg = src.check_auth()
    assert not ok and "401" in msg and src._token == ""


def test_token_fetch_network_error():
    src = GeniusSource(client_id="cid", client_secret="csecret")
    src.session.post = lambda *a, **k: (_ for _ in ()).throw(
        requests.exceptions.ConnectionError("down")
    )
    ok, msg = src.check_auth()
    assert not ok and "down" in msg and src._token == ""


def test_token_expiry_refreshes():
    src = GeniusSource(client_id="cid", client_secret="csecret")
    src._token = "stale"
    src._token_expires = time.time() - 10

    calls = []

    class Post:
        status_code = 200

        def __init__(self, *a, **k):
            calls.append(1)

        def json(self):
            return {"access_token": "fresh", "expires_in": 3600}

    src.session.post = lambda *a, **k: Post()
    src._ensure_token()
    assert len(calls) == 1 and src._token == "fresh"


def test_search_without_credentials_returns_none():
    src = GeniusSource()
    assert src.search("Fleetwood Mac", "The Chain") is None


def test_search_success():
    src = GeniusSource(client_id="cid", client_secret="csecret")
    src._ensure_token = lambda: (setattr(src, "_token", "tok") or True)

    def fake_get(url, **kwargs):
        if url == SEARCH_URL:
            return FakeResponse(200, json_data=HITS)
        return FakeResponse(200, text=SONG_HTML)

    src._get = fake_get
    lyric = src.search("Fleetwood Mac", "The Chain")
    assert lyric == "Listen to the wind blow\nWatch the sun rise"


def test_search_retries_after_401():
    src = GeniusSource(client_id="cid", client_secret="csecret")
    src._ensure_token = lambda: (setattr(src, "_token", "tok") or True)
    calls = {"search": 0}

    def fake_get(url, **kwargs):
        if url == SEARCH_URL:
            calls["search"] += 1
            if calls["search"] == 1:
                return FakeResponse(401, json_data={"error": "expired"})
            return FakeResponse(200, json_data=HITS)
        return FakeResponse(200, text=SONG_HTML)

    src._get = fake_get
    lyric = src.search("Fleetwood Mac", "The Chain")
    assert lyric == "Listen to the wind blow\nWatch the sun rise"
    assert calls["search"] == 2


def test_pick_hit_prefers_exact():
    from app.sources.genius import GeniusSource as G

    src = G()
    hits = [
        {"result": {"title": "Dreams (Remastered)", "primary_artist": {"name": "Fleetwood Mac"}}},
        {"result": {"title": "Dreams", "primary_artist": {"name": "Fleetwood Mac"}}},
    ]
    best = src._pick_hit(hits, "Fleetwood Mac", "Dreams")
    assert best["title"] == "Dreams"


def test_rate_limiter_spacing():
    from app.sources.base import RateLimiter

    limiter = RateLimiter(0.05)
    start = time.monotonic()
    limiter.wait()
    limiter.wait()
    elapsed = time.monotonic() - start
    assert elapsed >= 0.04


def test_get_retries_on_429():
    from app.sources.lrclib import LRCLibSource

    src = LRCLibSource({})
    calls = []

    def fake_get(url, **kwargs):
        calls.append(kwargs.get("params"))
        if len(calls) == 1:
            return FakeResponse(429, text="", json_data={}, headers={"Retry-After": "0"})
        return FakeResponse(200, text="ok")

    src.session.get = fake_get
    resp = src._get("https://lrclib.net/api/get", params={"a": 1})
    assert resp.status_code == 200 and resp.text == "ok"
    assert len(calls) == 2


def test_get_exhausts_429_retries():
    from app.sources.base import MAX_429_RETRIES
    from app.sources.lrclib import LRCLibSource

    src = LRCLibSource({})
    calls = []

    def fake_get(url, **kwargs):
        calls.append(1)
        return FakeResponse(429, text="", json_data={}, headers={"Retry-After": "0"})

    src.session.get = fake_get
    resp = src._get("https://lrclib.net/api/get")
    assert resp.status_code == 429
    assert len(calls) == MAX_429_RETRIES + 1


def test_proxy_url_valid():
    from app.sources.base import proxy_url

    assert proxy_url(None) is None
    assert proxy_url({"enabled": False, "host": "127.0.0.1", "port": 8080}) is None
    assert proxy_url({"enabled": True, "host": "127.0.0.1", "port": 8080}) == "http://127.0.0.1:8080"
    assert proxy_url({"enabled": True, "type": "socks5", "host": "h", "port": 1080}) == "socks5h://h:1080"


def test_proxy_url_invalid():
    from app.sources.base import proxy_url

    assert proxy_url({"enabled": True, "host": "", "port": 8080}) is None
    assert proxy_url({"enabled": True, "host": "   ", "port": 8080}) is None
    assert proxy_url({"enabled": True, "host": "127.0.0.1", "port": 0}) is None
    assert proxy_url({"enabled": True, "host": "127.0.0.1", "port": -1}) is None
    assert proxy_url({"enabled": True, "host": "127.0.0.1", "port": 70000}) is None


def test_build_session_proxy_handling():
    from app.sources.base import build_session

    ok = build_session({"enabled": True, "host": "127.0.0.1", "port": 8080})
    assert ok.proxies == {
        "http": "http://127.0.0.1:8080",
        "https": "http://127.0.0.1:8080",
    }

    broken = build_session({"enabled": True, "host": "", "port": 0})
    assert broken.proxies == {}


def test_proxy_from_settings():
    from app.sources import proxy_from_settings

    class FakeSettings:
        def get(self, key, default=None):
            return {"proxy/enabled": True, "proxy/type": "http",
                    "proxy/host": "10.0.0.1", "proxy/port": 3128}.get(key, default)

    assert proxy_from_settings(FakeSettings()) == {
        "enabled": True, "type": "http", "host": "10.0.0.1", "port": 3128,
    }


def _minimal_flac(path):
    import struct

    si = struct.pack(">HH", 4096, 4096)
    si += b"\x00" * 6
    si += struct.pack(">Q", (44100 << 44) | (15 << 36))
    si += b"\x00" * 16
    blk = b"\x80" + struct.pack(">I", 34)[1:]
    path.write_bytes(b"fLaC" + blk + si)


def _make_audio(path, kind):
    from mutagen.apev2 import APEv2

    if kind == "mp3":
        path.write_bytes(FRAME * 4)
    elif kind == "flac":
        _minimal_flac(path)
    elif kind == "ape":
        APEv2().save(path)


def test_clear_lyrics_roundtrip():
    from app.tagger import clear_lyrics, read_lyrics, write_lyrics

    cases = [
        ("mp3", "/tmp/mlyrics_clear.mp3", "Clear me MP3"),
        ("flac", "/tmp/mlyrics_clear.flac", "Clear me FLAC"),
        ("ape", "/tmp/mlyrics_clear.ape", "Clear me APE"),
    ]
    for kind, path, lyrics in cases:
        p = Path(path)
        _make_audio(p, kind)
        write_lyrics(p, lyrics)
        assert read_lyrics(p) == lyrics
        clear_lyrics(p)
        assert read_lyrics(p) is None, kind
        clear_lyrics(p)  # idempotent, must not raise


def test_clean_lyrics_preserves_verse_blanks():
    from app.sources.base import clean_lyrics

    text = "First verse line one\nFirst verse line two\n\n\nSecond verse\n\n\n\nThird verse\n"
    expected = "First verse line one\nFirst verse line two\n\nSecond verse\n\nThird verse"
    assert clean_lyrics(text) == expected


def test_clean_lyrics_trims_and_handles_empty():
    from app.sources.base import clean_lyrics

    assert clean_lyrics("   ") == ""
    assert clean_lyrics("") == ""
    assert clean_lyrics("\n\n\n") == ""
    assert clean_lyrics("  hello  \n  world  ") == "hello\nworld"


def test_clean_lyrics_strips_parenthesized():
    from app.sources.base import clean_lyrics

    text = "(Instrumental)\n\nReal verse line\n\n(Chorus)\nAnother line"
    assert clean_lyrics(text, strip_parenthesized=True) == "Real verse line\n\nAnother line"
    assert clean_lyrics(text, strip_parenthesized=False) == (
        "(Instrumental)\n\nReal verse line\n\n(Chorus)\nAnother line"
    )


BAND_HTML = (
    '<div class="album">'
    '<h2>album: <strong>"Kill \'Em All"</strong> (1983)</h2>'
    '<a href="../lyrics/metallica/killemall.html#1">Hit The Lights</a><br />'
    '<a href="../lyrics/metallica/killemall.html#2">The Four Horsemen</a><br />'
    "</div>"
    '<div class="album">'
    '<h2>album: <strong>"Ride The Lightning"</strong> (1984)</h2>'
    '<a href="../lyrics/metallica/ridethelightning.html#1">Fight Fire With Fire</a><br />'
    '<a href="../lyrics/metallica/ridethelightning.html#2">Ride The Lightning</a><br />'
    '<a href="../lyrics/metallica/ridethelightning.html#3">For Whom The Bell Tolls</a><br />'
    '<a href="../lyrics/metallica/ridethelightning.html#4">Fade To Black</a><br />'
    '<a href="../lyrics/metallica/ridethelightning.html#5">Trapped Under Ice</a><br />'
    '<a href="../lyrics/metallica/ridethelightning.html#6">Escape</a><br />'
    "</div>"
)

LYRICS_HTML = (
    '<div class="lyrics">'
    '<h3><a name="1">1. Hit The Lights</a></h3><br />'
    "<i>[James Hetfield]</i><br />"
    "<i>[Lars Ulrich]</i><br /><br />"
    "No life till leather<br />"
    "We are gonna kick some ass tonight<br />"
    "<br /><br />"
    '<h3><a name="4">4. Fade To Black</a></h3><br />'
    "<i>[James Hetfield]</i><br /><br />"
    "Life it seems, will fade away<br />"
    "<br />"
    "Drifting further every day<br />"
    "<br /><br />"
    "</div>"
)

INDEX_HTML = (
    '<a href="m/metalium.html">METALIUM</a><br />'
    '<a href="m/metallica.html">METALLICA</a><br />'
    '<a href="m/metanoia.html">METANOIA</a><br />'
)


def _darklyrics_with_pages(pages):
    from app.sources.darklyrics import DarkLyricsSource

    src = DarkLyricsSource()

    def fake_get(url, **kwargs):
        text = pages.get(url.split("#")[0])
        if text is None:
            return FakeResponse(404, text="", json_data={})
        return FakeResponse(200, text=text, json_data={})

    src._get = fake_get
    return src


def test_darklyrics_band_page_url():
    from app.sources.darklyrics import DarkLyricsSource

    assert (
        DarkLyricsSource._band_page_url("System of a Down")
        == "http://www.darklyrics.com/s/system_of_a_down.html"
    )
    assert (
        DarkLyricsSource._band_page_url("Metallica")
        == "http://www.darklyrics.com/m/metallica.html"
    )
    assert (
        DarkLyricsSource._band_page_url("2nd Chapter")
        == "http://www.darklyrics.com/19/2nd_chapter.html"
    )
    assert DarkLyricsSource._band_page_url("@huh?") is None


def test_darklyrics_song_score():
    from app.sources.darklyrics import DarkLyricsSource

    assert DarkLyricsSource._song_score("Fade To Black", "Fade to Black") == 3
    assert DarkLyricsSource._song_score("One", "One") == 3
    assert DarkLyricsSource._song_score("One", "One More Time") == 2
    assert DarkLyricsSource._song_score("Fade To Black", "Escape") == -1


def test_darklyrics_parse_lyrics():
    from app.sources.darklyrics import DarkLyricsSource

    lyrics = DarkLyricsSource._parse_lyrics(LYRICS_HTML, "4", "Fade To Black")
    assert lyrics == "Life it seems, will fade away\n\nDrifting further every day"

    # wrong anchor -> the only song matching the title still wins
    lyrics = DarkLyricsSource._parse_lyrics(LYRICS_HTML, "9", "Fade To Black")
    assert lyrics and "will fade away" in lyrics

    # title without a leading number prefix
    numbered = LYRICS_HTML.replace('<a name="4">4. Fade To Black', '<a name="4">Fade To Black')
    assert DarkLyricsSource._parse_lyrics(numbered, "4", "Fade To Black")


def test_darklyrics_clean_block():
    from app.sources.darklyrics import DarkLyricsSource

    block = "\n[James Hetfield]\n\nNo life till leather\nWe are gonna kick\n"
    assert DarkLyricsSource._clean_block(block) == "No life till leather\nWe are gonna kick"
    assert DarkLyricsSource._clean_block("") is None
    assert DarkLyricsSource._clean_block("\n\n") is None


def test_darklyrics_find_song():
    src = _darklyrics_with_pages(
        {"http://www.darklyrics.com/m/metallica.html": BAND_HTML}
    )
    song = src._find_song(
        "http://www.darklyrics.com/m/metallica.html",
        "Metallica",
        "Fade to Black",
        None,
    )
    assert song and song["url"].endswith("ridethelightning.html#4")
    assert song["album"] == "Ride The Lightning"

    # album hint picks the right album even when the title is short/ambiguous
    song = src._find_song(
        "http://www.darklyrics.com/m/metallica.html",
        "Metallica",
        "Escape",
        "Ride The Lightning",
    )
    assert song and song["url"].endswith("ridethelightning.html#6")

    # no match
    assert (
        src._find_song(
            "http://www.darklyrics.com/m/metallica.html", "Metallica", "Nope Nope", None
        )
        is None
    )


def test_darklyrics_index_match():
    from app.sources.darklyrics import DarkLyricsSource

    assert DarkLyricsSource._match_band_on_index(INDEX_HTML, "Metallica") == "m/metallica.html"
    assert DarkLyricsSource._match_band_on_index(INDEX_HTML, "Metallica Extra") == "m/metallica.html"
    assert DarkLyricsSource._match_band_on_index(INDEX_HTML, "ZZTop") is None


def test_darklyrics_search_flow():
    pages = {
        "http://www.darklyrics.com/m/metallica.html": BAND_HTML,
        "http://www.darklyrics.com/lyrics/metallica/ridethelightning.html": LYRICS_HTML,
    }
    src = _darklyrics_with_pages(pages)
    lyrics = src.search("Metallica", "Fade to Black")
    assert lyrics == "Life it seems, will fade away\n\nDrifting further every day"

    # unknown band -> guessed page 404, index fallback also fails -> None
    assert src.search("Mystery Band", "Anything") is None


def test_darklyrics_no_doubled_blank_lines():
    from app.sources.darklyrics import DarkLyricsSource

    # consecutive lyric lines must not get blank lines between them, even when
    # the source HTML is formatted with a newline after every <br/> (regression
    # for the "too many empty lines" bug); verse gaps keep exactly one blank.
    formatted = (
        '<div class="lyrics">'
        '<h3><a name="1">1. Song</a></h3><br />\n'
        "<i>[Someone]</i><br />\n<br />\n"
        "Line one<br />\n"
        "Line two<br />\n"
        "Line three<br />\n"
        "<br />\n"
        "Verse two line<br />\n"
        "<br />\n<br />\n"
        "</div>"
    )
    lyrics = DarkLyricsSource._parse_lyrics(formatted, "1", "Song")
    assert lyrics == "Line one\nLine two\nLine three\n\nVerse two line"


def main() -> int:
    tests = [
        test_missing_credentials,
        test_token_fetch_success,
        test_token_fetch_rejected,
        test_token_fetch_network_error,
        test_token_expiry_refreshes,
        test_search_without_credentials_returns_none,
        test_search_success,
        test_search_retries_after_401,
        test_pick_hit_prefers_exact,
        test_rate_limiter_spacing,
        test_get_retries_on_429,
        test_get_exhausts_429_retries,
        test_proxy_url_valid,
        test_proxy_url_invalid,
        test_build_session_proxy_handling,
        test_proxy_from_settings,
        test_clear_lyrics_roundtrip,
        test_clean_lyrics_preserves_verse_blanks,
        test_clean_lyrics_trims_and_handles_empty,
        test_clean_lyrics_strips_parenthesized,
        test_darklyrics_band_page_url,
        test_darklyrics_song_score,
        test_darklyrics_parse_lyrics,
        test_darklyrics_clean_block,
        test_darklyrics_find_song,
        test_darklyrics_index_match,
        test_darklyrics_search_flow,
        test_darklyrics_no_doubled_blank_lines,
    ]
    for test in tests:
        test()
        print(f"  ok  {test.__name__}")
    print("LOGIC TESTS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
