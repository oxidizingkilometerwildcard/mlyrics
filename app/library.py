"""Folder scanning and tag reading to build Track objects."""

from __future__ import annotations

import os
from pathlib import Path

import mutagen

from . import tagger
from .track_model import Track, TrackStatus

IGNORED_DIRS = {
    ".git", "__pycache__", "System Volume Information",
    "$RECYCLE.BIN", ".Trash",
}

FIELD_KEYS = {
    "artist": ["artist", "Artist", "Author", "albumartist"],
    "title": ["title", "Title", "TITLE"],
    "album": ["album", "Album", "WM/AlbumTitle"],
    "tracknumber": ["tracknumber", "Track", "TRACKNUMBER"],
}


def iter_audio_files(root: str | Path):
    """Yield audio files under root recursively."""
    root = Path(root)
    if root.is_file():
        if tagger.is_supported(root):
            yield root
        return
    stack = [root]
    while stack:
        folder = stack.pop()
        try:
            entries = sorted(os.scandir(folder), key=lambda e: e.name.lower())
        except OSError:
            continue
        for entry in entries:
            try:
                if entry.is_dir(follow_symlinks=False):
                    if entry.name in IGNORED_DIRS:
                        continue
                    stack.append(Path(entry.path))
                elif tagger.is_supported(entry.name):
                    yield Path(entry.path)
            except OSError:
                continue


def read_track(path: Path) -> Track:
    """Read metadata + existing lyrics for one file into a Track."""
    track = Track(path=path)
    audio = None
    try:
        audio = mutagen.File(path, easy=True) or mutagen.File(path)
    except Exception as exc:
        track.mark_error(f"unreadable: {exc}")
        return track

    if audio is None:
        track.mark_error("unsupported or corrupt file")
        return track

    tags = getattr(audio, "tags", None)
    track.artist = _first_field(tags, "artist")
    track.title = _first_field(tags, "title")
    track.album = _first_field(tags, "album")
    track.track_number = _parse_track_number(_first_field(tags, "tracknumber"))
    try:
        track.duration = float(audio.info.length)
    except (AttributeError, TypeError, ValueError):
        track.duration = 0.0

    if not track.title:
        track.title = path.stem

    track.existing_lyrics = tagger.read_lyrics(path)
    track.status = TrackStatus.HAS if track.has_any_lyrics else TrackStatus.MISSING
    return track


def _parse_track_number(value: str) -> int:
    """Turn a tag like ``"3"`` or ``"3/12"`` into ``3``; unknown -> 0."""
    if not value:
        return 0
    value = value.split("/", 1)[0].strip()
    try:
        return int(value)
    except ValueError:
        return 0


def _first_field(tags, field: str) -> str:
    if tags is None:
        return ""
    for key in FIELD_KEYS[field]:
        try:
            value = tags.get(key)
        except Exception:
            continue
        if isinstance(value, (list, tuple)):
            value = value[0] if value else None
        if value:
            return str(value).strip()
    return ""
