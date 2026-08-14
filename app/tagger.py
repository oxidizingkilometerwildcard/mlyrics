"""Read and write lyrics embedded in audio files.

Format -> tag mapping:
  MP3            ID3v2 USLT frame
  FLAC/OGG/OPUS  Vorbis comment key LYRICS
  M4A/AAC/ALAC   MP4 atom "\xa9lyr"
  WMA            ASF tag "Lyrics"
  APE            APEv2 item "Lyrics"
"""

from __future__ import annotations

from pathlib import Path

import mutagen
from mutagen.apev2 import APEv2, APETextValue
from mutagen.asf import ASF, ASFUnicodeAttribute
from mutagen.flac import FLAC
from mutagen.id3 import ID3, USLT
from mutagen.mp4 import MP4
from mutagen.oggopus import OggOpus
from mutagen.oggvorbis import OggVorbis

SUPPORTED_EXTENSIONS = {
    ".mp3", ".m4a", ".aac", ".flac",
    ".ogg", ".oga", ".opus", ".wma", ".ape",
}

USLT_DESCRIPTION = "lyrics"
LYRICS_KEYS_VORBIS = ("LYRICS", "UNSYNCEDLYRICS")
LYRICS_KEYS_APE = ("Lyrics", "LYRICS")


def is_supported(path: str | Path) -> bool:
    return Path(path).suffix.lower() in SUPPORTED_EXTENSIONS


def read_lyrics(path: str | Path) -> str | None:
    """Return embedded lyrics text, or None when there are none."""
    path = Path(path)
    suffix = path.suffix.lower()
    try:
        if suffix == ".mp3":
            return _read_id3_lyrics(path)
        if suffix in (".flac",):
            return _read_vorbis_lyrics(path)
        if suffix in (".ogg", ".oga", ".opus"):
            return _read_vorbis_lyrics(path)
        if suffix in (".m4a", ".aac"):
            return _read_mp4_lyrics(path)
        if suffix == ".wma":
            return _read_asf_lyrics(path)
        if suffix == ".ape":
            return _read_ape_lyrics(path)
    except Exception:
        return None
    return None


def write_lyrics(path: str | Path, lyrics: str) -> None:
    """Embed lyrics into the file. Raises on failure."""
    path = Path(path)
    suffix = path.suffix.lower()
    if not lyrics.strip():
        raise ValueError("Refusing to write empty lyrics.")
    if suffix == ".mp3":
        _write_id3_lyrics(path, lyrics)
    elif suffix == ".flac":
        _write_vorbis_lyrics(path, lyrics)
    elif suffix in (".ogg", ".oga", ".opus"):
        _write_vorbis_lyrics(path, lyrics)
    elif suffix in (".m4a", ".aac"):
        _write_mp4_lyrics(path, lyrics)
    elif suffix == ".wma":
        _write_asf_lyrics(path, lyrics)
    elif suffix == ".ape":
        _write_ape_lyrics(path, lyrics)
    else:
        raise ValueError(f"Unsupported audio format: {suffix}")


def clear_lyrics(path: str | Path) -> None:
    """Remove embedded lyrics from the file. Raises on failure."""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".mp3":
        _clear_id3_lyrics(path)
    elif suffix == ".flac":
        _clear_vorbis_lyrics(path)
    elif suffix in (".ogg", ".oga", ".opus"):
        _clear_vorbis_lyrics(path)
    elif suffix in (".m4a", ".aac"):
        _clear_mp4_lyrics(path)
    elif suffix == ".wma":
        _clear_asf_lyrics(path)
    elif suffix == ".ape":
        _clear_ape_lyrics(path)
    else:
        raise ValueError(f"Unsupported audio format: {suffix}")


def _clear_id3_lyrics(path: Path) -> None:
    try:
        tags = ID3(path)
    except mutagen.id3.ID3NoHeaderError:
        return
    if tags.getall("USLT"):
        tags.delall("USLT")
        tags.save(path)


