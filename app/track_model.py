"""Data model for a music track shown in the list."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path


class TrackStatus(Enum):
    HAS = "has"          # already has embedded lyrics
    MISSING = "missing"  # no lyrics yet
    FOUND = "found"      # search succeeded, not saved yet
    NOT_FOUND = "none"   # search ran, no lyrics anywhere
    ERROR = "error"      # read/write failed
    SAVED = "saved"      # lyrics written to the file


@dataclass
class Track:
    path: Path
    artist: str = ""
    title: str = ""
    album: str = ""
    duration: float = 0.0
    track_number: int = 0
    existing_lyrics: str | None = None
    found_lyrics: str | None = None
    source: str | None = None
    status: TrackStatus = TrackStatus.MISSING
    error: str = ""

    @property
    def display_name(self) -> str:
        return f"{self.artist or '?'} - {self.title or self.path.name}"

    @property
    def has_any_lyrics(self) -> bool:
        return bool((self.existing_lyrics or "").strip())

    def mark_error(self, message: str) -> None:
        self.status = TrackStatus.ERROR
        self.error = message
