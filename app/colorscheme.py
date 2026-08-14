"""KDE colorscheme (``.colors``) support.

The tracks/lyrics/log panes and the table headers used to rely on
``palette(base)`` inside Qt stylesheets, which does not reliably follow the
active KDE colorscheme in a frozen build. This module reads the ``.colors``
files directly (the same format KDE writes) and resolves explicit colors so the
stylesheets always match the active scheme.
"""

from __future__ import annotations

import configparser
import os
import sys
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtGui import QColor, QPalette

_DEFAULT_HIGHLIGHT = QColor("#3daee9")


def _bundle_dir() -> Path | None:
    """Directory of scheme files shipped with the app (frozen or source)."""
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
        candidate = base / "colorschemes"
        return candidate if candidate.is_dir() else None
    base = Path(__file__).resolve().parent.parent
    for candidate in (base / "colorschemes", base / "packaging" / "colorschemes"):
        if candidate.is_dir():
            return candidate
    return None


def _config_home() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config")))


def _qt6ct_scheme_path() -> Path | None:
    """Explicit scheme file path from qt6ct, if configured."""
    cfg_path = _config_home() / "qt6ct" / "qt6ct.conf"
    if not cfg_path.is_file():
        return None
    cfg = configparser.ConfigParser(interpolation=None)
    try:
        cfg.read(cfg_path, encoding="utf-8")
    except (configparser.Error, OSError):
        return None
    if not cfg.has_option("Appearance", "color_scheme_path"):
        return None
    raw = cfg.get("Appearance", "color_scheme_path").strip()
    return Path(os.path.expanduser(raw)) if raw else None


def _scheme_name() -> str | None:
    """Name of the active scheme (kdeglobals first, then qt6ct)."""
    kdeglobals = _config_home() / "kdeglobals"
    if kdeglobals.is_file():
        cfg = configparser.ConfigParser(interpolation=None)
        try:
            cfg.read(kdeglobals, encoding="utf-8")
        except (configparser.Error, OSError):
            pass
        else:
            if cfg.has_option("General", "ColorScheme"):
                name = cfg.get("General", "ColorScheme").strip()
                if name:
                    return name
    qt6ct = _config_home() / "qt6ct" / "qt6ct.conf"
    if qt6ct.is_file():
        cfg = configparser.ConfigParser(interpolation=None)
        try:
            cfg.read(qt6ct, encoding="utf-8")
        except (configparser.Error, OSError):
            return None
        if cfg.has_option("Appearance", "color_scheme"):
            name = cfg.get("Appearance", "color_scheme").strip()
            if name:
                return name
    return None


def _search_dirs() -> list[Path]:
    dirs = [Path.home() / ".local" / "share" / "color-schemes"]
    bundled = _bundle_dir()
    if bundled is not None:
        dirs.append(bundled)
    dirs.append(Path("/usr/share/color-schemes"))
    dirs.append(Path("/usr/share/kde4/apps/color-schemes"))
    return dirs


def resolve_scheme_file() -> Path | None:
    """Locate the ``.colors`` file of the active scheme, if any."""
    qt6ct_path = _qt6ct_scheme_path()
    if qt6ct_path is not None and qt6ct_path.is_file():
        return qt6ct_path
    name = _scheme_name()
    if not name:
        return None
    for directory in _search_dirs():
        candidate = directory / f"{name}.colors"
        if candidate.is_file():
            return candidate
    return None


def _parse_color(value: str) -> QColor | None:
    value = value.strip()
    if value.startswith("#"):
        color = QColor(value)
        return color if color.isValid() else None
    parts = value.split(",")
    if len(parts) == 3:
        try:
            rgb = tuple(int(part.strip()) for part in parts)
        except ValueError:
            return None
        color = QColor(*rgb)
        return color if color.isValid() else None
    return None


def _color(cfg, group, key, *fallbacks) -> QColor | None:
    for g in (group, *fallbacks):
        try:
            value = cfg.get(g, key)
        except (configparser.Error, ValueError):
            continue
        color = _parse_color(value)
        if color is not None:
            return color
    return None


@dataclass(frozen=True)
class SchemeColors:
    base: QColor
    alternate_base: QColor
    text: QColor
    window: QColor
    window_text: QColor
    button: QColor
    button_text: QColor
    highlight: QColor
    highlighted_text: QColor

    def qss(self) -> dict[str, str]:
        """Hex strings ready to be dropped into stylesheets."""
        return {
            "base": self.base.name(),
            "alternate_base": self.alternate_base.name(),
            "text": self.text.name(),
            "window": self.window.name(),
            "window_text": self.window_text.name(),
            "button": self.button.name(),
            "button_text": self.button_text.name(),
            "highlight": self.highlight.name(),
            "highlighted_text": self.highlighted_text.name(),
            "border": self.alternate_base.name(),
            "header": self.button.name(),
            "header_text": self.button_text.name(),
        }