def _clear_vorbis_lyrics(path: Path) -> None:
    try:
        if path.suffix.lower() == ".flac":
            audio = FLAC(path)
        elif path.suffix.lower() == ".opus":
            audio = OggOpus(path)
        else:
            audio = OggVorbis(path)
    except Exception:
        return
    changed = False
    if audio.tags is not None:
        for key in LYRICS_KEYS_VORBIS:
            if key in audio.tags:
                del audio.tags[key]
                changed = True
    if changed:
        audio.save()


def _clear_mp4_lyrics(path: Path) -> None:
    try:
        audio = MP4(path)
    except Exception:
        return
    if audio.tags is not None and "\xa9lyr" in audio.tags:
        del audio.tags["\xa9lyr"]
        audio.save()


def _clear_asf_lyrics(path: Path) -> None:
    try:
        audio = ASF(path)
    except Exception:
        return
    if "Lyrics" in audio.tags:
        del audio.tags["Lyrics"]
        audio.save()


def _clear_ape_lyrics(path: Path) -> None:
    try:
        tags = APEv2(path)
    except mutagen.apev2.APENoHeaderError:
        return
    if any(key in tags for key in LYRICS_KEYS_APE):
        for key in LYRICS_KEYS_APE:
            tags.pop(key, None)
        tags.save(path)


def _read_id3_lyrics(path: Path) -> str | None:
    tags = ID3(path)
    for desc in (USLT_DESCRIPTION, "", "Lyrics"):
        for frame in tags.getall("USLT"):
            if frame.desc == desc and frame.text.strip():
                return frame.text.strip()
    for frame in tags.getall("USLT"):
        if frame.text.strip():
            return frame.text.strip()
    return None


def _write_id3_lyrics(path: Path, lyrics: str) -> None:
    try:
        tags = ID3(path)
    except mutagen.id3.ID3NoHeaderError:
        tags = ID3()
    tags.delall("USLT")
    tags.add(
        USLT(encoding=3, lang="xxx", desc=USLT_DESCRIPTION, text=lyrics)
    )
    tags.save(path)


def _read_vorbis_lyrics(path: Path) -> str | None:
    audio = mutagen.File(path, easy=False)
    if audio is None or audio.tags is None:
        return None
    for key in LYRICS_KEYS_VORBIS:
        value = audio.tags.get(key)
        if value:
            text = value[0] if isinstance(value, list) else str(value)
            if text.strip():
                return text.strip()
    return None


def _write_vorbis_lyrics(path: Path, lyrics: str) -> None:
    if path.suffix.lower() == ".flac":
        audio = FLAC(path)
    elif path.suffix.lower() == ".opus":
        audio = OggOpus(path)
    else:
        audio = OggVorbis(path)
    if audio.tags is None:
        audio.add_tags()
    for key in LYRICS_KEYS_VORBIS:
        if key in audio.tags:
            del audio.tags[key]
    audio["LYRICS"] = lyrics
    audio.save()


def _read_mp4_lyrics(path: Path) -> str | None:
    audio = MP4(path)
    value = audio.tags.get("\xa9lyr") if audio.tags else None
    if value:
        text = value[0] if isinstance(value, list) else value
        if str(text).strip():
            return str(text).strip()
    return None


def _write_mp4_lyrics(path: Path, lyrics: str) -> None:
    audio = MP4(path)
    if audio.tags is None:
        audio.add_tags()
    audio.tags["\xa9lyr"] = [lyrics]
    audio.save()


def _read_asf_lyrics(path: Path) -> str | None:
    audio = ASF(path)
    value = audio.tags.get("Lyrics")
    if value:
        return str(value[0].value).strip()
    return None


def _write_asf_lyrics(path: Path, lyrics: str) -> None:
    audio = ASF(path)
    audio.tags["Lyrics"] = ASFUnicodeAttribute(lyrics)
    audio.save()


def _read_ape_lyrics(path: Path) -> str | None:
    tags = APEv2(path)
    for key in LYRICS_KEYS_APE:
        if key in tags:
            return str(tags[key]).strip()
    return None


def _write_ape_lyrics(path: Path, lyrics: str) -> None:
    try:
        tags = APEv2(path)
    except mutagen.apev2.APENoHeaderError:
        tags = APEv2()
    for key in LYRICS_KEYS_APE:
        tags.pop(key, None)
    tags["Lyrics"] = APETextValue(lyrics)
    tags.save(path)
