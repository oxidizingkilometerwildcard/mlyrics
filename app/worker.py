"""Background tasks: folder scanning and lyrics searching.

Runs on Qt's QThreadPool; results are delivered back to the GUI thread
via queued signals.
"""

from __future__ import annotations

from PySide6.QtCore import QObject, QRunnable, Signal

from .library import iter_audio_files, read_track
from .sources.base import LyricsSource


class TaskSignals(QObject):
    track_loaded = Signal(object)            # Track
    scan_finished = Signal(int, int)         # files added, files skipped
    search_done = Signal(object, str, str)   # Track, lyrics, source name
    search_failed = Signal(object, str)      # Track, message
    log = Signal(str)                        # progress/error line for the log dock


class ScanTask(QRunnable):
    def __init__(self, signals: TaskSignals, paths: list[str]):
        super().__init__()
        self.signals = signals
        self.paths = paths

    def run(self) -> None:
        added = 0
        skipped = 0
        seen = set()
        for path in self.paths:
            self.signals.log.emit(f"Scanning {path}")
            for file in iter_audio_files(path):
                key = str(file).lower()
                if key in seen:
                    skipped += 1
                    continue
                seen.add(key)
                track = read_track(file)
                self.signals.log.emit(
                    f"  + {track.display_name} [{track.status.value}]"
                )
                self.signals.track_loaded.emit(track)
                added += 1
        self.signals.log.emit(f"Scan finished: {added} added, {skipped} skipped.")
        self.signals.scan_finished.emit(added, skipped)


class SearchTask(QRunnable):
    def __init__(self, signals: TaskSignals, track, sources: list[LyricsSource]):
        super().__init__()
        self.signals = signals
        self.track = track
        self.sources = sources

    def run(self) -> None:
        error = None
        for source in self.sources:
            source.log = lambda msg: self.signals.log.emit(msg)
            query = f"{self.track.artist} - {self.track.title}".strip()
            self.signals.log.emit(f"{source.name}: searching \u201c{query}\u201d")
            try:
                lyrics = source.search(
                    artist=self.track.artist,
                    title=self.track.title,
                    album=self.track.album,
                    duration=self.track.duration,
                )
            except Exception as exc:
                error = error or f"{source.name}: {exc}"
                self.signals.log.emit(f"{source.name}: ERROR {exc}")
                continue
            if lyrics and lyrics.strip():
                self.signals.log.emit(
                    f"{source.name}: found {len(lyrics.strip())} chars"
                )
                self.signals.search_done.emit(self.track, lyrics.strip(), source.name)
                return
            self.signals.log.emit(f"{source.name}: no lyrics found")
        self.signals.log.emit(f"Search failed for \u201c{self.track.display_name}\u201d: {error or 'no lyrics found'}")
        self.signals.search_failed.emit(self.track, error or "no lyrics found")