def parse_colors_file(path: Path) -> SchemeColors | None:
    """Parse a KDE ``.colors`` file into resolved colors, or ``None``."""
    cfg = configparser.ConfigParser(interpolation=None)
    try:
        cfg.read(path, encoding="utf-8")
    except (configparser.Error, OSError):
        return None

    window = _color(cfg, "Colors:Window", "BackgroundNormal", "Colors:Button")
    window_text = _color(cfg, "Colors:Window", "ForegroundNormal", "Colors:View")
    base = _color(
        cfg, "Colors:View", "BackgroundNormal", "Colors:Window", "Colors:Button"
    )
    alternate_base = _color(
        cfg,
        "Colors:View",
        "BackgroundAlternate",
        "Colors:Window",
        "Colors:Button",
    )
    text = _color(cfg, "Colors:View", "ForegroundNormal", "Colors:Window")
    button = _color(cfg, "Colors:Button", "BackgroundNormal", "Colors:Window")
    button_text = _color(
        cfg, "Colors:Button", "ForegroundNormal", "Colors:Window", "Colors:View"
    )
    highlight = _color(cfg, "Colors:Selection", "BackgroundNormal")
    highlighted_text = _color(cfg, "Colors:Selection", "ForegroundNormal")

    if None in (window, window_text, base, alternate_base, text, button, button_text):
        return None
    highlight = highlight or _DEFAULT_HIGHLIGHT
    highlighted_text = highlighted_text or window_text or QColor("#ffffff")
    return SchemeColors(
        base=base,
        alternate_base=alternate_base,
        text=text,
        window=window,
        window_text=window_text,
        button=button,
        button_text=button_text,
        highlight=highlight,
        highlighted_text=highlighted_text,
    )


def load_colors() -> SchemeColors | None:
    """Colors of the active scheme, or ``None`` if none can be determined."""
    path = resolve_scheme_file()
    if path is None:
        return None
    return parse_colors_file(path)


def from_palette(pal: QPalette) -> SchemeColors:
    """Resolve colors straight from a ``QPalette`` (live-update fallback).

    Uses the same role mapping as the ``.colors`` parser, so a scheme re-applied
    by the platform theme produces identical colors.
    """
    return SchemeColors(
        base=pal.color(QPalette.ColorRole.Base),
        alternate_base=pal.color(QPalette.ColorRole.AlternateBase),
        text=pal.color(QPalette.ColorRole.Text),
        window=pal.color(QPalette.ColorRole.Window),
        window_text=pal.color(QPalette.ColorRole.WindowText),
        button=pal.color(QPalette.ColorRole.Button),
        button_text=pal.color(QPalette.ColorRole.ButtonText),
        highlight=pal.color(QPalette.ColorRole.Highlight),
        highlighted_text=pal.color(QPalette.ColorRole.HighlightedText),
    )


def widget_palette(colors: SchemeColors) -> QPalette:
    """Palette derived from the scheme for a pane/table widget.

    The table viewport and text panes paint their background from
    ``palette(Base)``, so the palette has to carry the scheme's colors; the
    stylesheets only add borders, radius and header styling.
    """
    pal = QPalette()
    pal.setColor(QPalette.ColorRole.Window, colors.window)
    pal.setColor(QPalette.ColorRole.WindowText, colors.window_text)
    pal.setColor(QPalette.ColorRole.Base, colors.base)
    pal.setColor(QPalette.ColorRole.AlternateBase, colors.alternate_base)
    pal.setColor(QPalette.ColorRole.Text, colors.text)
    pal.setColor(QPalette.ColorRole.Button, colors.button)
    pal.setColor(QPalette.ColorRole.ButtonText, colors.button_text)
    pal.setColor(QPalette.ColorRole.Highlight, colors.highlight)
    pal.setColor(QPalette.ColorRole.HighlightedText, colors.highlighted_text)
    return pal


def table_stylesheet(colors: SchemeColors) -> str:
    """Stylesheet for the tracks table: pane, headers and selection."""
    q = colors.qss()
    return (
        f"QTableWidget {{ background: {q['base']}; color: {q['text']};"
        f" border: 1px solid {q['border']}; border-radius: 4px; }}"
        f"QTableWidget::item:hover {{ background: transparent;"
        f" border-radius: 0px; }}"
        f"QTableWidget::item:alternate {{ background: {q['alternate_base']}; }}"
        f"QTableWidget::item:selected {{ background: {q['highlight']};"
        f" color: {q['highlighted_text']}; }}"
        f"QHeaderView::section {{ background: {q['header']};"
        f" color: {q['header_text']}; font-weight: normal;"
        f" border: none;"
        f" border-right: 1px solid {q['border']};"
        f" border-bottom: 1px solid {q['border']}; padding: 4px 8px; }}"
        f"QHeaderView::section:last {{ border-right: none; }}"
        f"QTableCornerButton::section {{ background: {q['header']};"
        f" border: none; }}"
    )


def text_stylesheet(colors: SchemeColors, selector: str) -> str:
    """Stylesheet for a read-only text pane (log, lyrics)."""
    q = colors.qss()
    return (
        f"{selector} {{ background: {q['base']}; color: {q['text']};"
        f" border: 1px solid {q['border']}; border-radius: 4px; }}"
    )


def dim(color: QColor, base: QColor, factor: float = 0.5) -> QColor:
    """Blend ``color`` toward ``base`` (0 keeps ``color``, 1 gives ``base``)."""
    r = round(color.red() + (base.red() - color.red()) * factor)
    g = round(color.green() + (base.green() - color.green()) * factor)
    b = round(color.blue() + (base.blue() - color.blue()) * factor)
    return QColor(max(0, min(255, r)), max(0, min(255, g)), max(0, min(255, b)))
